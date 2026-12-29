"""Synthetic order ledger, two regional feeds, a duplicate and two exception cases."""

import csv
from datetime import datetime
from pathlib import Path

import xlsxwriter


def create(folder):
    folder.mkdir(exist_ok=True)
    rows = []
    for i in range(72):
        value = 185 + ((i * 127) % 680) + 37 * (i // 12)
        rows.append(
            [
                f"SO-{3100 + i}",
                datetime(2026, 1 + i // 12, 1 + i % 12 * 2),
                ["North", "West", "South", "East"][i % 4],
                ["Direct", "Retail", "Web"][i % 3],
                value,
                round(value * (0.56 + (i % 4) * 0.045), 2),
            ]
        )
    rows[17][2] = ""
    with (folder / "online.csv").open("w", encoding="utf8", newline="") as out:
        writer = csv.writer(out, delimiter=";")
        writer.writerow(["Order ID", "Order date", "Area", "Channel", "Amount", "COGS"])
        for key, day, area, channel, sales, cost in rows[:36]:
            writer.writerow(
                [
                    key,
                    day.strftime("%d/%m/%Y"),
                    area.lower(),
                    channel,
                    f"{sales},00",
                    f"{cost:.2f}".replace(".", ","),
                ]
            )
        writer.writerow(["BAD1", "2026-02-31", "West", "Retail", "90", "50"])
        writer.writerow(["BAD2", "2026-02-02", "West", "Retail", "", "30"])
    with xlsxwriter.Workbook(folder / "stores.xlsx") as book:
        tab = book.add_worksheet("Orders")
        tab.set_column("A:F", 19)
        tab.write_row(
            0,
            0,
            ["Order", "Date", "Region", "Source", "Revenue", "Cost"],
            book.add_format({"bg_color": "#13151B", "font_color": "#FFFFFF", "bold": True}),
        )
        fmt = book.add_format({"num_format": "yyyy-mm-dd"})
        for i, row in enumerate([rows[0], *rows[36:]], 1):
            tab.write_row(i, 0, row)
            tab.write_datetime(i, 1, row[1], fmt)
        tab.freeze_panes(1, 0)


if __name__ == "__main__":
    create(Path("examples"))
