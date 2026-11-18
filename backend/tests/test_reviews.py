import uuid
from collections import Counter
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import func, select

from app.db import utcnow
from app.models import Card, Mistake, ReviewLog
from app.progress.routes import focus_areas, streak
from tests.conftest import AJAX, PREFIX, login, make_user

AGAIN, HARD, GOOD, EASY = 1, 2, 3, 4


async def add_card(client, front="library", back="biblioteca", **kw) -> int:
    r = await client.post(f"{PREFIX}/cards", json={"front": front, "back": back, **kw}, headers=AJAX)
    assert r.status_code == 201, r.text
    return r.json()["card"]["id"]


def rev(card_id: int, rating: int, at: datetime, client_id: str | None = None) -> dict:
    return {
        "client_id": client_id or uuid.uuid4().hex,
        "card_id": card_id,
        "rating": rating,
        "reviewed_at": at.isoformat(),
    }


async def batch(client, *reviews):
    r = await client.post(f"{PREFIX}/reviews/batch", json={"reviews": list(reviews)}, headers=AJAX)
    assert r.status_code == 200, r.text
    return r.json()


async def test_new_card_is_due_with_interval_previews(app, client):
    await make_user(app)
    await login(client)
    cid = await add_card(client)
    body = (await client.get(f"{PREFIX}/reviews/due")).json()
    assert body["total_due"] == 1 and body["next_due"] is None
    card = body["cards"][0]
    assert card["id"] == cid and card["state"] == 1
    iv = {int(k): v for k, v in card["intervals"].items()}
    assert iv[AGAIN] == 60 and iv[GOOD] == 600  # learning steps 1 min, 10 min
    assert iv[AGAIN] < iv[HARD] < iv[GOOD] < iv[EASY]


async def test_review_schedules_card_and_logs(app, client):
    await make_user(app)
    await login(client)
    cid = await add_card(client)
    now = utcnow()
    out = await batch(client, rev(cid, EASY, now))
    assert len(out["applied"]) == 1 and out["rejected"] == []
    card = out["cards"][0]
    assert card["state"] == 2 and card["reps"] == 1  # Easy graduates a new card straight to review
    assert datetime.fromisoformat(card["due"]) > now + timedelta(days=1)

    assert (await client.get(f"{PREFIX}/reviews/due")).json()["total_due"] == 0
    later = (await client.get(f"{PREFIX}/reviews/due", params={"until": (now + timedelta(days=60)).isoformat()})).json()
    assert [c["id"] for c in later["cards"]] == [cid]
    async with app.state.db.sessions() as s:
        log = await s.scalar(select(ReviewLog))
        assert log.rating == EASY and log.state_before == 1 and log.elapsed_days is None


async def test_batch_replays_in_timestamp_order_and_is_idempotent(app, client):
    await make_user(app)
    await login(client)
    cid = await add_card(client)
    t0 = utcnow() - timedelta(days=3)
    first, second = rev(cid, GOOD, t0), rev(cid, GOOD, t0 + timedelta(minutes=11))
    out = await batch(client, second, first)  # out of order on purpose
    assert out["applied"] == [first["client_id"], second["client_id"]]
    assert out["cards"][0]["state"] == 2 and out["cards"][0]["reps"] == 2

    again = await batch(client, second, first)  # a retried upload
    assert again["applied"] == [] and sorted(again["duplicate"]) == sorted([first["client_id"], second["client_id"]])
    async with app.state.db.sessions() as s:
        assert await s.scalar(select(func.count(ReviewLog.id))) == 2
        assert (await s.get(Card, cid)).reps == 2


async def test_lapse_and_clock_guards(app, client):
    await make_user(app)
    await login(client)
    cid = await add_card(client)
    now = utcnow()
    await batch(client, rev(cid, EASY, now - timedelta(days=10)))
    # Older than the last review: applied at the last review time, not rejected.
    out = await batch(client, rev(cid, AGAIN, now - timedelta(days=20)))
    assert out["cards"][0]["lapses"] == 1 and out["cards"][0]["state"] == 3  # relearning
    # Far in the future (bad clock): treated as now.
    await batch(client, rev(cid, GOOD, now + timedelta(days=30)))
    async with app.state.db.sessions() as s:
        stamps = (await s.scalars(select(ReviewLog.reviewed_at).order_by(ReviewLog.id))).all()
    assert stamps[1] == stamps[0]
    assert abs(stamps[2].replace(tzinfo=UTC) - now) < timedelta(minutes=1)


async def test_reviews_are_per_user(app, client):
    await make_user(app)
    await make_user(app, "bob")
    await login(client)
    cid = await add_card(client)
    shared_id = uuid.uuid4().hex
    await batch(client, rev(cid, GOOD, utcnow(), shared_id))
    await client.post(f"{PREFIX}/auth/logout", headers=AJAX)
    await login(client, "bob")
    assert (await client.get(f"{PREFIX}/reviews/due")).json()["total_due"] == 0
    out = await batch(client, rev(cid, EASY, utcnow()))
    assert out["rejected"][0]["reason"] == "card_not_found"
    # Client ids are scoped per user: bob reusing alice's id is not a "duplicate".
    bob_card = await add_card(client)
    assert (await batch(client, rev(bob_card, GOOD, utcnow(), shared_id)))["applied"] == [shared_id]


async def test_suspended_cards_are_not_due(app, client):
    await make_user(app)
    await login(client)
    cid = await add_card(client)
    await client.patch(f"{PREFIX}/cards/{cid}", json={"suspended": True}, headers=AJAX)
    assert (await client.get(f"{PREFIX}/reviews/due")).json()["total_due"] == 0


async def test_review_validation(app, client):
    await make_user(app)
    await login(client)
    cid = await add_card(client)
    for bad in [rev(cid, 5, utcnow()), {**rev(cid, GOOD, utcnow()), "client_id": "x"}]:
        r = await client.post(f"{PREFIX}/reviews/batch", json={"reviews": [bad]}, headers=AJAX)
        assert r.status_code == 422


async def test_progress_summary(app, client):
    user = await make_user(app)
    await login(client)
    cid = await add_card(client)
    await add_card(client, "make up", "inventar", type="phrasal_verb")
    await add_card(client, "I ___ with you.", "I agree with you.", type="cloze")
    now = utcnow()
    await batch(client, rev(cid, GOOD, now - timedelta(days=1)), rev(cid, GOOD, now - timedelta(days=1, minutes=-11)))
    await batch(client, rev(cid, GOOD, now))

    async with app.state.db.sessions() as s:
        from app.models import Entry

        e = Entry(user_id=user.id, kind="write", input="x", output={}, profile="local", model="m")
        s.add(e)
        await s.flush()
        for days, cat in [(1, "article"), (2, "article"), (3, "preposition"), (20, "preposition"), (20, "preposition")]:
            s.add(
                Mistake(
                    user_id=user.id,
                    entry_id=e.id,
                    category=cat,
                    original="a",
                    correction="b",
                    explanation="c",
                    created_at=now - timedelta(days=days),
                )
            )
        await s.commit()

    body = (await client.get(f"{PREFIX}/progress/summary", params={"tz": "Europe/Madrid"})).json()
    assert body["cards"]["total"] == 3 and body["cards"]["words"] == 2 and body["cards"]["new"] == 2
    assert body["cards"]["due_now"] == 2
    assert body["reviews"]["streak"] == 2 and body["reviews"]["today"] == 1
    assert len(body["reviews"]["last_30"]) == 30 and body["reviews"]["last_30"][-1]["count"] == 1
    assert [f["category"] for f in body["focus"]] == ["article"]
    assert body["improving"][0] == {
        "category": "preposition",
        "recent": 1,
        "previous": 2,
        "trend": "down",
        "topic": None,
    }
    assert len(body["mistakes_weekly"]) == 8 and len(body["words_weekly"]) == 8
    assert body["words_weekly"][-1]["total"] == 2
    assert sum(sum(w["counts"].values()) for w in body["mistakes_weekly"]) >= 3

    assert (await client.get(f"{PREFIX}/progress/summary", params={"tz": "Not/AZone"})).status_code == 200


def test_streak():
    today = date(2026, 11, 17)
    days = {today - timedelta(days=i) for i in (1, 2, 3, 5)}
    assert streak(days, today) == 3  # not reviewed yet today: the streak is still alive
    assert streak(days | {today}, today) == 4
    assert streak({today - timedelta(days=2)}, today) == 0


def test_focus_areas():
    focus, improving = focus_areas(Counter(article=3, spelling=1), Counter(article=1, preposition=4, spelling=1))
    assert [f.category for f in focus] == ["article", "spelling"]
    assert [f.category for f in improving] == ["preposition"]
    focus, _ = focus_areas(Counter(), Counter(preposition=2))  # nothing recent: fall back to the most frequent
    assert [f.category for f in focus] == ["preposition"]
