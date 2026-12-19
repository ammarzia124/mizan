from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_has_no_secrets():
    r = client.get("/api/health")
    assert r.status_code == 200
    assert set(r.json()) == {"status", "mode"}


def test_week_5():
    r = client.get("/api/week/5")
    assert r.status_code == 200
    body = r.json()
    assert body["week"] == 5 and len(body["tiles"]) == 12


def test_bad_weeks_are_422_without_stack_traces():
    for bad in ("13", "0", "abc"):
        r = client.get(f"/api/week/{bad}")
        assert r.status_code == 422
        assert "error" in r.json() and "Traceback" not in r.text


def test_run_and_results():
    assert "weeks" in client.get("/api/run").json()
    assert "evaluation" in client.get("/api/results").json()


def test_no_endpoint_starts_runs():
    assert client.post("/api/run").status_code == 405
    paths = {r.path for r in app.routes}
    assert not any("start" in p or "simulate" in p for p in paths)


def test_cors_only_for_dashboard():
    ok = client.get("/api/health", headers={"Origin": "http://localhost:5500"})
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:5500"
    bad = client.get("/api/health", headers={"Origin": "http://evil.example"})
    assert "access-control-allow-origin" not in bad.headers
