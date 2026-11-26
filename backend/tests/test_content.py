import json

from sqlalchemy import select

from app.content.build import build_messages, clean, item_file, make_check
from app.content.generate import generate_one
from app.content.lists import CONTENT_DIR, Topic, load_topics
from app.content.review import all_items, render, set_review
from app.content.seed import seed
from app.models import ContentItem, ContentKind, Entry, Mistake, Mode
from tests.conftest import AJAX, PREFIX, login, make_user

PHRASAL = {
    "spanish": ["superar", "recuperarse de"],
    "meanings": [
        {
            "definition": "to recover from an illness or a bad experience",
            "spanish": "superar, recuperarse de",
            "pattern": "get over sth",
            "separable": False,
            "example": "It took her months to get over the flu.",
            "example_es": "Tardó meses en recuperarse de la gripe.",
        }
    ],
    "formal": "recover from",
    "note_es": None,
}


def grammar(lang: str) -> dict:
    es = lang == "es"
    return {
        "summary": "Usamos el present perfect para experiencias y para el tiempo que no ha terminado."
        if es
        else "We use the present perfect for experiences and for time that has not finished.",
        "explanation_md": "En inglés usamos el *present perfect* cuando el periodo de tiempo no ha terminado y no "
        "decimos cuándo pasó."
        if es
        else "In English we use the *present perfect* when the time period is not finished and we do not say when.",
        "examples": [{"en": "I have been to Paris.", "es": "He estado en París."}],
        "common_mistakes": [
            {
                "wrong": "I have seen him yesterday.",
                "right": "I saw him yesterday.",
                "why": "Con una fecha terminada se usa el pasado simple, no el present perfect."
                if es
                else "With a finished time you use the past simple, not the present perfect.",
            }
        ],
        "practice": [
            {"front": "I ____ him yesterday. (see)", "back": "I saw him yesterday."},
            {"front": "She ___ here since 2020. (live)", "back": "She has lived here since 2020."},
            {"front": "We ___ never ___ sushi. (try)", "back": "We have never tried sushi."},
        ],
    }


GET_OVER = Topic(ContentKind.phrasal_verb, "get-over", "B1", "get over", ["collocation"])
PERFECT = Topic(ContentKind.grammar, "present-perfect", "B1", "The present perfect", ["verb_tense"])
ACTUALLY = Topic(
    ContentKind.confusable,
    "actually-actualmente",
    "A2",
    "actually ≠ actualmente",
    ["false_friend"],
    ["actually"],
    "actualmente",
)


def write_item(base, topic: Topic, data: dict, status: str = "approved") -> None:
    d = base / topic.kind.value
    d.mkdir(parents=True, exist_ok=True)
    item = item_file(topic, data, {"model": "test", "profile": "local", "prompt_version": "1", "date": "2026-11-18"})
    if status != "pending":
        item = set_review(item, status, "test", [])
    (d / f"{topic.key}.json").write_text(json.dumps(item, ensure_ascii=False))


async def seed_sample(app, tmp_path) -> None:
    write_item(tmp_path, GET_OVER, PHRASAL)
    write_item(tmp_path, PERFECT, {"es": clean(ContentKind.grammar, grammar("es")), "en": grammar("en")})
    async with app.state.db.sessions() as s:
        assert await seed(s, tmp_path) == (2, 0)


# --- lists, prompts, checks ---------------------------------------------------------------------


def test_curated_lists_load():
    sizes = {k: len(load_topics(k)) for k in ContentKind}
    assert sizes[ContentKind.phrasal_verb] >= 300 and sizes[ContentKind.grammar] >= 60
    ff = next(t for t in load_topics(ContentKind.confusable) if t.key == "library-libreria")
    assert ff.spanish == "librería" and ff.title == "library ≠ librería" and ff.categories == ["false_friend"]
    assert (CONTENT_DIR / "lists").is_dir()


def test_messages_and_checks():
    system, user = build_messages(ACTUALLY, "en")
    assert "in English" in system["content"] and "A2" in system["content"] and "$" not in system["content"]
    assert '"actualmente"' in user["content"]

    assert make_check(GET_OVER, None)(PHRASAL) is None
    bad = {**PHRASAL, "meanings": [{**PHRASAL["meanings"][0], "example": "She recovered quickly."}]}
    assert "must use" in make_check(GET_OVER, None)(bad)
    # A meaning of a different phrasal verb is dropped, not fatal, if a good one remains.
    put_up = Topic(ContentKind.phrasal_verb, "put-up-with", "B1", "put up with")
    mixed = {**PHRASAL, "meanings": [
        {**PHRASAL["meanings"][0], "example": "I can't put up with this noise."},
        {**PHRASAL["meanings"][0], "example": "Can you put me up for the night?"},
    ]}  # fmt: skip
    assert make_check(put_up, None)(mixed) is None
    assert [m["example"] for m in clean(ContentKind.phrasal_verb, mixed, put_up)["meanings"]] == [
        "I can't put up with this noise."
    ]

    assert make_check(PERFECT, "es")(grammar("es")) is None
    assert "must be in Spanish" in make_check(PERFECT, "es")(grammar("en"))
    no_blank = {**grammar("es"), "practice": [{"front": "I saw him.", "back": "I saw him."}]}
    assert "needs a blank" in make_check(PERFECT, "es")(no_blank)
    assert clean(ContentKind.grammar, grammar("es"))["practice"][0]["front"] == "I _____ him yesterday. (see)"
    messy = {
        **grammar("en"),
        "examples": [{"en": "*I need a pen.*", "es": "*Necesito un bolígrafo.*"}],
        "common_mistakes": [{"wrong": "*A cat.*", "right": "A cat.", "why": "x"}, grammar("en")["common_mistakes"][0]],
    }
    cleaned = clean(ContentKind.grammar, messy)
    assert cleaned["examples"] == [{"en": "I need a pen.", "es": "Necesito un bolígrafo."}]
    assert [m["wrong"] for m in cleaned["common_mistakes"]] == ["I have seen him yesterday."]


async def test_generate_retries_on_failed_check(app, backend):
    backend.responses = [grammar("en"), grammar("es")]  # first answer in the wrong language
    res = await generate_one(app.state.llm, PERFECT, "es", Mode.quick)
    assert not isinstance(res, str) and res.retried
    assert res.data["summary"].startswith("Usamos") and res.data["practice"][1]["front"].startswith("She _____")
    assert "must be in Spanish" in backend.calls[1]["messages"][-1]["content"]


async def test_generate_reports_persistent_failure(app, backend):
    backend.responses = [grammar("en"), grammar("en")]
    res = await generate_one(app.state.llm, Topic(**{**PERFECT.__dict__, "key": "other"}), "es", Mode.quick)
    assert res == "still failing its checks after a retry"


async def test_seed_is_idempotent_and_versions_changes(app, tmp_path):
    await seed_sample(app, tmp_path)
    async with app.state.db.sessions() as s:
        assert await seed(s, tmp_path) == (0, 0)
    write_item(tmp_path, GET_OVER, {**PHRASAL, "formal": "overcome"})
    async with app.state.db.sessions() as s:
        assert await seed(s, tmp_path) == (0, 1)
        row = await s.scalar(select(ContentItem).where(ContentItem.key == "get-over"))
        assert row.version == 2 and row.data["formal"] == "overcome"


async def test_only_approved_items_are_published(app, tmp_path):
    write_item(tmp_path, GET_OVER, PHRASAL, status="pending")
    write_item(tmp_path, PERFECT, {"es": grammar("es"), "en": grammar("en")}, status="needs_human")
    write_item(tmp_path, ACTUALLY, {"es": grammar("es"), "en": grammar("en")})
    async with app.state.db.sessions() as s:
        assert await seed(s, tmp_path) == (1, 0)
        assert [r.key for r in (await s.scalars(select(ContentItem))).all()] == ["actually-actualmente"]


def test_review_helpers(tmp_path):
    write_item(tmp_path, GET_OVER, PHRASAL, status="pending")
    [(_, item)] = all_items(tmp_path)
    assert item["review"] == {"status": "pending"}
    flagged = set_review(item, "needs_human", "claude", ["Check meaning 2"])
    assert flagged["review"]["status"] == "needs_human" and flagged["review"]["notes"] == ["Check meaning 2"]
    text = render(flagged)
    assert "get over" in text and "recover from" in text and "It took her months" in text


# --- API ----------------------------------------------------------------------------------------


async def test_browse_detail_and_language_variant(app, client, tmp_path):
    await seed_sample(app, tmp_path)
    await make_user(app)
    await make_user(app, "bob", explain_lang="en")
    await login(client)

    body = (await client.get(f"{PREFIX}/content/phrasal_verb")).json()
    assert body["counts"] == {"B1": 1} and body["items"][0]["summary"] == "superar, recuperarse de"
    assert (await client.get(f"{PREFIX}/content/phrasal_verb", params={"level": "A2"})).json()["items"] == []
    assert len((await client.get(f"{PREFIX}/content/grammar", params={"category": "verb_tense"})).json()["items"]) == 1

    detail = (await client.get(f"{PREFIX}/content/grammar/present-perfect")).json()
    assert detail["lang"] == "es" and detail["data"]["summary"].startswith("Usamos")
    assert (await client.get(f"{PREFIX}/content/grammar/nope")).status_code == 404
    assert (await client.get(f"{PREFIX}/content/nope")).status_code == 422

    await client.post(f"{PREFIX}/auth/logout", headers=AJAX)
    await login(client, "bob")
    detail = (await client.get(f"{PREFIX}/content/grammar/present-perfect")).json()
    assert detail["lang"] == "en" and detail["data"]["summary"].startswith("We use")


async def test_search(app, client, tmp_path):
    await seed_sample(app, tmp_path)
    await make_user(app)
    await login(client)
    found = (await client.get(f"{PREFIX}/content/search", params={"q": "¿Cuándo uso el present perfect?"})).json()
    assert [i["key"] for i in found] == ["present-perfect"]
    assert (await client.get(f"{PREFIX}/content/search", params={"q": "get over"})).json()[0]["key"] == "get-over"
    assert (await client.get(f"{PREFIX}/content/search", params={"q": "the difference"})).json() == []


async def test_add_to_deck_once(app, client, tmp_path):
    await seed_sample(app, tmp_path)
    await make_user(app)
    await login(client)
    r = await client.post(f"{PREFIX}/content/grammar/present-perfect/cards", headers=AJAX)
    assert r.status_code == 201 and r.json()["created"] == 3
    assert r.json()["cards"][1]["front"] == "She _____ here since 2020. (live)"
    r = await client.post(f"{PREFIX}/content/grammar/present-perfect/cards", headers=AJAX)
    assert r.status_code == 200 and r.json() == {**r.json(), "created": 0, "existing": 3}

    r = await client.post(f"{PREFIX}/content/phrasal_verb/get-over/cards", headers=AJAX)
    card = r.json()["cards"][0]
    assert card["type"] == "phrasal_verb" and card["front"] == "get over"
    assert card["back"].startswith("superar; recuperarse de\n") and card["extra"]["pattern"] == "get over sth"
    listed = (await client.get(f"{PREFIX}/content/grammar")).json()["items"][0]
    assert listed["in_deck"] == 3


async def test_focus_area_links_to_topic(app, client, tmp_path):
    await seed_sample(app, tmp_path)
    user = await make_user(app)
    await login(client)
    async with app.state.db.sessions() as s:
        e = Entry(user_id=user.id, kind="write", input="x", output={}, profile="local", model="m")
        s.add(e)
        await s.flush()
        s.add(
            Mistake(
                user_id=user.id, entry_id=e.id, category="verb_tense", original="a", correction="b", explanation="c"
            )
        )
        await s.commit()
    focus = (await client.get(f"{PREFIX}/progress/summary")).json()["focus"]
    assert focus[0]["topic"] == {"kind": "grammar", "key": "present-perfect", "title": "The present perfect"}


def test_committed_content_files_are_valid():
    """Every file in backend/content passes the same schema the generator used (catches hand edits)."""
    from app.content.build import PER_LANGUAGE, SCHEMAS
    from app.content.review import STATUSES

    items = all_items(CONTENT_DIR)
    assert items, "no content files"
    for path, item in items:
        kind = ContentKind(item["kind"])
        assert item["key"] == path.stem and path.parent.name == kind.value, path
        assert item.get("review", {}).get("status") in STATUSES, path
        variants = [item["data"][lang] for lang in ("es", "en")] if kind in PER_LANGUAGE else [item["data"]]
        for v in variants:
            SCHEMAS[kind].model_validate(v)
            if kind in PER_LANGUAGE:
                assert all("_____" in p["front"] for p in v["practice"]), (path, "practice card without a blank")
