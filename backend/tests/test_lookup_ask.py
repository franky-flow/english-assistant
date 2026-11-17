from sqlalchemy import select

from app.models import Entry
from tests.conftest import AJAX, PREFIX, login, make_user, parse_sse

LOOKUP = {
    "headword": "librería",
    "direction": "es-en",
    "translations": ["bookshop", "bookstore"],
    "part_of_speech": "noun",
    "meanings": [{"definition": "Tienda donde se venden libros.", "style": "neutral"}],
    "examples": [{"en": "I bought it at the bookshop.", "es": "Lo compré en la librería."}],
    "collocations": ["second-hand bookshop"],
    "false_friends": [{"word": "library", "note": "Library significa biblioteca, no librería."}],
    "notes": "En inglés británico se dice bookshop y en el americano bookstore.",
}

ASK = {
    "answer_md": "Usamos **make** para crear algo y *do* para tareas. Por ejemplo, decimos *make a cake*.",
    "examples": ["I made a mistake.", "I did my homework."],
    "related_topics": ["make vs do"],
    "suggested_cards": [{"front": "I ___ a mistake (make/do)", "back": "I made a mistake."}],
}


async def post(client, path, body):
    r = await client.post(f"{PREFIX}{path}", json=body, headers=AJAX)
    assert r.status_code == 200, r.text
    return parse_sse(r.text)


async def test_lookup_streams_saves_and_caches_case_insensitively(app, client, backend):
    await make_user(app)
    await login(client)
    backend.responses = [LOOKUP]

    events = await post(client, "/lookup", {"query": "  Librería "})
    done = events[-1][1]
    assert done["result"]["translations"] == ["bookshop", "bookstore"] and done["meta"]["cached"] is False
    system, user = (m["content"] for m in backend.calls[0]["messages"])
    assert "First decide whether the term is English or Spanish." in system and "in Spanish" in system
    assert "Term: <<<Librería>>>" in user and 'English "library" means' in user

    events = await post(client, "/lookup", {"query": "librería"})
    assert events[-1][1]["meta"]["cached"] is True and len(backend.calls) == 1

    backend.responses = [LOOKUP]
    await post(client, "/lookup", {"query": "librería", "direction": "es-en"})  # another cache key
    assert "The term is Spanish" in backend.calls[1]["messages"][0]["content"]

    async with app.state.db.sessions() as s:
        entries = (await s.scalars(select(Entry).order_by(Entry.id))).all()
    assert [(e.kind, e.input) for e in entries] == [
        ("lookup", "Librería"),
        ("lookup", "librería"),
        ("lookup", "librería"),
    ]


async def test_lookup_validation(app, client):
    await make_user(app)
    await login(client)
    for bad in [{"query": "  "}, {"query": "x" * 101}, {"query": "cat", "direction": "fr-en"}]:
        r = await client.post(f"{PREFIX}/lookup", json=bad, headers=AJAX)
        assert r.status_code == 422


async def test_ask_streams_and_retries_wrong_language(app, client, backend):
    await make_user(app)
    await login(client)
    english = {**ASK, "answer_md": "We use make for creating something and do for tasks or activities in the sentence."}
    backend.responses = [english, ASK]

    events = await post(client, "/ask", {"question": "make or do?"})
    assert ("retry", {"reason": "check_failed"}) in events
    assert events[-1][1]["result"]["answer_md"] == ASK["answer_md"]
    assert "Question:\n<<<\nmake or do?\n>>>" in backend.calls[0]["messages"][1]["content"]


async def test_ask_english_examples_in_markdown_dont_trigger_retry(app, client, backend):
    await make_user(app)
    await login(client)
    mostly_examples = {
        **ASK,
        "answer_md": "Se dice *I made a mistake with the cake and the dinner*, no *I did a mistake*. "
        "Es una colocación.",
    }
    backend.responses = [mostly_examples]
    events = await post(client, "/ask", {"question": "make or do?"})
    assert [n for n, _ in events if n == "retry"] == []
