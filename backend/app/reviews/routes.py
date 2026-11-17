from datetime import datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status
from fsrs import Rating
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.auth.deps import DB, CurrentUser
from app.cards.routes import CardOut
from app.db import UTCDateTime, as_utc, utcnow
from app.models import Card, ReviewLog
from app.reviews.scheduler import apply_review, preview_intervals

router = APIRouter()

# Reviews stamped in the future (clock skew) are treated as happening now.
FUTURE_TOLERANCE = timedelta(minutes=5)


class ReviewCard(CardOut):
    stability: float | None
    lapses: int
    last_review: UTCDateTime | None
    intervals: dict[int, int]  # rating → seconds until due again, if rated now


class DueOut(BaseModel):
    cards: list[ReviewCard]
    total_due: int  # due now, may exceed len(cards)
    next_due: UTCDateTime | None  # earliest due after `until`


class ReviewIn(BaseModel):
    client_id: str = Field(min_length=8, max_length=64)  # random id chosen by the client, for idempotency
    card_id: int
    rating: int = Field(ge=1, le=4)
    reviewed_at: UTCDateTime
    duration_ms: int | None = Field(default=None, ge=0, le=3_600_000)


class BatchIn(BaseModel):
    reviews: list[ReviewIn] = Field(max_length=500)


class Rejected(BaseModel):
    client_id: str
    reason: str


class BatchOut(BaseModel):
    applied: list[str]
    duplicate: list[str]  # already applied by an earlier (retried) batch
    rejected: list[Rejected]
    cards: list[ReviewCard]  # new state of every card touched


def review_card_out(card: Card, now: datetime) -> ReviewCard:
    return ReviewCard(
        **CardOut.model_validate(card).model_dump(),
        stability=card.stability,
        lapses=card.lapses,
        last_review=card.last_review,
        intervals=preview_intervals(card, now),
    )


@router.get("/reviews/due", response_model=DueOut)
async def due(
    db: DB,
    user: CurrentUser,
    until: UTCDateTime | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 200,
) -> DueOut:
    """Cards due by `until` (default now), earliest first. The PWA asks for now + 24 h to review offline."""
    now = utcnow()
    until = as_utc(until) if until else now
    active = (Card.user_id == user.id, Card.suspended.is_(False))
    q = select(Card).where(*active, Card.due <= until).order_by(Card.due, Card.id).limit(limit)
    rows = (await db.scalars(q)).all()
    total = await db.scalar(select(func.count(Card.id)).where(*active, Card.due <= now)) or 0
    next_due = await db.scalar(select(func.min(Card.due)).where(*active, Card.due > until))
    return DueOut(cards=[review_card_out(c, now) for c in rows], total_due=total, next_due=next_due)


@router.post("/reviews/batch", response_model=BatchOut)
async def batch(body: BatchIn, db: DB, user: CurrentUser) -> BatchOut:
    """Apply ratings in timestamp order. Online review sends batches of one; the offline queue sends many."""
    now = utcnow()
    reviews = sorted(body.reviews, key=lambda r: (r.reviewed_at, r.client_id))
    ids = {r.client_id for r in reviews}
    q = select(ReviewLog.client_id).where(ReviewLog.user_id == user.id, ReviewLog.client_id.in_(ids))
    seen = set((await db.scalars(q)).all())
    card_ids = {r.card_id for r in reviews}
    cards = {
        c.id: c for c in (await db.scalars(select(Card).where(Card.user_id == user.id, Card.id.in_(card_ids)))).all()
    }
    out = BatchOut(applied=[], duplicate=[], rejected=[], cards=[])
    touched: dict[int, Card] = {}
    for r in reviews:
        if r.client_id in seen:
            out.duplicate.append(r.client_id)
            continue
        card = cards.get(r.card_id)
        if card is None:
            out.rejected.append(Rejected(client_id=r.client_id, reason="card_not_found"))
            continue
        at = as_utc(r.reviewed_at)
        if at > now + FUTURE_TOLERANCE:
            at = now
        if card.last_review and at < as_utc(card.last_review):
            at = as_utc(card.last_review)  # FSRS needs time to move forward
        applied = apply_review(card, Rating(r.rating), at)
        db.add(
            ReviewLog(
                card_id=card.id,
                user_id=user.id,
                client_id=r.client_id,
                rating=r.rating,
                reviewed_at=at,
                duration_ms=r.duration_ms,
                state_before=applied.state_before,
                elapsed_days=applied.elapsed_days,
            )
        )
        seen.add(r.client_id)
        touched[card.id] = card
        out.applied.append(r.client_id)
    try:
        await db.commit()
    except IntegrityError:  # the same batch arrived twice at once; the client retries and gets "duplicate"
        await db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Concurrent review batch, retry") from None
    out.cards = [review_card_out(c, now) for c in touched.values()]
    return out
