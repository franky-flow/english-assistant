"""FSRS scheduling on top of the `cards` columns (DESIGN.md §5.4)."""

from dataclasses import dataclass
from datetime import datetime

from fsrs import Card as FsrsCard
from fsrs import Rating, Scheduler, State

from app.db import as_utc
from app.models import Card

SCHEDULER = Scheduler(desired_retention=0.9, enable_fuzzing=True)
# Same parameters without fuzzing, for the interval shown on each rating button.
_PREVIEW = Scheduler(desired_retention=0.9, enable_fuzzing=False)


def to_fsrs(card: Card) -> FsrsCard:
    state = State(card.state)
    return FsrsCard(
        card_id=card.id,
        state=state,
        step=card.step if state != State.Review else None,
        stability=card.stability,
        difficulty=card.difficulty,
        due=as_utc(card.due),
        last_review=as_utc(card.last_review) if card.last_review else None,
    )


def preview_intervals(card: Card, now: datetime) -> dict[int, int]:
    """Seconds until the card would be due again for each rating, if reviewed now."""
    fc = to_fsrs(card)
    out = {}
    for rating in Rating:
        nxt, _ = _PREVIEW.review_card(fc, rating, now)
        out[int(rating)] = max(0, round((nxt.due - now).total_seconds()))
    return out


@dataclass
class Applied:
    state_before: int
    elapsed_days: float | None


def apply_review(card: Card, rating: Rating, at: datetime) -> Applied:
    """Schedule `card` for a review at `at` and write the new state back to the row."""
    before = State(card.state)
    last = as_utc(card.last_review) if card.last_review else None
    nxt, _ = SCHEDULER.review_card(to_fsrs(card), rating, at)
    card.state = int(nxt.state)
    card.step = nxt.step
    card.stability = nxt.stability
    card.difficulty = nxt.difficulty
    card.due = nxt.due
    card.last_review = nxt.last_review
    card.reps += 1
    if before == State.Review and rating == Rating.Again:
        card.lapses += 1
    return Applied(int(before), (at - last).total_seconds() / 86400 if last else None)
