"""Exercise the portable ledger and verify the packaged Power BI report contract."""

import base64
import json
from decimal import Decimal
from zipfile import ZipFile

import openpyxl
import pytest

from scripts.build_powerbi import MODEL, SAMPLE, model


def test_rebuild_and_controls():
    actual = json.loads(MODEL.read_bytes())
    assert actual == model(SAMPLE)
    table = actual["model"]["tables"][0]
    source = table["partitions"][0]["source"]
    assert source["type"] == "m"
    rows = json.loads(base64.b64decode(source["expression"][1].split('"')[1]), parse_float=Decimal)
    assert len({r[0] for r in rows}) == len(rows) == 72
    for subset, sales, profit in [
        (rows, 44032, "16560.68"),
        ([r for r in rows if r[1] == "2026-01"], 5842, "2197.52"),
    ]:
        assert sum(r[4] for r in subset) == sales
        assert sum(r[4] - r[5] for r in subset) == Decimal(profit)
    assert {m["name"] for m in table["measures"]} == {
        "Orders",
        "Sales",
        "Cost",
        "Gross profit",
        "Margin",
    }


@pytest.mark.parametrize(
    "key,value", [("G4", 0), ("A5", "SO-3100"), ("B4", "not a date"), ("E4", 0.002)]
)
def test_bad_workbook(tmp_path, key, value):
    wb = openpyxl.load_workbook(SAMPLE, data_only=True)
    wb["Sales"][key] = value
    path = tmp_path / "test.xlsx"
    wb.save(path)
    with pytest.raises(ValueError):
        model(path)


def test_report_bindings():
    base = MODEL.parents[1]
    report = base / "DataOps.Report"
    page = report / "definition/pages"
    active = json.loads((page / "pages.json").read_bytes())["activePageName"]
    visual_files = list((page / active / "visuals").glob("*/visual.json"))
    assert len(visual_files) == 7
    with ZipFile(base / "BLACKWALL-DataOps.pbix") as z:
        assert z.testzip() is None and z.getinfo("DataModel").file_size > 0
        assert not any("connections" in name.lower() for name in z.namelist())
        for path in visual_files:
            v = json.loads(path.read_bytes())
            other = json.loads(
                z.read("Report/" + path.relative_to(report).as_posix()).decode("utf-8-sig")
            )
            assert v["visual"]["visualType"] == other["visual"]["visualType"]

            def refs(item):
                q = item["visual"]["query"]["queryState"]
                return {p["queryRef"] for role in q.values() for p in role["projections"]}

            assert refs(v) == refs(other)
            assert refs(v) <= {
                "Ledger." + i
                for i in ["Region", "Channel", "Month", "Orders", "Margin", "Sales", "Gross profit"]
            }
