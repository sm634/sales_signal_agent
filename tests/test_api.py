"""HTTP API smoke test (FastAPI TestClient, Replay mode, no network)."""
import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(db_path, monkeypatch):
    import api  # loads .env; remove the key afterwards so the test never calls OpenAI
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    return TestClient(api.app)


def test_demo_flow_over_http(client):
    s = client.get("/api/state").json()
    assert s["clock"]["day"] == 1 and [o["name"] for o in s["owners"]] == ["Marta Nowak", "Ana Marin", "Jan Novak", "Eva Nagy"]
    assert client.post("/api/settings", json={"mode": "live"}).status_code == 400  # no key: never silently substituted
    assert client.post("/api/scan").json()["counts"]["red"] == 1
    assert client.post("/api/next-day").json()["counts"]["red"] == 3
    p = client.get("/api/portfolio", params={"owner": "Marta Nowak"}).json()
    assert [c["id"] for c in p["buckets"]["red"]] == ["PL01"] and p["buckets"]["red"][0]["days_left"] == 7
    a = client.get("/api/accounts/PL01").json()
    assert a["driving_item_id"] == a["items"][0]["id"] and a["items"][0]["source_list"][0]["source_type"] == "procurement"
    ev = client.get(f"/api/events/{a['items'][0]['event_id']}").json()
    assert ev["event"]["trusted"] and ev["assessments"][0]["validation"] == "ok"
    topics = {t["topic"]: t for t in client.get("/api/sources").json()["topics"]}
    assert topics["procurement"]["signals"] >= 2 and topics["technology"]["events"] >= 1
    inbox = client.get("/api/inbox", params={"owner": "Marta Nowak"}).json()
    red = next(m for m in inbox if m["subject"].startswith("[RED] Amber"))
    assert client.get(f"/api/inbox/{red['id']}/eml").headers["content-type"].startswith("message/rfc822")
    cfg = client.get("/api/scout/config", params={"owner": "Marta Nowak"}).json()
    bad = cfg["config"] | {"thresholds": cfg["config"]["thresholds"] | {"active": {"red": 1, "yellow": 2}}}
    assert client.post("/api/scout/preview", json={"owner": "Marta Nowak", "config": bad}).status_code == 400
    assert "Signal Scout" in client.post("/api/scout/prompt", json={"config": cfg["config"]}).json()["prompt"]
    demo = client.get("/api/lab/demo").json()
    assert client.post("/api/lab/run", json={"account": demo["account"], "items": demo["items"][:3]}).json()["roll_up"]["colour"] == "red"
    assert "OPENAI_API_KEY" in client.post("/api/chat", json={"message": "hi"}).json()["answer"]
    assert client.get("/api/accounts/NOPE").status_code == 404
    assert client.get("/api/audit").json()["rejected_rows"]
