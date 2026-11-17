from sqlalchemy import select

from app.cards.cloze import BLANK, make_cloze
from app.models import Card
from tests.conftest import AJAX, PREFIX, login, make_user
from tests.test_write import ES_ANSWER, write


def test_cloze_blanks_the_correction_in_its_sentence():
    c = make_cloze("I am agree", "I agree", "Hello there. I agree with you! See you.")
    assert c.front == f"{BLANK} with you!\n(not: “I am agree”)"
    assert c.back == "I agree with you!"


def test_cloze_falls_back_when_correction_is_missing_or_empty():
    assert make_cloze("the", "", "I like music.").back == "(remove “the”)"
    c = make_cloze("informations", "information", "Something else entirely.")
    assert c.front == "Correct this: “informations”" and c.back == "information"


async def test_card_from_mistake_is_created_once(app, client, backend, lt):
    await make_user(app)
    await login(client)
    backend.responses = [ES_ANSWER]
    done = (await write(client))[-1][1]
    mistake = done["mistakes"][0]
    assert mistake["card_id"] is None  # auto_cloze is off by default

    r = await client.post(f"{PREFIX}/cards/from-mistake/{mistake['id']}", headers=AJAX)
    assert r.status_code == 201 and r.json()["created"] is True
    card = r.json()["card"]
    assert card["type"] == "cloze" and card["back"] == "I agree with you."
    assert card["source_mistake_id"] == mistake["id"] and card["source_entry_id"] == done["entry_id"]

    r = await client.post(f"{PREFIX}/cards/from-mistake/{mistake['id']}", headers=AJAX)
    assert r.status_code == 200 and r.json() == {"card": card, "created": False}

    items = (await client.get(f"{PREFIX}/mistakes")).json()["items"]
    assert items[0]["card_id"] == card["id"]


async def test_auto_cloze_creates_cards_on_write(app, client, backend, lt):
    await make_user(app, auto_cloze=True)
    await login(client)
    backend.responses = [ES_ANSWER]
    done = (await write(client))[-1][1]
    assert done["mistakes"][0]["card_id"] is not None
    cards = (await client.get(f"{PREFIX}/cards")).json()
    assert cards["counts"] == {"cloze": 1}


async def test_cards_crud_and_dedupe(app, client):
    await make_user(app)
    await login(client)
    body = {"type": "vocab", "front": "  bookshop ", "back": "librería", "extra": {"example": "x"}}
    r = await client.post(f"{PREFIX}/cards", json=body, headers=AJAX)
    assert r.status_code == 201
    card = r.json()["card"]
    assert card["front"] == "bookshop" and card["state"] == 1 and card["reps"] == 0

    r = await client.post(f"{PREFIX}/cards", json={**body, "front": "Bookshop"}, headers=AJAX)
    assert r.json()["created"] is False and r.json()["card"]["id"] == card["id"]

    r = await client.patch(
        f"{PREFIX}/cards/{card['id']}", json={"back": " librería, tienda de libros ", "suspended": True}, headers=AJAX
    )
    assert r.json()["back"] == "librería, tienda de libros" and r.json()["suspended"] is True

    assert (await client.get(f"{PREFIX}/cards", params={"q": "tienda"})).json()["items"][0]["id"] == card["id"]
    assert (await client.get(f"{PREFIX}/cards", params={"type": "cloze"})).json()["items"] == []

    assert (await client.delete(f"{PREFIX}/cards/{card['id']}", headers=AJAX)).status_code == 204
    assert (await client.get(f"{PREFIX}/cards")).json() == {"counts": {}, "items": []}


async def test_cards_are_private(app, client, backend, lt):
    await make_user(app)
    await make_user(app, "bob")
    await login(client)
    backend.responses = [ES_ANSWER]
    done = (await write(client))[-1][1]
    r = await client.post(f"{PREFIX}/cards", json={"front": "a", "back": "b"}, headers=AJAX)
    card_id = r.json()["card"]["id"]

    await client.post(f"{PREFIX}/auth/logout", headers=AJAX)
    await login(client, "bob")
    assert (await client.get(f"{PREFIX}/cards")).json()["items"] == []
    assert (await client.patch(f"{PREFIX}/cards/{card_id}", json={"back": "x"}, headers=AJAX)).status_code == 404
    assert (await client.delete(f"{PREFIX}/cards/{card_id}", headers=AJAX)).status_code == 404
    mid = done["mistakes"][0]["id"]
    assert (await client.post(f"{PREFIX}/cards/from-mistake/{mid}", headers=AJAX)).status_code == 404
    r = await client.post(
        f"{PREFIX}/cards", json={"front": "a", "back": "b", "source_entry_id": done["entry_id"]}, headers=AJAX
    )
    assert r.status_code == 404

    async with app.state.db.sessions() as s:
        assert len((await s.scalars(select(Card))).all()) == 1
