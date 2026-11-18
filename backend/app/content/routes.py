"""Browse pre-generated content and add it to the deck (DESIGN.md §5.5)."""

import re
import unicodedata
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query, Response, status
from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import DB, CurrentUser
from app.cards.routes import CardOut, find_or_create
from app.models import CEFR, Card, CardType, ContentItem, ContentKind, User

router = APIRouter()

LEVELS = [lvl.value for lvl in CEFR]
# Words too common to narrow a title search ("difference between since and for" → since, for).
_STOP = {
    "a", "an", "the", "and", "or", "vs", "of", "to", "in", "is", "are", "what", "when", "how", "use", "using",
    "difference", "between", "which", "do", "i", "de", "el", "la", "los", "las", "y", "o", "que", "cuando",
    "uso", "usar", "como", "diferencia", "entre", "en", "un", "una",
}  # fmt: skip


class ItemSummary(BaseModel):
    kind: ContentKind
    key: str
    level: str
    title: str
    summary: str
    categories: list[str]
    in_deck: int  # this user's cards made from the item


class ContentList(BaseModel):
    counts: dict[str, int]  # per level, before the level filter
    items: list[ItemSummary]


class ItemDetail(BaseModel):
    kind: ContentKind
    key: str
    level: str
    title: str
    categories: list[str]
    words: list[str]
    spanish: str | None
    lang: str | None  # explanation language shown (grammar, confusables)
    data: dict[str, Any]
    in_deck: int


class AddedCards(BaseModel):
    created: int
    existing: int
    cards: list[CardOut]


def variant(item: ContentItem, lang: str) -> tuple[str | None, dict[str, Any]]:
    """The user's explanation language if generated, else the other one. Phrasal verbs have a single variant."""
    if item.kind == ContentKind.phrasal_verb:
        return None, {k: v for k, v in item.data.items() if not k.startswith("_")}
    for code in (lang, "es", "en"):
        if code in item.data:
            return code, item.data[code]
    raise ValueError(f"content item {item.kind}/{item.key} has no language variant")


def summary(item: ContentItem, lang: str) -> str:
    _, d = variant(item, lang)
    return ", ".join(d["spanish"]) if item.kind == ContentKind.phrasal_verb else d["summary"]


async def in_deck(db: AsyncSession, user: User, ids: list[int]) -> dict[int, int]:
    if not ids:
        return {}
    rows = await db.execute(
        select(Card.content_item_id, func.count(Card.id))
        .where(Card.user_id == user.id, Card.content_item_id.in_(ids))
        .group_by(Card.content_item_id)
    )
    return dict(rows.all())


async def summaries(db: AsyncSession, user: User, items: list[ContentItem]) -> list[ItemSummary]:
    counts = await in_deck(db, user, [i.id for i in items])
    return [
        ItemSummary(
            kind=ContentKind(i.kind),
            key=i.key,
            level=i.level,
            title=i.title,
            summary=summary(i, user.explain_lang),
            categories=i.categories,
            in_deck=counts.get(i.id, 0),
        )
        for i in items
    ]


def _fold(w: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", w) if unicodedata.category(c) != "Mn")


def search_words(q: str) -> list[str]:
    return [w for w in re.findall(r"[a-záéíóúñü']+", q.lower()) if _fold(w) not in _STOP]


def _like(word: str) -> str:
    return "%" + word.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def _matches(words: list[str]):
    # Every word must appear in the title or the key (keys hold the plain words: "since-for", "library-libreria").
    return [
        or_(ContentItem.title.ilike(_like(w), escape="\\"), ContentItem.key.ilike(_like(w), escape="\\")) for w in words
    ]


@router.get("/content/search", response_model=list[ItemSummary])
async def search(
    db: DB, user: CurrentUser, q: Annotated[str, Query(max_length=200)], limit: Annotated[int, Query(ge=1, le=20)] = 3
) -> list[ItemSummary]:
    """Ready-made pages matching a free-text question or topic name (Ask links to them)."""
    words = search_words(q)
    if not words:
        return []
    rows = (
        await db.scalars(
            select(ContentItem)
            .where(*_matches(words))
            .order_by(func.length(ContentItem.title), ContentItem.key)
            .limit(limit)
        )
    ).all()
    return await summaries(db, user, list(rows))


@router.get("/content/{kind}", response_model=ContentList)
async def list_items(
    kind: ContentKind,
    db: DB,
    user: CurrentUser,
    level: CEFR | None = None,
    category: Annotated[str | None, Query(max_length=32)] = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
) -> ContentList:
    query = select(ContentItem).where(ContentItem.kind == kind)
    if q and (words := search_words(q)):
        query = query.where(*_matches(words))
    rows = list((await db.scalars(query)).all())
    if category:  # JSON containment differs between Postgres and SQLite; the lists are small
        rows = [r for r in rows if category in r.categories]
    counts: dict[str, int] = {}
    for r in rows:
        counts[r.level] = counts.get(r.level, 0) + 1
    if level:
        rows = [r for r in rows if r.level == level]
    rows.sort(key=lambda r: (LEVELS.index(r.level) if r.level in LEVELS else 99, r.title.lower()))
    return ContentList(counts=counts, items=await summaries(db, user, rows))


async def _item(db: AsyncSession, kind: ContentKind, key: str) -> ContentItem:
    item = await db.scalar(select(ContentItem).where(ContentItem.kind == kind, ContentItem.key == key))
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    return item


@router.get("/content/{kind}/{key}", response_model=ItemDetail)
async def get_item(kind: ContentKind, key: str, db: DB, user: CurrentUser) -> ItemDetail:
    item = await _item(db, kind, key)
    lang, data = variant(item, user.explain_lang)
    return ItemDetail(
        kind=kind,
        key=item.key,
        level=item.level,
        title=item.title,
        categories=item.categories,
        words=item.data.get("_words", []),
        spanish=item.data.get("_spanish"),
        lang=lang,
        data=data,
        in_deck=(await in_deck(db, user, [item.id])).get(item.id, 0),
    )


def cards_for(item: ContentItem, lang: str) -> list[tuple[CardType, str, str, dict[str, Any]]]:
    _, d = variant(item, lang)
    ref = {"content": {"kind": item.kind, "key": item.key, "title": item.title}}
    if item.kind == ContentKind.phrasal_verb:
        first = d["meanings"][0]
        back = "; ".join(d["spanish"]) + "\n" + first["definition"]
        extra = {**ref, "pattern": first["pattern"], "example": {"en": first["example"], "es": first["example_es"]}}
        return [(CardType.phrasal_verb, item.title, back, extra)]
    return [(CardType.grammar, p["front"], p["back"], ref) for p in d["practice"]]


@router.post("/content/{kind}/{key}/cards", response_model=AddedCards)
async def add_cards(kind: ContentKind, key: str, db: DB, user: CurrentUser, response: Response) -> AddedCards:
    """Phrasal verb: one card. Grammar and confusables: their practice cards. Existing ones are not duplicated."""
    item = await _item(db, kind, key)
    out = AddedCards(created=0, existing=0, cards=[])
    for card_type, front, back, extra in cards_for(item, user.explain_lang):
        card, created = await find_or_create(db, user.id, card_type, front, back, extra, content_item_id=item.id)
        if created:
            out.created += 1
        else:
            out.existing += 1
        out.cards.append(CardOut.model_validate(card))
    await db.commit()
    if out.created:
        response.status_code = status.HTTP_201_CREATED
    return out


async def topic_for_categories(db: AsyncSession, level: str, categories: list[str]) -> dict[str, dict[str, str]]:
    """For each error category, the closest-level grammar page (or confusable) about it, for focus-area links."""
    rows = (await db.scalars(select(ContentItem).where(ContentItem.kind != ContentKind.phrasal_verb))).all()
    target = LEVELS.index(level) if level in LEVELS else 1

    def rank(item: ContentItem) -> tuple[int, int, int, str]:
        lvl = LEVELS.index(item.level) if item.level in LEVELS else 99
        # grammar first; at or below the user's level first; then the nearest level
        return (item.kind != ContentKind.grammar, lvl > target, abs(lvl - target), item.key)

    out = {}
    for cat in categories:
        candidates = sorted((r for r in rows if cat in r.categories), key=rank)
        if candidates:
            best = candidates[0]
            out[cat] = {"kind": best.kind, "key": best.key, "title": best.title}
    return out
