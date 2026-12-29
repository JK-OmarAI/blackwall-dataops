"""One atomic batch owns its ledger, checks, rejects and workbook."""

import sqlite3
from contextlib import contextmanager
from decimal import Decimal

from fastapi import HTTPException

import guard
from pipeline import clean
from workbook import build


@contextmanager
def db(write=False):
    base = guard.data_dir()
    base.mkdir(mode=0o700, parents=True, exist_ok=True)
    c = sqlite3.connect(base / "reports.sqlite", timeout=12)
    try:
        with c:
            c.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield c
    finally:
        c.close()


def init():
    with db(True) as c:
        c.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS runs(
          id INTEGER PRIMARY KEY, digest TEXT, origin TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP,
          duplicates INTEGER, workbook BLOB NOT NULL);
        CREATE TABLE IF NOT EXISTS sales(
          run INTEGER, order_id TEXT, day TEXT, region TEXT, channel TEXT, gross INTEGER, cost INTEGER,
          source TEXT, line INTEGER, PRIMARY KEY(run,order_id));
        CREATE TABLE IF NOT EXISTS exclusions(run INTEGER,file TEXT,line INTEGER,reason TEXT);
        CREATE INDEX IF NOT EXISTS by_run ON exclusions(run);
        """)


def reconcile(rows, totals):
    expected = (len(rows), sum(Decimal(r[4]) for r in rows), sum(Decimal(r[5]) for r in rows))
    if expected != totals or len({r[0] for r in rows}) != expected[0]:
        raise ArithmeticError("Independent totals disagree")


def latest(c):
    return c.execute("SELECT COALESCE(MAX(id),0) FROM runs").fetchone()[0]


def refresh(sources, expected, origin="Manual"):
    if not 1 <= len(sources) <= 8 or sum(len(b) for _, b in sources) > 8 * 1024**2:
        raise HTTPException(413, "Choose up to eight files within 8 MiB")
    try:
        digest, rows, issues, duplicates = clean(sources)
    except Exception:
        raise HTTPException(422, "Invalid layout, formula, file limit or no valid orders") from None
    with db(True) as c:
        last = latest(c)
        if (
            last
            and c.execute("SELECT digest FROM runs WHERE id=?", (last,)).fetchone()[0] == digest
        ):
            return dict(id=last, replayed=True)
        if expected != last:
            raise HTTPException(409, "Snapshot changed. Refresh before submitting.")
        run = c.execute(
            "INSERT INTO runs(digest,origin,duplicates,workbook) VALUES(?,?,?,X'')",
            (digest, origin, duplicates),
        ).lastrowid
        c.executemany("INSERT INTO sales VALUES(?,?,?,?,?,?,?,?,?)", [(run, *r) for r in rows])
        c.executemany("INSERT INTO exclusions VALUES(?,?,?,?)", [(run, *r) for r in issues])
        totals = c.execute(
            "SELECT COUNT(*),SUM(gross),SUM(cost) FROM sales WHERE run=?", (run,)
        ).fetchone()
        groups = c.execute(
            "SELECT region,count(*),sum(gross),sum(cost) FROM sales WHERE run=? GROUP BY region ORDER BY sum(gross) DESC,region",
            (run,),
        ).fetchall()
        reconcile(rows, totals)
        if len(groups) > 100 or len({r[3] for r in rows}) > 100:
            raise HTTPException(422, "Too many categories")
        content = build(rows, issues, totals, groups)
        c.execute("UPDATE runs SET workbook=? WHERE id=?", (content, run))
        return dict(id=run, replayed=False)


def dashboard(run=0, region="", channel="", month=""):
    with db() as c:
        current = latest(c)
        run = run or current
        history = [
            dict(id=i, origin=o, created=t)
            for i, o, t in c.execute("SELECT id,origin,created FROM runs ORDER BY id DESC LIMIT 30")
        ]
        if not run:
            return dict(id=0, history=[])
        info = c.execute(
            "SELECT origin,created,duplicates,digest FROM runs WHERE id=?", (run,)
        ).fetchone()
        if not info:
            raise HTTPException(404, "Unknown run")
        choices = {}
        clauses = ["run=?"]
        params = [run]
        for key, col, value in [
            ("region", "region", region),
            ("channel", "channel", channel),
            ("month", "substr(day,1,7)", month),
        ]:
            choices[key] = [
                r[0]
                for r in c.execute(
                    f"SELECT DISTINCT {col} FROM sales WHERE run=? ORDER BY 1", (run,)
                )
            ]
            if value:
                clauses.append(col + "=?")
                params.append(value)
        where = " AND ".join(clauses)
        n, sales, cost = c.execute(
            "SELECT COUNT(*),COALESCE(SUM(gross),0),COALESCE(SUM(cost),0) FROM sales WHERE "
            + where,
            params,
        ).fetchone()

        def group(col):
            return [
                dict(label=label, orders=count, sales=gross, profit=gross - expense)
                for label, count, gross, expense in c.execute(
                    f"SELECT {col},COUNT(*),SUM(gross),SUM(cost) FROM sales WHERE "
                    + where
                    + " GROUP BY 1 ORDER BY 1",
                    params,
                )
            ]

        errors = c.execute(
            "SELECT file,line,reason FROM exclusions WHERE run=? ORDER BY file,line LIMIT 100",
            (run,),
        ).fetchall()
        excluded = c.execute("SELECT count(*) FROM exclusions WHERE run=?", (run,)).fetchone()[0]
        accepted, unknown = c.execute(
            "SELECT count(*),sum(region='Unknown' OR channel='Unknown') FROM sales WHERE run=?",
            (run,),
        ).fetchone()
        return dict(
            id=run,
            current=current,
            history=history,
            origin=info[0],
            created=info[1],
            duplicates=info[2],
            digest=info[3],
            choices=choices,
            orders=n,
            sales=sales,
            cost=cost,
            profit=sales - cost,
            accepted=accepted,
            unknown=unknown,
            months=group("substr(day,1,7)"),
            regions=group("region"),
            excluded=excluded,
            errors=errors,
        )
