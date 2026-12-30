"""A small atomic receipt next to the local store. No database credentials in the UI."""

import json
import os
import tempfile
import threading
import time
from datetime import UTC, datetime

import guard

_receipt_lock = threading.Lock()
HEALTHY = {"published", "unchanged"}
STATES = HEALTHY | {"empty", "unavailable", "error"}


def _read():
    try:
        path = guard.data_dir() / "relay-health.json"
        with path.open("rb") as f:
            raw = f.read(2049)
            if len(raw) > 2048:
                return {}
            item = json.loads(raw)
        if not isinstance(item, dict) or item["state"] not in STATES:
            return {}
        if type(item["run"]) is not int or item["run"] < 0:
            return {}
        for k in ("checked", "published", "success"):
            if k == "checked" or item[k] is not None:
                if datetime.fromisoformat(item[k]).tzinfo != UTC:
                    return {}
        if item["state"] in HEALTHY and (not item["success"] or item["run"] < 1):
            return {}
        return {k: item[k] for k in ("state", "checked", "published", "success", "run")}
    except (OSError, KeyError, ValueError, TypeError):
        return {}


def record(state, *, run=0, now=None):
    if state not in STATES:
        raise ValueError("Invalid status")
    # Keep the read / merge / replace together for concurrent publishers.
    with _receipt_lock:
        _write(state, run, now)


def _write(state, run, now):
    directory = guard.data_dir()
    old = _read()
    stamp = (now or datetime.now(UTC)).isoformat()
    result = dict(
        state=state,
        checked=stamp,
        run=run if state in HEALTHY else old.get("run", 0),
        success=stamp if state in HEALTHY else old.get("success"),
        published=stamp if state == "published" else old.get("published"),
    )
    with tempfile.NamedTemporaryFile(dir=directory, delete=False) as tmp:
        path = tmp.name
        try:
            tmp.write(json.dumps(result).encode())
            tmp.flush()
            os.fsync(tmp.fileno())
        except OSError:
            tmp.close()
            os.unlink(path)
            raise
    try:
        # A Windows reader in a separate process can briefly deny replacement.
        # Retry just the atomic rename, never the committed database operation.
        for delay in (0.01, 0.02, 0.04, 0.08, 0):
            try:
                os.replace(path, directory / "relay-health.json")
                break
            except PermissionError:
                if not delay:
                    raise
                time.sleep(delay)
    except OSError:
        os.unlink(path)
        raise


def status(latest=None, *, now=None):
    item = _read()
    if not item:
        return {"state": "unknown"}
    age = ((now or datetime.now(UTC)) - datetime.fromisoformat(item["checked"])).total_seconds()
    if age < 0 or age > 60:
        item["state"] = "stale"
    elif item["state"] in HEALTHY and latest is not None and latest != item["run"]:
        item["state"] = "pending"
    return item
