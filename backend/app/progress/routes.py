"""Progress summary for the dashboard and the Progress page (DESIGN.md §5.6).

Per-user volumes are small (a few thousand rows), so days and weeks are bucketed in Python in the
user's time zone instead of with dialect-specific SQL.
"""

from collections import Counter
from datetime import date, datetime, time, timedelta
from typing import Annotated
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Query
from pydantic import BaseModel
from sqlalchemy import case, func, select

from app.auth.deps import DB, CurrentUser
from app.content.routes import topic_for_categories
from app.db import as_utc, utcnow
from app.models import Card, CardType, Mistake, ReviewLog

router = APIRouter()

MATURE_DAYS = 21  # stability above this counts as "mature", as in Anki
WEEKS = 8
FOCUS_WINDOW = 14  # days; focus compares the last window with the one before


class CardStats(BaseModel):
    total: int
    active: int  # not suspended
    new: int  # never reviewed
    mature: int
    due_now: int
    due_today: int  # by the end of the user's day
    words: int  # vocab + phrasal verbs


class DayCount(BaseModel):
    day: date
    count: int


class ReviewStats(BaseModel):
    streak: int  # consecutive days with a review, ending today (or yesterday if not yet today)
    today: int
    last_30: list[DayCount]


class Focus(BaseModel):
    category: str
    recent: int  # mistakes in the last FOCUS_WINDOW days
    previous: int  # in the FOCUS_WINDOW days before that
    trend: str  # up | same | down
    topic: dict[str, str] | None = None  # {kind, key, title} of a ready-made page about it


class WeekCounts(BaseModel):
    week: date  # Monday
    counts: dict[str, int]


class WeekTotal(BaseModel):
    week: date
    total: int


class ProgressOut(BaseModel):
    cards: CardStats
    reviews: ReviewStats
    focus: list[Focus]  # top 3 frequent and not decreasing
    improving: list[Focus]  # clearly decreasing
    mistakes_weekly: list[WeekCounts]
    words_weekly: list[WeekTotal]  # cumulative vocab + phrasal-verb cards at the end of each week


def _zone(tz: str | None) -> ZoneInfo:
    try:
        return ZoneInfo(tz or "UTC")
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo("UTC")


def _monday(d: date) -> date:
    return d - timedelta(days=d.weekday())


def streak(days: set[date], today: date) -> int:
    d = today if today in days else today - timedelta(days=1)
    n = 0
    while d in days:
        n += 1
        d -= timedelta(days=1)
    return n


def focus_areas(recent: Counter, previous: Counter) -> tuple[list[Focus], list[Focus]]:
    rows = []
    for cat in set(recent) | set(previous):
        r, p = recent[cat], previous[cat]
        rows.append(Focus(category=cat, recent=r, previous=p, trend="up" if r > p else "down" if r < p else "same"))
    rows.sort(key=lambda f: (-(f.recent * 2 + f.previous), f.category))
    focus = [f for f in rows if f.trend != "down"][:3]
    if not focus:  # nothing written lately: still point at the most frequent ones
        focus = rows[:3]
    improving = [f for f in rows if f not in focus and f.recent * 2 <= f.previous]
    return focus, improving


@router.get("/progress/summary", response_model=ProgressOut)
async def summary(db: DB, user: CurrentUser, tz: Annotated[str | None, Query(max_length=64)] = None) -> ProgressOut:
    zone = _zone(tz)
    now = utcnow()
    today = now.astimezone(zone).date()
    end_of_day = datetime.combine(today + timedelta(days=1), time(), zone)

    def local_day(dt: datetime) -> date:
        return as_utc(dt).astimezone(zone).date()

    mine = Card.user_id == user.id
    active = Card.suspended.is_(False)
    c = (
        await db.execute(
            select(
                func.count(Card.id),
                func.count(case((active, 1))),
                func.count(case((Card.reps == 0, 1))),
                func.count(case((Card.stability > MATURE_DAYS, 1))),
                func.count(case(((Card.due <= now) & active, 1))),
                func.count(case(((Card.due < end_of_day) & active, 1))),
                func.count(case((Card.type.in_([CardType.vocab, CardType.phrasal_verb]), 1))),
            ).where(mine)
        )
    ).one()
    cards = CardStats(total=c[0], active=c[1], new=c[2], mature=c[3], due_now=c[4], due_today=c[5], words=c[6])

    since = now - timedelta(days=400)
    mine_logs = (ReviewLog.user_id == user.id, ReviewLog.reviewed_at >= since)
    stamps = (await db.scalars(select(ReviewLog.reviewed_at).where(*mine_logs))).all()
    per_day = Counter(local_day(t) for t in stamps)
    reviews = ReviewStats(
        streak=streak(set(per_day), today),
        today=per_day[today],
        last_30=[DayCount(day=d, count=per_day[d]) for d in (today - timedelta(days=i) for i in range(29, -1, -1))],
    )

    first_week = _monday(today) - timedelta(weeks=WEEKS - 1)
    window_start = datetime.combine(min(first_week, today - timedelta(days=2 * FOCUS_WINDOW - 1)), time(), zone)
    mistakes = (
        await db.execute(
            select(Mistake.category, Mistake.created_at).where(
                Mistake.user_id == user.id, Mistake.created_at >= window_start
            )
        )
    ).all()
    weekly: dict[date, Counter] = {first_week + timedelta(weeks=i): Counter() for i in range(WEEKS)}
    recent, previous = Counter(), Counter()
    for cat, created in mistakes:
        d = local_day(created)
        if (w := _monday(d)) in weekly:
            weekly[w][cat] += 1
        age = (today - d).days
        if age < FOCUS_WINDOW:
            recent[cat] += 1
        elif age < 2 * FOCUS_WINDOW:
            previous[cat] += 1
    focus, improving = focus_areas(recent, previous)
    topics = await topic_for_categories(db, user.cefr_level, [f.category for f in focus])
    for f in focus:
        f.topic = topics.get(f.category)

    created = (
        await db.scalars(select(Card.created_at).where(mine, Card.type.in_([CardType.vocab, CardType.phrasal_verb])))
    ).all()
    word_days = sorted(local_day(t) for t in created)
    words_weekly = []
    for w in weekly:
        end = w + timedelta(days=7)
        words_weekly.append(WeekTotal(week=w, total=sum(1 for d in word_days if d < end)))

    return ProgressOut(
        cards=cards,
        reviews=reviews,
        focus=focus,
        improving=improving,
        mistakes_weekly=[WeekCounts(week=w, counts=dict(cnt)) for w, cnt in weekly.items()],
        words_weekly=words_weekly,
    )
