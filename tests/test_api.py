"""API-01 (schemas), API-02 (reviewer 403), API-03 (busy 409) + a single run end to end."""
import time

from fastapi.testclient import TestClient

from api.jobs import MANAGER, Job
from api.main import app

client = TestClient(app)


def test_api_01_schemas():
    s = client.get("/api/system").json()
    assert s["mode"] in ("experimenter", "reviewer") and s["machine"]["logical_cores"] >= 1
    sc = client.get("/api/scenario", params={"condition": "reduced", "seed": 2}).json()
    assert len(sc["slots"]) == 48 and len(sc["jobs"]) == 8 and sc["totals"]["gpus"] == 192
    assert sc["slots"][34]["limit_kw"] == 30.0
    c = client.get("/api/config").json()
    assert c["config"]["gpus"]["H100"]["count"] == 32
    assert "default" in client.get("/api/config/presets").json()["presets"]
    assert isinstance(client.get("/api/history").json()["batches"], list)
    assert client.get("/api/runs/nope").status_code == 404
    assert client.get("/api/scenario", params={"seed": 0}).status_code == 422


def test_api_single_run_end_to_end():
    r = client.post("/api/runs", json={"scheduler": "cadf", "power_condition": "reduced", "seed": 1})
    assert r.status_code == 200
    jid = r.json()["job_id"]
    for _ in range(300):
        if MANAGER.get(jid).status != "running":
            break
        time.sleep(0.1)
    assert MANAGER.get(jid).status == "done"
    assert any(e["type"] == "slot" for e in MANAGER.get(jid).events)          # live slot counter
    run = client.get(f"/api/runs/{r.json()['run_id']}").json()
    assert run["scheduler"] == "cadf" and len(run["jobs"]) == 8
    ts = client.get(f"/api/runs/{r.json()['run_id']}/timeseries").json()
    assert len(ts) == 48 and "power_kw" in ts[0]
    csv = client.get(f"/api/export/{jid}.csv", params={"table": "runs"})
    assert csv.status_code == 200 and "co2_kg" in csv.text
    ev = client.get(f"/api/jobs/{jid}/events")
    assert "batch_done" in ev.text                                            # SSE stream


def test_api_02_reviewer_mode_403(monkeypatch):
    monkeypatch.setenv("VB_MODE", "reviewer")
    assert client.get("/api/system").json()["mode"] == "reviewer"
    assert client.post("/api/runs", json={}).status_code == 403
    assert client.post("/api/batches", json={"kind": "grid"}).status_code == 403
    assert client.post("/api/benchmarks", json={}).status_code == 403
    assert client.delete("/api/runs/x").status_code == 403
    assert client.post("/api/config/presets", json={"name": "x", "yaml": "a: 1"}).status_code == 403
    assert client.get("/api/scenario").status_code == 200          # reading still works


def test_api_03_busy_409(monkeypatch):
    fake = Job("busy-job", "grid", total=40)
    monkeypatch.setattr(MANAGER, "current", fake)
    r = client.post("/api/batches", json={"kind": "grid", "workers": 2})
    assert r.status_code == 409 and "busy" in r.json()["detail"]
    assert client.get("/api/system").json()["busy"] is True


def test_config_preset_validation():
    bad = client.post("/api/config/presets", json={"name": "bad", "yaml": "gpus: 3"})
    assert bad.status_code == 422
