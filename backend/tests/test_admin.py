import httpx

from app.db import utcnow
from app.models import LLMCall
from tests.conftest import AJAX, PREFIX, login, make_user

NEW = {"username": "Carmen", "display_name": "Carmen", "password": "a long enough password", "cefr_level": "A2"}


async def test_admin_only(app, client):
    await make_user(app)
    await login(client)
    for method, path in [("get", "/admin/users"), ("post", "/admin/users"), ("get", "/admin/usage")]:
        r = await client.request(method, f"{PREFIX}{path}", json=NEW if method == "post" else None, headers=AJAX)
        assert r.status_code == 403, path


async def test_create_list_and_login_as_new_user(app, client):
    await make_user(app, "root", is_admin=True)
    await login(client, "root")
    r = await client.post(f"{PREFIX}/admin/users", json=NEW, headers=AJAX)
    assert r.status_code == 201
    body = r.json()
    assert body["username"] == "carmen" and body["cefr_level"] == "A2" and body["cloud_allowed"] is False
    assert (await client.post(f"{PREFIX}/admin/users", json=NEW, headers=AJAX)).status_code == 409
    short = {**NEW, "username": "x2", "password": "short"}
    assert (await client.post(f"{PREFIX}/admin/users", json=short, headers=AJAX)).status_code == 422

    users = (await client.get(f"{PREFIX}/admin/users")).json()
    assert [u["username"] for u in users] == ["root", "carmen"]
    assert users[0]["last_seen"] is not None and users[1]["last_seen"] is None

    await client.post(f"{PREFIX}/auth/logout", headers=AJAX)
    assert (await login(client, "carmen", NEW["password"])).status_code == 200


async def test_update_disable_and_reset_password(app, client):
    await make_user(app, "root", is_admin=True)
    bob = await make_user(app, "bob")
    await login(client, "root")
    r = await client.patch(
        f"{PREFIX}/admin/users/{bob.id}", json={"cloud_allowed": True, "cloud_daily_limit": 5}, headers=AJAX
    )
    assert r.json()["cloud_allowed"] is True and r.json()["cloud_daily_limit"] == 5

    # bob logs in elsewhere, then gets disabled: his session stops working.
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as other:
        await login(other, "bob")
        assert (await other.get(f"{PREFIX}/auth/me")).status_code == 200
        await client.patch(f"{PREFIX}/admin/users/{bob.id}", json={"is_active": False}, headers=AJAX)
        assert (await other.get(f"{PREFIX}/auth/me")).status_code == 401
        assert (await login(other, "bob")).status_code == 401

        await client.patch(f"{PREFIX}/admin/users/{bob.id}", json={"is_active": True}, headers=AJAX)
        r = await client.post(
            f"{PREFIX}/admin/users/{bob.id}/password", json={"password": "brand new password!"}, headers=AJAX
        )
        assert r.status_code == 204
        assert (await login(other, "bob", "brand new password!")).status_code == 200

    assert (await client.patch(f"{PREFIX}/admin/users/999", json={"is_active": True}, headers=AJAX)).status_code == 404


async def test_admin_cannot_lock_themselves_out(app, client):
    root = await make_user(app, "root", is_admin=True)
    await login(client, "root")
    for change in ({"is_admin": False}, {"is_active": False}):
        r = await client.patch(f"{PREFIX}/admin/users/{root.id}", json=change, headers=AJAX)
        assert r.status_code == 400


async def test_usage(app, client):
    root = await make_user(app, "root", is_admin=True)
    await login(client, "root")
    async with app.state.db.sessions() as s:
        base = {"model": "m", "created_at": utcnow()}
        s.add_all(
            [
                LLMCall(user_id=root.id, task="write", profile="local", tokens_out=100, latency_ms=30000, **base),
                LLMCall(user_id=root.id, task="write", profile="local", tokens_out=100, latency_ms=20000, **base),
                LLMCall(user_id=root.id, task="write", profile="local", cache_hit=True, **base),
                LLMCall(user_id=None, task="content_grammar", profile="cloud", tokens_out=600, cost_usd=0.01, **base),
                LLMCall(user_id=root.id, task="ask", profile="local", ok=False, error="Timeout", **base),
            ]
        )
        await s.commit()
    body = (await client.get(f"{PREFIX}/admin/usage", params={"days": 7})).json()
    t = body["totals"]
    assert (t["calls"], t["cache_hits"], t["failed"], t["tokens_out"]) == (4, 1, 1, 800)
    assert t["cost_usd"] == 0.01
    by_task = {r["key"]: r for r in body["by_task"]}
    assert by_task["write"]["calls"] == 2 and by_task["write"]["avg_latency_s"] == 25.0
    assert {r["key"] for r in body["by_user"]} == {"root", "(system)"}
    assert len(body["by_day"]) == 1 and body["by_day"][0]["calls"] == 4
    assert body["recent_errors"][0]["error"] == "Timeout" and body["recent_errors"][0]["username"] == "root"
