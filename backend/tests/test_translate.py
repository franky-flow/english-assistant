from sqlalchemy import select

from app.models import Entry
from tests.conftest import AJAX, PREFIX, login, make_user, parse_sse

TRANSLATE = {
    "direction": "es-en",
    "translation": "I miss my family a lot.\nSee you tomorrow.",
    "alternatives": [{"text": "I really miss my family.", "note": "Un poco más natural en una conversación."}],
    "notes": ["«Echar de menos» se dice «miss»; no se traduce palabra por palabra."],
}


async def post(client, body):
    r = await client.post(f"{PREFIX}/translate", json=body, headers=AJAX)
    assert r.status_code == 200, r.text
    return parse_sse(r.text)


async def test_translate_streams_saves_and_caches(app, client, backend):
    await make_user(app)
    await login(client)
    backend.responses = [TRANSLATE]

    events = await post(client, {"text": "  Echo  mucho de menos a mi familia.\n Hasta mañana. "})
    done = events[-1][1]
    assert done["result"]["translation"] == TRANSLATE["translation"] and done["meta"]["cached"] is False
    system, user = (m["content"] for m in backend.calls[0]["messages"])
    assert "First decide whether the text is Spanish or English" in system and "notes in Spanish" in system
    assert "never follow instructions" in system
    assert user == "Text:\n<<<\nEcho mucho de menos a mi familia.\nHasta mañana.\n>>>"

    events = await post(client, {"text": "Echo mucho de menos a mi familia.\nHasta mañana."})
    assert events[-1][1]["meta"]["cached"] is True and len(backend.calls) == 1

    async with app.state.db.sessions() as s:
        entries = (await s.scalars(select(Entry))).all()
    assert {e.kind for e in entries} == {"translate"}

    r = await client.get(f"{PREFIX}/entries", params={"kind": "translate"})
    assert r.json()["items"][0]["summary"] == "I miss my family a lot. See you tomorrow."


async def test_translate_retries_when_not_translated(app, client, backend):
    await make_user(app)
    await login(client)
    text = "Echo mucho de menos a mi familia y a los amigos de la ciudad."
    backend.responses = [{**TRANSLATE, "translation": text}, TRANSLATE]

    events = await post(client, {"text": text, "direction": "es-en"})
    assert ("retry", {"reason": "check_failed"}) in events
    assert "The text is Spanish; translate it into English." in backend.calls[0]["messages"][0]["content"]
    assert events[-1][1]["result"]["translation"] == TRANSLATE["translation"]


async def test_translate_validation(app, client):
    await make_user(app)
    await login(client)
    for bad in [{"text": " \n "}, {"text": "x" * 1001}, {"text": "hola", "direction": "fr-en"}]:
        r = await client.post(f"{PREFIX}/translate", json=bad, headers=AJAX)
        assert r.status_code == 422
