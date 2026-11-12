from tests.conftest import PREFIX


async def test_live(client):
    r = await client.get(f"{PREFIX}/health/live")
    assert r.status_code == 200 and r.json() == {"ok": True}


async def test_health_reports_each_dependency(client):
    r = await client.get(f"{PREFIX}/health")
    body = r.json()
    assert r.status_code == 200
    assert body["checks"]["db"]["ok"] is True
    # ollama/languagetool point at .invalid hosts in tests
    assert body["checks"]["ollama"]["ok"] is False
    assert body["checks"]["languagetool"]["ok"] is False
    assert body["ok"] is False
    assert body["llm_gates"]["local"] == {"active": 0, "waiting": 0}
