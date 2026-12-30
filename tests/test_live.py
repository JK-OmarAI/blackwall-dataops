"""Use an empty, disposable database only for the integration test."""

import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

import psycopg
import pytest

import live
import store


def test_query_contract():
    root = Path("powerbi/live")
    report = root / "DataOps.Report"
    model = json.loads((root / "DataOps.SemanticModel/model.bim").read_bytes())
    table = model["model"]["tables"][0]
    part = table["partitions"][0]
    assert part["mode"] == "directQuery"
    query = " ".join(part["source"]["expression"])
    assert (
        "PostgreSQL.Database" in query
        and 'Schema="reporting"' in query
        and 'Item="ledger"' in query
    )
    assert "Base64" not in query and "password" not in query.lower()
    assert len(list((report / "definition/pages").glob("*/visuals/*/visual.json"))) == 7
    page = json.loads(next((report / "definition/pages").glob("*/page.json")).read_bytes())
    refresh = page["objects"]["pageRefresh"][0]["properties"]
    for key, value in (("show", "true"), ("refreshType", "'APR'"), ("duration", "'PT15S'")):
        assert refresh[key]["expr"]["Literal"]["Value"] == value
    assert (
        'PostgreSQL.Database("127.0.0.1:58216", "dataops", [CreateNavigationProperties=false])'
        in query
    )


def test_bounded_retry(capsys):
    with (
        patch("live.publish", side_effect=[OSError("private"), "published"]),
        patch("live.time.sleep") as sleep,
    ):
        live.watch(2, cycles=2)
    sleep.assert_called_once_with(2)
    logs = capsys.readouterr().out
    assert "private" not in logs and "published" in logs and "Sync failed" in logs


@pytest.mark.skipif(
    os.getenv("PGDATABASE") != "dataops_relay_test", reason="Set up dedicated test database"
)
def test_replication(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    assert os.getenv("PGHOST") == "127.0.0.1" and os.getenv("PGUSER") == "ops_writer"
    store.init()

    def totals():
        with psycopg.connect() as db:
            return db.execute('SELECT COUNT(*),SUM("SalesUSD") FROM reporting.ledger').fetchone()

    def ingest(amt, expected):
        csv = f"order,date,region,channel,sales,cost\nX,2026-01-12,East,Direct,{amt},120\n"
        return store.refresh([("check.csv", csv.encode())], expected)

    assert totals() == (0, None)
    assert live.publish() == "empty"
    ingest(350, 0)
    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(lambda _: live.publish(), range(2))) == ["published", "unchanged"]
    assert totals() == (1, 350)
    ingest(650, 1)
    with patch("store.reconcile", side_effect=ArithmeticError), pytest.raises(ArithmeticError):
        live.publish()
    assert totals() == (1, 350)
    with ThreadPoolExecutor(1) as pool:
        running = pool.submit(live.watch, 0.4, 5)
        for expected, amount in [(2, 650), (3, 880)]:
            end = time.monotonic() + 4
            while totals() != (1, amount):
                assert time.monotonic() < end
                time.sleep(0.05)
            if expected == 2:
                ingest(880, 2)
        running.result()
    assert totals() == (1, 880)
    # Same row count and totals can conceal dimensional drift on replay.
    with psycopg.connect() as db:
        db.execute("DELETE FROM reporting.ledger")
        db.execute("INSERT INTO reporting.ledger VALUES('X','2026-01','West','Direct',880,120)")
    with pytest.raises(ArithmeticError):
        live.publish()
    assert json.loads((tmp_path / "relay-health.json").read_bytes())["state"] == "error"
    with store.db(True) as db:
        db.execute("UPDATE runs SET digest='unexpected' WHERE id=3")
    with pytest.raises(ValueError):
        live.publish()
    assert totals() == (1, 880)
