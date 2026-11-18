from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import DB, CurrentUser
from app.cards.cloze import make_cloze
from app.db import UTCDateTime
from app.models import Card, CardType, Entry, Mistake, User

router = APIRouter()


class CardIn(BaseModel):
    type: CardType = CardType.vocab
    front: str = Field(min_length=1, max_length=500)
    back: str = Field(min_length=1, max_length=2000)
    extra: dict[str, Any] = Field(default_factory=dict)
    source_entry_id: int | None = None


class CardPatch(BaseModel):
    front: str | None = Field(default=None, min_length=1, max_length=500)
    back: str | None = Field(default=None, min_length=1, max_length=2000)
    suspended: bool | None = None


class CardOut(BaseModel):
    id: int
    type: CardType
    front: str
    back: str
    extra: dict[str, Any]
    source_entry_id: int | None
    source_mistake_id: int | None
    content_item_id: int | None
    due: UTCDateTime
    state: int
    reps: int
    suspended: bool
    created_at: UTCDateTime

    model_config = {"from_attributes": True}


class CardCreated(BaseModel):
    card: CardOut
    created: bool  # False: an equivalent card already existed and is returned instead


class CardsOut(BaseModel):
    counts: dict[str, int]
    items: list[CardOut]


def _norm(s: str) -> str:
    return " ".join(s.split())


async def cloze_from_mistake(db: AsyncSession, user_id: int, mistake: Mistake, corrected_text: str) -> Card:
    cloze = make_cloze(mistake.original, mistake.correction, corrected_text)
    card = Card(
        user_id=user_id,
        type=CardType.cloze,
        front=cloze.front,
        back=cloze.back,
        extra={
            "category": mistake.category,
            "original": mistake.original,
            "correction": mistake.correction,
            "explanation": mistake.explanation,
        },
        source_entry_id=mistake.entry_id,
        source_mistake_id=mistake.id,
    )
    db.add(card)
    await db.flush()
    return card


async def _own_card(db: AsyncSession, user: User, card_id: int) -> Card:
    card = await db.get(Card, card_id)
    if card is None or card.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Card not found")
    return card


@router.get("/cards", response_model=CardsOut)
async def list_cards(
    db: DB,
    user: CurrentUser,
    type: CardType | None = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 200,
) -> CardsOut:
    counts = dict(
        (
            await db.execute(select(Card.type, func.count(Card.id)).where(Card.user_id == user.id).group_by(Card.type))
        ).all()
    )
    query = select(Card).where(Card.user_id == user.id)
    if type:
        query = query.where(Card.type == type)
    if q and q.strip():
        like = "%" + q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        query = query.where(or_(Card.front.ilike(like, escape="\\"), Card.back.ilike(like, escape="\\")))
    rows = (await db.scalars(query.order_by(Card.created_at.desc(), Card.id.desc()).limit(limit))).all()
    return CardsOut(counts=counts, items=[CardOut.model_validate(c) for c in rows])


async def find_or_create(
    db: AsyncSession,
    user_id: int,
    type: CardType,
    front: str,
    back: str,
    extra: dict[str, Any] | None = None,
    **links: int | None,
) -> tuple[Card, bool]:
    """An existing card with the same type and front (case-insensitive) is returned instead of a duplicate."""
    front, back = _norm(front), back.strip()
    existing = await db.scalar(
        select(Card).where(Card.user_id == user_id, Card.type == type, func.lower(Card.front) == front.lower())
    )
    if existing:
        return existing, False
    card = Card(user_id=user_id, type=type, front=front, back=back, extra=extra or {}, **links)
    db.add(card)
    await db.flush()
    return card, True


@router.post("/cards", response_model=CardCreated)
async def create_card(body: CardIn, db: DB, user: CurrentUser, response: Response) -> CardCreated:
    if body.source_entry_id is not None:
        entry = await db.get(Entry, body.source_entry_id)
        if entry is None or entry.user_id != user.id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Entry not found")
    card, created = await find_or_create(
        db, user.id, body.type, body.front, body.back, body.extra, source_entry_id=body.source_entry_id
    )
    await db.commit()
    if created:
        response.status_code = status.HTTP_201_CREATED
    return CardCreated(card=CardOut.model_validate(card), created=created)


@router.post("/cards/from-mistake/{mistake_id}", response_model=CardCreated)
async def card_from_mistake(mistake_id: int, db: DB, user: CurrentUser, response: Response) -> CardCreated:
    mistake = await db.get(Mistake, mistake_id)
    if mistake is None or mistake.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Mistake not found")
    if existing := await db.scalar(select(Card).where(Card.source_mistake_id == mistake.id)):
        return CardCreated(card=CardOut.model_validate(existing), created=False)
    entry = await db.get(Entry, mistake.entry_id)
    card = await cloze_from_mistake(db, user.id, mistake, (entry.output or {}).get("corrected", "") if entry else "")
    await db.commit()
    response.status_code = status.HTTP_201_CREATED
    return CardCreated(card=CardOut.model_validate(card), created=True)


@router.patch("/cards/{card_id}", response_model=CardOut)
async def update_card(card_id: int, body: CardPatch, db: DB, user: CurrentUser) -> CardOut:
    card = await _own_card(db, user, card_id)
    for field, value in body.model_dump(exclude_none=True).items():
        setattr(card, field, value.strip() if isinstance(value, str) else value)
    await db.commit()
    return CardOut.model_validate(card)


@router.delete("/cards/{card_id}", status_code=204)
async def delete_card(card_id: int, db: DB, user: CurrentUser) -> None:
    await db.delete(await _own_card(db, user, card_id))
    await db.commit()
