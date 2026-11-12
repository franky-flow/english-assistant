from datetime import timedelta

from sqlalchemy import select, update

from app.db import utcnow
from app.models import UserSession
from tests.conftest import AJAX, PREFIX, login, make_user


async def test_login_sets_httponly_cookie_scoped_to_base_path(app, client):
    await make_user(app)
    r = await login(client)
    assert r.status_code == 200
    assert r.json()["username"] == "alice"
    cookie = r.headers["set-cookie"]
    assert "ea_session=" in cookie and "HttpOnly" in cookie and "Path=/assistant/" in cookie
    assert "samesite=lax" in cookie.lower()


async def test_username_is_case_insensitive(app, client):
    await make_user(app)
    assert (await login(client, username="  Alice ")).status_code == 200


async def test_wrong_password_and_unknown_user_look_the_same(app, client):
    await make_user(app)
    a = await login(client, password="wrong password!")
    b = await login(client, username="nobody")
    assert a.status_code == b.status_code == 401
    assert a.json() == b.json()


async def test_inactive_user_cannot_log_in(app, client):
    await make_user(app, is_active=False)
    assert (await login(client)).status_code == 401


async def test_rate_limit_after_repeated_failures(app, client):
    await make_user(app)
    for _ in range(app.state.settings.login_max_failures):
        assert (await login(client, password="nope nope nope")).status_code == 401
    r = await login(client)  # even the right password is blocked now
    assert r.status_code == 429
    assert int(r.headers["retry-after"]) > 0


async def test_me_requires_session(app, client):
    assert (await client.get(f"{PREFIX}/auth/me")).status_code == 401
    await make_user(app)
    await login(client)
    r = await client.get(f"{PREFIX}/auth/me")
    assert r.status_code == 200 and r.json()["cefr_level"] == "B1"


async def test_mutations_require_ajax_header(app, client):
    await make_user(app)
    r = await client.post(f"{PREFIX}/auth/login", json={"username": "alice", "password": "correct horse battery"})
    assert r.status_code == 403


async def test_update_settings(app, client):
    await make_user(app)
    await login(client)
    r = await client.patch(f"{PREFIX}/me/settings", json={"cefr_level": "C1", "explain_lang": "en"}, headers=AJAX)
    assert r.status_code == 200
    assert (r.json()["cefr_level"], r.json()["explain_lang"]) == ("C1", "en")
    bad = await client.patch(f"{PREFIX}/me/settings", json={"cefr_level": "Z9"}, headers=AJAX)
    assert bad.status_code == 422


async def test_users_cannot_grant_themselves_cloud_or_admin(app, client):
    await make_user(app)
    await login(client)
    r = await client.patch(f"{PREFIX}/me/settings", json={"cloud_allowed": True, "is_admin": True}, headers=AJAX)
    assert r.status_code == 200
    assert r.json()["cloud_allowed"] is False and r.json()["is_admin"] is False


async def test_logout_invalidates_session(app, client):
    await make_user(app)
    await login(client)
    token = client.cookies["ea_session"]
    assert (await client.post(f"{PREFIX}/auth/logout", headers=AJAX)).status_code == 204
    client.cookies.set("ea_session", token)  # replaying the old cookie must not work
    assert (await client.get(f"{PREFIX}/auth/me")).status_code == 401


async def test_expired_session_rejected(app, client):
    await make_user(app)
    await login(client)
    async with app.state.db.sessions() as s:
        await s.execute(update(UserSession).values(expires_at=utcnow() - timedelta(minutes=1)))
        await s.commit()
    assert (await client.get(f"{PREFIX}/auth/me")).status_code == 401


async def test_session_expiry_slides(app, client):
    await make_user(app)
    await login(client)
    old = utcnow() - timedelta(days=2)
    async with app.state.db.sessions() as s:
        await s.execute(update(UserSession).values(last_seen_at=old, expires_at=utcnow() + timedelta(days=1)))
        await s.commit()
    assert (await client.get(f"{PREFIX}/auth/me")).status_code == 200
    async with app.state.db.sessions() as s:
        sess = (await s.scalars(select(UserSession))).one()
        assert (sess.expires_at.replace(tzinfo=None) - utcnow().replace(tzinfo=None)) > timedelta(days=29)


async def test_change_password_logs_out_other_sessions(app, client):
    await make_user(app)
    await login(client)
    mine = client.cookies["ea_session"]
    await login(client)  # a second session (other device)
    other = client.cookies["ea_session"]
    client.cookies.set("ea_session", mine)
    r = await client.post(
        f"{PREFIX}/me/password",
        json={"current_password": "correct horse battery", "new_password": "a brand new password"},
        headers=AJAX,
    )
    assert r.status_code == 204
    assert (await client.get(f"{PREFIX}/auth/me")).status_code == 200
    client.cookies.set("ea_session", other)
    assert (await client.get(f"{PREFIX}/auth/me")).status_code == 401
