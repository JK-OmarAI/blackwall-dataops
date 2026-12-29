"""Portable, cached Excel calculations with an auditable ledger and exception trail."""

from datetime import date
from io import BytesIO

import xlsxwriter


def build(rows, issues, totals, groups):
    buf = BytesIO()
    book = xlsxwriter.Workbook(buf, {"strings_to_formulas": False, "strings_to_urls": False})
    money = '$#,##0.00;[Red]($#,##0.00);"-"'

    def fmt(**options):
        return book.add_format(
            {"font_name": "Calibri", "font_size": 12, "valign": "vcenter", **options}
        )

    title = fmt(font_size=20, bold=True, bg_color="#0D0E12", font_color="#FFFFFF")
    hdr = fmt(bold=True, bg_color="#A01724", font_color="#FFFFFF")
    amount = fmt(num_format=money)
    percent = fmt(num_format='0.0%;[Red](0.0%);"-"')
    dt = fmt(num_format="yyyy-mm-dd")
    text = fmt(font_color="#263043")
    summary = book.add_worksheet("Overview")
    tab = book.add_worksheet("Sales")
    errors = book.add_worksheet("Exceptions")
    checks = book.add_worksheet("Checks")
    for ws, name, widths in [
        (summary, "Sales performance   /   USD", [26, 16, 19, 19, 19, 17]),
        (tab, "Accepted orders   /   USD", [22, 17, 24, 24, 18, 18, 18, 28, 15]),
        (errors, "Excluded rows   /   resolve at source", [30, 16, 48, 22]),
        (checks, "Reconciliation   /   full batch", [27, 22, 22, 22, 19]),
    ]:
        ws.hide_gridlines(2)
        ws.set_tab_color("#C81E2B")
        ws.set_default_row(23)
        ws.set_row(0, 42)
        ws.merge_range(0, 0, 0, len(widths) - 1, "  BLACKWALL    /    " + name, title)
        for j, w in enumerate(widths):
            ws.set_column(j, j, w)
        ws.freeze_panes(3, 1)
        ws.set_landscape()
        ws.fit_to_pages(1, 0)
    tab.merge_range(
        "A2:I2",
        "Filter this table to update the visible totals on Overview. Regenerate from source files for new orders.",
        text,
    )
    fields = [
        "OrderID",
        "Date",
        "Region",
        "Channel",
        "SalesUSD",
        "CostUSD",
        "ProfitUSD",
        "File",
        "Row",
    ]
    tab.add_table(
        2,
        0,
        len(rows) + 2,
        8,
        {
            "name": "Ledger",
            "style": "Table Style Medium 2",
            "columns": [{"header": v} for v in fields],
        },
    )
    for i, (key, day, region, channel, sales, cost, source, num) in enumerate(rows, 3):
        tab.write_string(i, 0, key, text)
        tab.write_datetime(i, 1, date.fromisoformat(day), dt)
        tab.write_row(i, 2, [region, channel], text)
        tab.write_number(i, 4, sales / 100, amount)
        tab.write_number(i, 5, cost / 100, amount)
        tab.write_formula(i, 6, f"=E{i + 1}-F{i + 1}", amount, (sales - cost) / 100)
        tab.write_string(i, 7, source, text)
        tab.write_number(i, 8, num)
    errors.merge_range(
        "A2:D2", "Excluded from all KPIs. Row numbers count the header as row 1.", text
    )
    errors.write_row(2, 0, ["File", "Row", "Reason"], hdr)
    for i, row in enumerate(issues, 3):
        errors.write_row(i, 0, row, text)
    if issues:
        errors.autofilter(2, 0, len(issues) + 2, 2)
    summary.merge_range(
        "A2:F2",
        "Visible orders follow the Sales filters. The regions and chart always cover the full batch.",
        text,
    )
    summary.write_row(2, 0, ["Scope", "Orders", "Sales", "Cost", "Gross profit", "Margin"], hdr)
    end = len(rows) + 3
    for i, (region, count, sales, cost) in enumerate([("Visible orders", *totals), *groups], 3):
        summary.write_string(i, 0, region, text)
        for j, (col, val) in enumerate(zip("AEF", [count, sales / 100, cost / 100]), 1):
            cellrange = f"Sales!{col}$4:{col}${end}"
            regionrange = f"Sales!C$4:C${end}"
            if i == 3:
                formula = f"=SUBTOTAL({103 if j == 1 else 109},{cellrange})"
            elif j == 1:
                formula = f"=COUNTIF({regionrange},$A{i + 1})"
            else:
                formula = f"=SUMIF({regionrange},$A{i + 1},{cellrange})"
            summary.write_formula(i, j, formula, amount if j > 1 else text, val)
        n = i + 1
        summary.write_formula(i, 4, f"=C{n}-D{n}", amount, (sales - cost) / 100)
        summary.write_formula(
            i, 5, f'=IF(C{n}=0,"",E{n}/C{n})', percent, (sales - cost) / sales if sales else ""
        )
    chart = book.add_chart({"type": "column"})
    chart.add_series(
        {
            "categories": ["Overview", 4, 0, len(groups) + 3, 0],
            "values": ["Overview", 4, 2, len(groups) + 3, 2],
            "fill": {"color": "#C81E2B"},
            "border": {"none": True},
        }
    )
    chart.set_title({"name": "Sales by region   /   USD"})
    chart.set_legend({"none": True})
    chart.set_y_axis({"num_format": "$#,##0"})
    chart.set_size({"width": 680, "height": 310})
    summary.insert_chart(len(groups) + 6, 0, chart)
    checks.merge_range(
        "A2:E2", "SQL snapshot compared with Excel formulas across all accepted rows.", text
    )
    checks.write_row(2, 0, ["Measure", "SQL", "Workbook", "Difference", "Status"], hdr)
    for i, (label, val, col) in enumerate(
        zip(["Orders", "Sales", "Cost"], [totals[0], totals[1] / 100, totals[2] / 100], "AEF"), 3
    ):
        n = i + 1
        style = text if i == 3 else amount
        checks.write_string(i, 0, label, text)
        checks.write_number(i, 1, val, style)
        checks.write_formula(
            i, 2, f"={'COUNTA' if i == 3 else 'SUM'}(Sales!{col}4:{col}{end})", style, val
        )
        checks.write_formula(i, 3, f"=ROUND(C{n}-B{n},2)", style, 0)
        checks.write_formula(i, 4, f'=IF(D{n}=0,"PASS","CHECK")', text, "PASS")
    book.close()
    return buf.getvalue()
