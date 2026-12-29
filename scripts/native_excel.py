"""Optional native Excel postprocessor for a trusted DataOps-generated workbook only."""

import argparse
from pathlib import Path

import win32com.client

QUERY = """let
    Source = Excel.CurrentWorkbook(){[Name="Ledger"]}[Content],
    Selected = Table.SelectColumns(Source,{"Region","Channel","SalesUSD","CostUSD"}),
    Typed = Table.TransformColumnTypes(Selected,{{"Region",type text},{"Channel",type text},{"SalesUSD",Currency.Type},{"CostUSD",Currency.Type}}),
    Totals = Table.Group(Typed,{"Channel"},{{"SalesUSD", each List.Sum([SalesUSD]),Currency.Type},{"Orders",each Table.RowCount(_),Int64.Type}})
in
    Totals"""


def build(source, destination):
    source = source.resolve(strict=True)
    destination = destination.resolve()
    if (
        destination.exists()
        or destination.suffix.lower() != ".xlsx"
        or source.suffix.lower() != ".xlsx"
    ):
        raise ValueError("Use an existing input and a new .xlsx output")
    xl = win32com.client.DispatchEx("Excel.Application")
    xl.Visible = False
    xl.DisplayAlerts = False
    xl.EnableEvents = False
    xl.AutomationSecurity = 3
    wb = None
    try:
        wb = xl.Workbooks.Open(str(source), UpdateLinks=0, ReadOnly=True)
        ledger = wb.Worksheets("Sales").ListObjects("Ledger")
        pivot = wb.Worksheets.Add(After=wb.Worksheets(wb.Worksheets.Count))
        pivot.Name = "Region pivot"
        pivot.Range("A1").Value = "BLACKWALL   /   Regional sales"
        cache = wb.PivotCaches().Create(1, "Ledger")
        pt = cache.CreatePivotTable(pivot.Range("A3"), "RegionalSales")
        pt.PivotFields("Region").Orientation = 1
        pt.PivotFields("Channel").Orientation = 3
        pt.AddDataField(pt.PivotFields("SalesUSD"), "Revenue USD", -4157).NumberFormat = "#,##0.00"
        pt.TableStyle2 = "PivotStyleMedium9"
        pivot.Columns("A:B").ColumnWidth = 24
        wb.Queries.Add("ByChannel", QUERY)
        query = wb.Worksheets.Add(After=wb.Worksheets(wb.Worksheets.Count))
        query.Name = "Channel query"
        query.Range("A1").Value = "BLACKWALL   /   Power Query"
        conn = 'OLEDB;Provider=Microsoft.Mashup.OleDb.1;Data Source=$Workbook$;Location=ByChannel;Extended Properties=""'
        qt = query.QueryTables.Add(conn, query.Range("A3"))

        qt.CommandType = 2
        qt.CommandText = "SELECT * FROM [ByChannel]"
        qt.BackgroundQuery = False

        def refresh():
            xl.CalculateFull()
            qt.Refresh(False)
            xl.CalculateUntilAsyncQueriesDone()
            pt.RefreshTable()
            target = round(
                xl.WorksheetFunction.Sum(ledger.ListColumns("SalesUSD").DataBodyRange), 2
            )
            a = round(pt.GetPivotData("Revenue USD").Value, 2)
            b = round(xl.WorksheetFunction.Sum(qt.ResultRange.Columns(2)), 2)
            print("Ledger, PivotTable, Power Query", target, a, b, flush=True)
            if target != a or a != b:
                raise ValueError("Native totals mismatch")
            return target

        initial = refresh()
        cell = ledger.DataBodyRange.Cells(1, 5)
        before = cell.Value
        cell.Value = before + 10
        if refresh() != round(initial + 10, 2):
            raise ValueError("Refresh failed")
        cell.Value = before
        if refresh() != initial:
            raise ValueError("Reset failed")
        query.Columns("A:C").ColumnWidth = 22
        for sheet in (query, pivot):
            sheet.Range("A1:C1").Interior.Color = 0x120E0D
            sheet.Range("A1:C1").Font.Color = 0xFFFFFF
            sheet.Range("A1:C1").Font.Bold = True
            sheet.Rows(1).RowHeight = 28
        wb.Worksheets("Overview").Activate()
        if any(wb.Worksheets("Checks").Cells(r, 5).Value != "PASS" for r in [4, 5, 6]):
            raise ValueError("Excel checks failed")
        wb.SaveAs(str(destination), FileFormat=51)
        wb.Close(False)
        wb = None
        wb = xl.Workbooks.Open(str(destination), UpdateLinks=0, ReadOnly=True)
        if wb.Queries.Count != 1 or wb.Worksheets("Region pivot").PivotTables().Count != 1:
            raise ValueError("Native objects unavailable")
        print("Verified Excel", xl.Version, "after reopening")
    finally:
        if wb is not None:
            wb.Close(False)
        xl.Quit()


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("source", type=Path)
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    build(args.source, args.output)
