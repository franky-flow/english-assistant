import httpx
import pytest
from sqlalchemy import func, select

from app.languagetool import LanguageTool, LTMatch
from app.models import Entry, Mistake
from app.write.diff import word_diff
from app.write.false_friends import find_false_friends
from app.write.langcheck import detect, wrong_language
from app.write.prompt import build_messages, prompt_version
from tests.conftest import AJAX, PREFIX, login, make_user, parse_sse

ES_ANSWER = {
    "corrected": "I agree with you.",
    "errors": [
        {
            "original": "I am agree",
            "correction": "I agree",
            "category": "verb_form",
            "explanation": "En inglés 'agree' es un verbo, no se usa con 'to be' como en español.",
        }
    ],
    "overall_feedback": "Muy bien, solo hay un error típico de los hispanohablantes.",
}

EN_ANSWER = {
    **ES_ANSWER,
    "errors": [
        {**ES_ANSWER["errors"][0], "explanation": "In English 'agree' is a verb, so you should not use it with 'be'."}
    ],
    "overall_feedback": "Good job, there is only one typical error in the sentence.",
}


class FakeLT:
    def __init__(self, matches: list[LTMatch] | None):
        self.matches = matches
        self.calls: list[str] = []

    async def check(self, text: str) -> list[LTMatch] | None:
        self.calls.append(text)
        return self.matches


LT_MATCH = LTMatch(
    offset=2,
    length=8,
    message="Did you mean 'I agree'?",
    replacements=["agree"],
    rule_id="BE_AGREE",
    category="GRAMMAR",
)


@pytest.fixture
def lt(app) -> FakeLT:
    app.state.lt = FakeLT([LT_MATCH])
    return app.state.lt


async def write(client, text="I am agree with you.", **kw):
    r = await client.post(f"{PREFIX}/write", json={"text": text, **kw}, headers=AJAX)
    assert r.status_code == 200, r.text
    return parse_sse(r.text)


async def test_write_streams_saves_and_logs_mistakes(app, client, backend, lt):
    await make_user(app)
    await login(client)
    backend.responses = [ES_ANSWER]

    events = await write(client)
    names = [n for n, _ in events]
    assert names[0] == "lt" and names[-1] == "done"
    assert "delta" in names
    assert events[0][1]["available"] is True
    assert events[0][1]["matches"][0]["rule_id"] == "BE_AGREE"

    done = events[-1][1]
    assert done["result"]["corrected"] == "I agree with you."
    assert {"op": "delete", "a": " am", "b": ""} in done["diff"]
    async with app.state.db.sessions() as s:
        entry = await s.get(Entry, done["entry_id"])
        assert entry.kind == "write" and entry.input == "I am agree with you."
        assert await s.scalar(select(func.count(Mistake.id))) == 1

    r = await client.get(f"{PREFIX}/mistakes")
    body = r.json()
    assert body["counts"] == {"verb_form": 1}
    assert body["items"][0]["correction"] == "I agree"


async def test_prompt_gets_lt_notes_and_false_friend_hints(app, client, backend, lt):
    await make_user(app)
    await login(client)
    backend.responses = [{**ES_ANSWER, "corrected": "Currently I work in a bookshop."}]

    events = await write(client, "Actually I work in a library.")
    user_msg = backend.calls[0]["messages"][1]["content"]
    assert "Actually I work in a library." in user_msg
    assert "Grammar checker notes:" in user_msg
    assert '"actually" means' in user_msg and '"library" means' in user_msg
    notes = events[-1][1]["false_friends"]
    assert [n["word"] for n in notes] == ["actually", "library"]
    assert notes[1]["instead"] == "bookshop, bookstore"
    assert "forms" not in notes[0]
    system = backend.calls[0]["messages"][0]["content"]
    assert "in Spanish" in system and "B1" in system


async def test_wrong_explanation_language_is_retried(app, client, backend, lt):
    await make_user(app)
    await login(client)
    backend.responses = [EN_ANSWER, ES_ANSWER]

    events = await write(client)
    assert ("retry", {"reason": "check_failed"}) in events
    assert events[-1][1]["result"]["overall_feedback"] == ES_ANSWER["overall_feedback"]
    feedback = backend.calls[1]["messages"][-1]["content"]
    assert "must be in Spanish" in feedback


async def test_answer_still_in_wrong_language_is_kept_but_not_cached(app, client, backend, lt):
    await make_user(app)
    await login(client)
    backend.responses = [EN_ANSWER, EN_ANSWER, ES_ANSWER]

    events = await write(client)
    assert events[-1][0] == "done"
    assert events[-1][1]["meta"]["cached"] is False

    events = await write(client)  # same text again: must ask the model, not reuse the bad answer
    assert len(backend.calls) == 3
    assert events[-1][1]["result"]["overall_feedback"] == ES_ANSWER["overall_feedback"]


async def test_cached_answer_still_creates_entry_for_each_user(app, client, backend, lt):
    await make_user(app)
    await make_user(app, "bob")
    backend.responses = [ES_ANSWER]
    await login(client)
    await write(client)
    await client.post(f"{PREFIX}/auth/logout", headers=AJAX)
    await login(client, "bob")
    events = await write(client)
    assert events[-1][1]["meta"]["cached"] is True
    assert len(backend.calls) == 1

    r = await client.get(f"{PREFIX}/mistakes")
    assert r.json()["counts"] == {"verb_form": 1}  # bob's own, not alice's too


async def test_noop_errors_are_dropped(app, client, backend, lt):
    await make_user(app)
    await login(client)
    noop = {"original": "with you", "correction": "with you", "category": "other", "explanation": "Está bien así."}
    backend.responses = [{**ES_ANSWER, "errors": [*ES_ANSWER["errors"], noop]}]
    events = await write(client)
    assert len(events[-1][1]["result"]["errors"]) == 1


async def test_write_works_without_languagetool(app, client, backend):
    app.state.lt = FakeLT(None)
    await make_user(app)
    await login(client)
    backend.responses = [ES_ANSWER]
    events = await write(client)
    assert events[0] == ("lt", {"available": False, "matches": []})
    assert events[-1][0] == "done"
    assert "Grammar checker notes" not in backend.calls[0]["messages"][1]["content"]


async def test_write_validation_and_auth(app, client, backend, lt):
    r = await client.post(f"{PREFIX}/write", json={"text": "hi"}, headers=AJAX)
    assert r.status_code == 401
    await make_user(app)
    await login(client)
    for bad in ["   ", "x" * 2001]:
        r = await client.post(f"{PREFIX}/write", json={"text": bad}, headers=AJAX)
        assert r.status_code == 422


async def test_quick_check(app, client, lt):
    await make_user(app)
    await login(client)
    r = await client.post(f"{PREFIX}/write/check", json={"text": "I am agree"}, headers=AJAX)
    assert r.json()["available"] is True
    assert r.json()["matches"][0]["replacements"] == ["agree"]
    r = await client.post(f"{PREFIX}/write/check", json={"text": "  "}, headers=AJAX)
    assert r.json() == {"available": True, "matches": []}
    assert lt.calls == ["I am agree"]


# --- units -----------------------------------------------------------------------------------------


def test_word_diff():
    ops = word_diff("She have 25 years.", "She is 25 years old.")
    assert "".join(o["a"] for o in ops) == "She have 25 years."
    assert "".join(o["b"] for o in ops) == "She is 25 years old."
    assert {"op": "replace", "a": "have", "b": "is"} in ops
    assert word_diff("Same.", "Same.") == [{"op": "equal", "a": "Same.", "b": "Same."}]


def test_language_detection():
    assert detect("En inglés usamos el verbo sin 'to be', como en la frase correcta.") == "es"
    assert detect("In English you should use the verb without 'be' in this sentence.") == "en"
    assert detect("OK.") is None
    # Quoted English examples inside a Spanish explanation must not flip the vote.
    assert wrong_language(['Se dice "I agree with the idea of the plan", no "I am agree".'], "es") is None
    assert wrong_language(["You should use the verb 'agree' without 'be' in the sentence."], "es") == "en"


def test_false_friends():
    found = {ff.word for ff in find_false_friends("Actually, I realised my parents were in the libraries.")}
    assert found == {"actually", "realize", "parents", "library"}
    assert find_false_friends("I went to the shop.") == []
    assert find_false_friends("factually") == []  # whole words only


def test_prompt_template():
    assert prompt_version() == "1"
    msgs = build_messages("Hi.", "C1", "en", [], [])
    assert "C1" in msgs[0]["content"] and "in English" in msgs[0]["content"]
    assert "$" not in msgs[0]["content"]
    assert "Grammar checker" not in msgs[1]["content"]


async def test_languagetool_client():
    seen = {}

    def handler(req: httpx.Request) -> httpx.Response:
        seen["form"] = dict(httpx.QueryParams(req.content.decode()))
        return httpx.Response(
            200,
            json={
                "matches": [
                    {
                        "offset": 0,
                        "length": 4,
                        "message": "Possible typo",
                        "replacements": [{"value": v} for v in ["a", "b", "c", "d"]],
                        "rule": {"id": "MORFOLOGIK", "category": {"id": "TYPOS"}},
                    }
                ]
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        out = await LanguageTool(http, "http://lt/").check("Teh cat")
    assert seen["form"] == {"text": "Teh cat", "language": "en-US", "motherTongue": "es"}
    assert out[0].replacements == ["a", "b", "c"] and out[0].category == "TYPOS"

    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(503))) as http:
        assert await LanguageTool(http, "http://lt").check("x") is None
