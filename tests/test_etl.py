import base64
import io
import secrets
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

import openpyxl
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

import main
import schedule_reports as job
import store
from pipeline import calendar, money

FILES = [
    (p.name, p.read_bytes()) for p in Path("examples").iterdir() if p.suffix in (".xlsx", ".csv")
]
HEADER = b"order,date,region,channel,sales,cost\n"
ONE = HEADER + b"X,2026-03-11,East,Web,4.15,1.33\n"


@pytest.fixture(autouse=True)
def state(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "db"))
    monkeypatch.setenv("OPS_KEY", secrets.token_hex(32))
    store.init()


def batch(files, expected=0):
    return dict(
        expected=expected,
        files=[dict(name=n, content=base64.b64encode(raw).decode()) for n, raw in files],
    )


def test_api():
    import os

    with TestClient(main.app, headers={"Authorization": "Bearer " + os.environ["OPS_KEY"]}) as c:
        assert c.get("/api/dashboard").json()["id"] == 0
        assert c.post("/api/import", json=batch(FILES)).json() == {"id": 1, "replayed": False}
        assert c.post("/api/import", json=batch(FILES[::-1])).json()["replayed"]
        d = c.get("/api/dashboard").json()
        assert (d["orders"], d["duplicates"], d["excluded"], d["unknown"]) == (72, 1, 3, 1)
        assert (d["sales"], d["cost"], d["profit"]) == (4403200, 2747132, 1656068)
        assert sum(m["sales"] for m in d["months"]) == 4403200
        assert c.get("/api/dashboard?month=2026-01").json()["sales"] == 584200
        assert c.get("/api/dashboard", params={"region": "x' OR 1=1 --"}).json()["orders"] == 0
        assert c.get("/api/dashboard?region=North&channel=Web").json()["orders"] == 6
        assert c.get("/api/dashboard?run=2").status_code == 404
        r = c.get("/api/report/1")
        assert r.status_code == 200
        book = openpyxl.load_workbook(io.BytesIO(r.content), data_only=True)
        assert book["Overview"]["C4"].value == 44032
        assert book["Sales"].max_row == 75 and book["Exceptions"].max_row == 6
        assert (
            round(sum(row[4].value - row[5].value for row in list(book["Sales"].rows)[3:]), 2)
            == 16560.68
        )
        assert book["Checks"]["D5"].value == 0
        formulas = openpyxl.load_workbook(io.BytesIO(r.content))
        assert formulas["Overview"]["C4"].value == "=SUBTOTAL(109,Sales!E$4:E$75)"
        assert formulas["Sales"]["G4"].value == "=E4-F4"
        assert c.get("/api/report/1", headers={"Authorization": "Bearer wrong"}).status_code == 401
        assert c.post("/api/import", json=batch([("../oops.csv", ONE)])).status_code == 422
        assert (
            c.post(
                "/api/import", json=batch([("x.csv", ONE)]), headers={"Authorization": ""}
            ).status_code
            == 401
        )
        assert c.post("/api/import", json=batch([("x.csv", ONE)], 1)).json()["id"] == 2
        assert c.get("/api/dashboard?run=1").json()["orders"] == 72
        assert c.get("/api/dashboard").json()["profit"] == 282
        assert c.get("/api/report/2").status_code == 200


@pytest.mark.parametrize(
    "raw,output", [("$1,450.70", 145070), ("1.450,70", 145070), ("2,9", 290), (0, 0), (7.04, 704)]
)
def test_formats(raw, output):
    assert money(raw) == output


@pytest.mark.parametrize(
    "bad", ["1,450", "1e4", "-0.25", "12.001", "NaN", None, "+5", True, "€2.20"]
)
def test_money_rejected(bad):
    with pytest.raises(ValueError):
        money(bad)


def test_dates():
    assert calendar("01/02/2026") == "2026-02-01"
    with pytest.raises(ValueError):
        calendar("29/02/2026")


def test_collision():
    source = (
        ONE + b"X,2026-03-11,East,Web,4.55,1.33\nY,2026-02-04,,Web,0,2\n=BAD,2026-02-01,X,Y,2,2\n"
    )
    store.refresh([("a.csv", source)], 0)
    d = store.dashboard()
    assert (d["accepted"], d["excluded"], d["unknown"], d["profit"]) == (1, 3, 1, -200)
    assert [r[-1] for r in d["errors"]].count("Conflicting order") == 2


def test_formula_and_malformed():
    wb = openpyxl.Workbook()
    wb.active.append(HEADER.decode().strip().split(","))
    wb.active.append(["X", "2026-03-11", "East", "Web", "=1+1", 4])
    buf = io.BytesIO()
    wb.save(buf)
    for n, raw in [
        ("a.xlsx", buf.getvalue()),
        ("a.xlsx", b"junk"),
        ("bad.csv", b"abc"),
        ("a.csv", HEADER),
        ("a.xlsm", ONE),
    ]:
        with pytest.raises(HTTPException):
            store.refresh([(n, raw)], 0)
    assert store.dashboard()["id"] == 0


def test_race():
    def run(i):
        try:
            return store.refresh([("x.csv", ONE.replace(b"4.15", str(i).encode()))], 0)["id"]
        except HTTPException as e:
            return e.status_code

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(run, [4, 9])) == [1, 409]


def test_reconciliation_and_rollback():
    store.refresh([("x.csv", ONE)], 0)
    with pytest.raises(ArithmeticError):
        store.reconcile([("X", None, None, None, 415, 133)], (1, 414, 133))
    with patch("store.build", side_effect=OSError("disk")):
        with pytest.raises(OSError):
            store.refresh(FILES, 1)
    assert store.dashboard()["sales"] == 415 and store.dashboard()["id"] == 1


def test_schedule(tmp_path):
    inbox = tmp_path / "in"
    out = tmp_path / "reports"
    inbox.mkdir()
    file = inbox / "orders.csv"
    file.write_bytes(ONE)
    job.seal(inbox)
    job.loop(inbox, out, 0.02, 2)
    assert store.dashboard()["id"] == 1
    original = (out / "latest.xlsx").read_bytes()
    file.write_bytes(ONE.replace(b"4.15", b"9.80"))
    with pytest.raises(ValueError):
        job.tick(inbox, out)
    assert (out / "latest.xlsx").read_bytes() == original
    job.seal(inbox)
    job.tick(inbox, out)
    assert store.dashboard()["sales"] == 980 and store.dashboard()["id"] == 2
    assert (out / "latest.xlsx").read_bytes() != original


def test_unpublished_failure():
    import os

    with TestClient(main.app, headers={"Authorization": "Bearer " + os.environ["OPS_KEY"]}) as c:
        with patch("store.reconcile", side_effect=ArithmeticError("private")):
            response = c.post("/api/import", json=batch(FILES))
        assert response.status_code == 503 and "private" not in response.text
        assert c.get("/api/dashboard").json()["id"] == 0
        assert c.post("/api/import", json=batch(FILES)).status_code == 200


def test_native_sample():
    from zipfile import ZipFile

    with ZipFile("docs/native-demo.xlsx") as z:
        assert "xl/pivotTables/pivotTable1.xml" in z.namelist()
        assert "ByChannel" in z.read("xl/connections.xml").decode()
        assert "customXml/item1.xml" in z.namelist()
