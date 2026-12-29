"""Build an offline Power BI import partition from the synthetic Excel ledger."""

import datetime
import json
from decimal import Decimal
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parents[1]
MODEL = ROOT / "powerbi/DataOps.SemanticModel/model.bim"
SAMPLE = ROOT / "docs/native-demo.xlsx"
FIELDS = ["OrderID", "Month", "Region", "Channel", "SalesUSD", "CostUSD"]
FORMATS = ["string"] * 4 + ["decimal"] * 2


def ledger(path):
    ws = openpyxl.load_workbook(path, data_only=True)["Sales"]
    if ws.tables["Ledger"].ref != f"A3:I{ws.max_row}" or [cell.value for cell in ws[3]][:7] != [
        "OrderID",
        "Date",
        "Region",
        "Channel",
        "SalesUSD",
        "CostUSD",
        "ProfitUSD",
    ]:
        raise ValueError("Unexpected Ledger layout")
    seen = set()
    data = []
    for order, date, region, channel, sales, cost, profit, *_ in ws.iter_rows(
        min_row=4, values_only=True
    ):
        if not isinstance(date, datetime.datetime) or order in seen:
            raise ValueError("Invalid date or duplicate")
        seen.add(order)
        if any(not isinstance(v, str) or not v.strip() for v in (order, region, channel)):
            raise ValueError("Invalid dimension")
        amounts = [Decimal(str(v)) for v in (sales, cost, profit)]
        if abs(amounts[0] - amounts[1] - amounts[2]) > Decimal("0.0000001") or any(
            not x.is_finite() or x != x.quantize(Decimal(".01")) for x in amounts[:2]
        ):
            raise ValueError("Reconciliation failed")
        data.append([order, date.strftime("%Y-%m"), region, channel, sales, cost])
    if not data:
        raise ValueError("Empty ledger")
    return data


def model(path):
    import base64

    # Only data is interpolated. Base64 keeps even adversarial labels out of M syntax.
    payload = base64.b64encode(json.dumps(ledger(path), ensure_ascii=False).encode()).decode()
    expression = [
        "let",
        f'    Rows = Json.Document(Binary.FromText("{payload}", BinaryEncoding.Base64)),',
        "    Sales = Table.FromRows(Rows, type table [OrderID=text, Month=text, Region=text, Channel=text, SalesUSD=Currency.Type, CostUSD=Currency.Type])",
        "in Sales",
    ]
    money = '"$"#,0.00;("$"#,0.00);"$"0.00'
    measures = [
        ("Sales", "SUM(Ledger[SalesUSD])", money),
        ("Cost", "SUM(Ledger[CostUSD])", money),
        ("Gross profit", "[Sales] - [Cost]", money),
        ("Margin", "DIVIDE([Gross profit], [Sales])", "0.00%"),
        ("Orders", "DISTINCTCOUNT(Ledger[OrderID])", "#,0"),
    ]
    table = dict(
        name="Ledger",
        columns=[
            dict(name=f, dataType=t, sourceColumn=f, summarizeBy="none")
            for f, t in zip(FIELDS, FORMATS, strict=True)
        ],
        measures=[dict(name=n, expression=e, formatString=fmt) for n, e, fmt in measures],
        partitions=[
            dict(name="Ledger", mode="import", source=dict(type="m", expression=expression))
        ],
    )
    return dict(
        compatibilityLevel=1601,
        model=dict(
            culture="en-US",
            defaultPowerBIDataSourceVersion="powerBI_V3",
            sourceQueryCulture="en-US",
            tables=[table],
        ),
    )


if __name__ == "__main__":
    MODEL.parent.mkdir(parents=True, exist_ok=True)
    MODEL.write_bytes((json.dumps(model(SAMPLE), indent=2) + "\n").encode())
