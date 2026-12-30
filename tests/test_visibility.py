import json
from datetime import UTC, datetime, timedelta

import pytest

import monitor
import store


@pytest.fixture
def setup(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    store.init()
    return tmp_path


def test_stale_failure_and_reconnect(setup):
    start = datetime.now(UTC)
    assert monitor.status()["state"] == "unknown"
    monitor.record("published", run=1, now=start)
    assert monitor.status(now=start + timedelta(seconds=61))["state"] == "stale"
    monitor.record("unavailable", now=start + timedelta(seconds=10))
    failed = monitor.status(now=start + timedelta(seconds=11))
    assert failed["state"] == "unavailable" and failed["success"] == start.isoformat()
    monitor.record("unchanged", run=1, now=start + timedelta(seconds=20))
    recovered = monitor.status(now=start + timedelta(seconds=21))
    assert recovered["success"] != failed["success"] and recovered["published"] == start.isoformat()


def test_corrupt_and_future(setup):
    (setup / "relay-health.json").write_text('{"state":"private"}')
    assert monitor.status()["state"] == "unknown"
    monitor.record("published", run=1, now=datetime.now(UTC) + timedelta(hours=3))
    assert monitor.status()["state"] == "stale"


def test_pending_and_auth(setup, monkeypatch):
    import secrets

    from fastapi.testclient import TestClient

    import main

    secret = secrets.token_hex(30)
    monkeypatch.setenv("OPS_KEY", secret)
    store.refresh(
        [("demo.csv", b"order,date,region,channel,sales,cost\nX,2026-01-12,East,Direct,100,45\n")],
        0,
    )
    monitor.record("unchanged", run=1)
    with TestClient(main.app) as c:
        assert c.get("/api/relay").status_code == 401
        auth = {"Authorization": "Bearer " + secret}
        assert c.get("/api/relay", headers=auth).json()["state"] == "unchanged"
        store.refresh(
            [
                (
                    "demo.csv",
                    b"order,date,region,channel,sales,cost\nY,2026-01-12,East,Direct,300,45\n",
                )
            ],
            1,
        )
        result = c.get("/api/relay", headers=auth).json()
        assert result["state"] == "pending" and secret not in json.dumps(result)


def test_excessive_receipt(setup):
    monitor.record("published", run=1)
    with (setup / "relay-health.json").open("ab") as f:
        f.write(b" " * 2049)
    assert monitor.status() == {"state": "unknown"}
