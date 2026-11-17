from tests.conftest import AJAX, PREFIX, login, make_user
from tests.test_lookup_ask import ASK, LOOKUP, post
from tests.test_write import ES_ANSWER, write


async def fill(client, backend):
    backend.responses = [ES_ANSWER, LOOKUP, ASK]
    w = (await write(client))[-1][1]
    lk = (await post(client, "/lookup", {"query": "librería"}))[-1][1]
    a = (await post(client, "/ask", {"question": "make or do with homework?"}))[-1][1]
    return w["entry_id"], lk["entry_id"], a["entry_id"]


async def test_history_list_filter_search_and_cursor(app, client, backend, lt):
    await make_user(app)
    await login(client)
    w, lk, a = await fill(client, backend)

    page = (await client.get(f"{PREFIX}/entries")).json()
    assert [i["id"] for i in page["items"]] == [a, lk, w] and page["next_cursor"] is None
    summaries = {i["kind"]: i["summary"] for i in page["items"]}
    assert summaries["write"] == "1 mistake · I agree with you."
    assert summaries["lookup"] == "librería: bookshop, bookstore"
    assert summaries["ask"].startswith("Usamos make para crear algo")

    assert [i["id"] for i in (await client.get(f"{PREFIX}/entries?kind=lookup")).json()["items"]] == [lk]
    assert [i["id"] for i in (await client.get(f"{PREFIX}/entries", params={"q": "homew"})).json()["items"]] == [a]
    assert (await client.get(f"{PREFIX}/entries", params={"q": "100%_"})).json()["items"] == []

    first = (await client.get(f"{PREFIX}/entries?limit=2")).json()
    assert [i["id"] for i in first["items"]] == [a, lk] and first["next_cursor"] == lk
    rest = (await client.get(f"{PREFIX}/entries?limit=2&cursor={lk}")).json()
    assert [i["id"] for i in rest["items"]] == [w] and rest["next_cursor"] is None


async def test_entry_detail_rebuilds_write_extras(app, client, backend, lt):
    await make_user(app)
    await login(client)
    w, lk, _ = await fill(client, backend)

    d = (await client.get(f"{PREFIX}/entries/{w}")).json()
    assert d["output"]["corrected"] == "I agree with you."
    assert {"op": "delete", "a": " am", "b": ""} in d["extra"]["diff"]
    assert d["extra"]["mistakes"][0]["card_id"] is None
    assert d["created_at"].endswith("Z")  # timezone-aware even on SQLite

    mid = d["extra"]["mistakes"][0]["id"]
    card = (await client.post(f"{PREFIX}/cards/from-mistake/{mid}", headers=AJAX)).json()["card"]
    d = (await client.get(f"{PREFIX}/entries/{w}")).json()
    assert d["extra"]["mistakes"][0]["card_id"] == card["id"]

    assert (await client.get(f"{PREFIX}/entries/{lk}")).json()["extra"] == {}

    # Deleting the entry removes its mistakes but keeps the card.
    assert (await client.delete(f"{PREFIX}/entries/{w}", headers=AJAX)).status_code == 204
    assert (await client.get(f"{PREFIX}/entries/{w}")).status_code == 404
    assert (await client.get(f"{PREFIX}/mistakes")).json()["items"] == []
    cards = (await client.get(f"{PREFIX}/cards")).json()["items"]
    assert cards[0]["id"] == card["id"] and cards[0]["source_mistake_id"] is None


async def test_history_is_private(app, client, backend, lt):
    await make_user(app)
    await make_user(app, "bob")
    await login(client)
    w, _, _ = await fill(client, backend)
    await client.post(f"{PREFIX}/auth/logout", headers=AJAX)
    await login(client, "bob")
    assert (await client.get(f"{PREFIX}/entries")).json()["items"] == []
    assert (await client.get(f"{PREFIX}/entries/{w}")).status_code == 404
    assert (await client.delete(f"{PREFIX}/entries/{w}", headers=AJAX)).status_code == 404
