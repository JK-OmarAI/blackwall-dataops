"""Strict bounded ETL for a single USD sales ledger."""

import csv
import hashlib
import io
import math
import re
from collections import defaultdict
from datetime import date, datetime
from decimal import Decimal

from openpyxl import load_workbook

from guard import validate_zip

COLUMNS = ("order", "date", "region", "channel", "sales", "cost")
ALIASES = {
    "orderid": "order",
    "id": "order",
    "orderdate": "date",
    "area": "region",
    "source": "channel",
    "revenue": "sales",
    "amount": "sales",
    "cogs": "cost",
}


def money(value):
    if isinstance(value, bool) or value is None:
        raise ValueError("Missing amount")
    if isinstance(value, (float, int)):
        if not math.isfinite(value):
            raise ValueError("Nonfinite amount")
        num = Decimal(str(value))
    else:
        s = str(value).strip().removeprefix("$").strip()
        if re.fullmatch(r"\d{1,3}(,\d{3})+\.\d{2}", s):
            s = s.replace(",", "")
        elif re.fullmatch(r"\d{1,3}(\.\d{3})+,\d{2}", s):
            s = s.replace(".", "").replace(",", ".")
        elif re.fullmatch(r"\d+(?:[.,]\d{1,2})?", s):
            s = s.replace(",", ".")
        else:
            raise ValueError("Ambiguous or invalid amount")
        num = Decimal(s)
    if not 0 <= num <= 9999999 or num.as_tuple().exponent < -2:
        raise ValueError("Amount outside precision or range")
    return int(num * 100)


def calendar(v):
    if isinstance(v, datetime):
        return v.date().isoformat()
    if isinstance(v, date):
        return v.isoformat()
    for pattern in ("%Y-%m-%d", "%d/%m/%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(str(v).strip(), pattern).date().isoformat()
        except ValueError:
            continue
    raise ValueError("Invalid date")


def rows(name, raw):
    ext = name.rsplit(".", 1)[-1].lower()
    if ext == "csv":
        text = raw.decode("utf-8-sig")
        if "\0" in text:
            raise ValueError
        header = text.splitlines()[0]
        delimiter = max([",", ";", "\t"], key=header.count)
        yield from csv.reader(io.StringIO(text, newline=""), delimiter=delimiter, strict=True)
    elif ext == "xlsx":
        stream = io.BytesIO(raw)
        validate_zip(stream)
        book = load_workbook(stream, read_only=True, data_only=False, keep_links=False)
        try:
            if len(book.worksheets) != 1:
                raise ValueError
            sheet = book.worksheets[0]
            sheet.reset_dimensions()
            for row in sheet.iter_rows():
                if any(c.data_type in ("f", "e") for c in row):
                    raise ValueError
                yield [cell.value for cell in row]
        finally:
            book.close()
    else:
        raise ValueError


def normalize(record):
    key = str(record["order"] or "").strip().upper()
    if not re.fullmatch("[A-Z0-9][A-Z0-9_-]{0,39}", key):
        raise ValueError("Invalid order ID")
    dims = []
    for col in ("region", "channel"):
        val = " ".join(str(record[col] or "").split()).title() or "Unknown"
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9 &.-]{0,39}", val):
            raise ValueError("Invalid dimension")
        dims.append(val)
    return (key, calendar(record["date"]), *dims, money(record["sales"]), money(record["cost"]))


def clean(sources):
    groups = defaultdict(list)
    rejected = []
    seen = set()
    total = 0
    manifest = hashlib.sha256()
    for name, raw in sorted(sources):
        if name.lower() in seen:
            raise ValueError("Duplicate source name")
        seen.add(name.lower())
        manifest.update(name.encode() + b"\0" + hashlib.sha256(raw).digest())
        stream = rows(name, raw)
        try:
            header = [re.sub("[ _-]", "", str(x).strip().lower()) for x in next(stream)]
            header = [ALIASES.get(k, k) for k in header]
            if sorted(header) != sorted(COLUMNS):
                raise ValueError
            for i, row in enumerate(stream, 2):
                if total >= 10000 or i > 12000 or len(row) > 20:
                    raise ValueError
                if all(v is None or str(v).strip() == "" for v in row):
                    continue
                total += 1
                if len(row) != len(header):
                    rejected.append((name, i, "Column count"))
                    continue
                try:
                    item = normalize(dict(zip(header, row)))
                except ValueError as e:
                    rejected.append((name, i, str(e)))
                else:
                    groups[item[0]].append((item, name, i))
        except (ValueError, UnicodeError, StopIteration, IndexError, csv.Error):
            raise ValueError("Invalid schema, formula, encoding or size") from None
        finally:
            stream.close()
    kept = []
    duplicates = 0
    for group in groups.values():
        if len({x[0] for x in group}) > 1:
            rejected.extend((name, i, "Conflicting order") for _, name, i in group)
        else:
            item, name, i = group[0]
            kept.append((*item, name, i))
            duplicates += len(group) - 1
            rejected.extend((n, k, "Exact duplicate") for _, n, k in group[1:])
    if not kept or total != len(kept) + len(rejected):
        raise ValueError("No valid rows or unbalanced counts")
    return manifest.hexdigest(), kept, sorted(rejected), duplicates
