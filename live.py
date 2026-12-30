"""Project the latest committed SQLite snapshot to an isolated PostgreSQL database."""

import argparse
import time
from decimal import Decimal

import psycopg

import monitor
import store


def publish():
    try:
        outcome, run = _publish()
    except Exception as exc:
        try:
            monitor.record("unavailable" if isinstance(exc, psycopg.OperationalError) else "error")
        except OSError:
            pass
        raise
    # Write only after the reporting transaction has committed.
    monitor.record(outcome, run=run)
    return outcome


def verify_ledger(db, rows):
    actual = db.execute(
        'SELECT "OrderID","Month","Region","Channel","SalesUSD"*100,"CostUSD"*100 FROM reporting.ledger LIMIT 10001'
    ).fetchall()
    if sorted(actual) != sorted(rows):
        raise ArithmeticError("Reporting rows differ")


def _publish():
    # Lock before reading the latest run. Competing workers cannot publish stale batches.
    with psycopg.connect(connect_timeout=5, application_name="DataOps relay") as db:
        db.execute("SET LOCAL statement_timeout = '20s'")
        db.execute("SET LOCAL lock_timeout = '5s'")
        db.execute("SELECT pg_advisory_xact_lock(20261229, 20)")
        prior = db.execute(
            "SELECT run_id,digest FROM reporting.publication WHERE slot=1"
        ).fetchone()
        with store.db() as src:
            latest = src.execute("SELECT id,digest FROM runs ORDER BY id DESC LIMIT 1").fetchone()
            if not latest:
                return "empty", 0
            if prior and prior != latest and prior[0] >= latest[0]:
                raise ValueError("Inconsistent history. Check the source and reporting database.")
            rows = src.execute(
                """SELECT order_id,substr(day,1,7),region,channel,gross,cost
                                 FROM sales WHERE run=? ORDER BY order_id""",
                (latest[0],),
            ).fetchall()
        if not rows or len(rows) > 10000:
            raise ValueError("Invalid snapshot")
        if prior == latest:
            verify_ledger(db, rows)
            return "unchanged", latest[0]
        db.execute("DELETE FROM reporting.ledger")
        with db.cursor().copy(
            'COPY reporting.ledger ("OrderID","Month","Region","Channel","SalesUSD","CostUSD") FROM STDIN'
        ) as batch:
            for order, month, region, channel, gross, cost in rows:
                batch.write_row(
                    (order, month, region, channel, Decimal(gross) / 100, Decimal(cost) / 100)
                )
        actual = db.execute(
            'SELECT count(*),sum("SalesUSD")*100,sum("CostUSD")*100 FROM reporting.ledger'
        ).fetchone()
        store.reconcile(rows, actual)
        verify_ledger(db, rows)
        db.execute(
            """INSERT INTO reporting.publication(slot,run_id,digest) VALUES(1,%s,%s)
                      ON CONFLICT(slot) DO UPDATE SET run_id=excluded.run_id,
                      digest=excluded.digest,published_at=now()""",
            latest,
        )
    return "published", latest[0]


def watch(seconds, cycles=None):
    while cycles is None or cycles > 0:
        try:
            status = publish()
            if status != "unchanged":
                print(status, flush=True)
        except Exception as exc:
            print(
                "Sync failed. Check source, permissions and connection.",
                type(exc).__name__,
                flush=True,
            )
        if cycles is not None:
            cycles -= 1
            if not cycles:
                break
        time.sleep(seconds)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["once", "watch"])
    parser.add_argument("--seconds", type=int, default=15)
    args = parser.parse_args()
    if args.seconds < 2:
        parser.error("Choose at least two seconds")
    if not (store.guard.data_dir() / "reports.sqlite").is_file():
        parser.error("Select an initialized DATA_DIR")
    if args.mode == "watch":
        watch(args.seconds)
    else:
        print(publish())
