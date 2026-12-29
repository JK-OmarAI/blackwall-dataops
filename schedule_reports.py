"""Opt-in polling loop. Only consume a complete manifest whose SHA-256 entries verify."""

import argparse
import hashlib
import json
import os
import re
import time
from pathlib import Path
from tempfile import NamedTemporaryFile

import store


def publish(folder: Path, content: bytes, name: str):
    folder.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=folder, delete=False) as tmp:
        tmp.write(content)
    os.replace(tmp.name, folder / name)


def members(folder, expected=None):
    paths = sorted(p for p in folder.iterdir() if p.suffix.lower() in (".xlsx", ".csv"))
    if not 1 <= len(paths) <= 8:
        raise ValueError
    data = []
    for p in paths:
        if (
            p.resolve().parent != folder.resolve()
            or p.is_symlink()
            or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 _.-]{0,75}\.[A-Za-z0-9]{3,4}", p.name)
        ):
            raise ValueError
        with p.open("rb") as f:
            raw = f.read(3 * 1024**2 + 1)
        if len(raw) > 3 * 1024**2:
            raise ValueError
        data.append((p.name, raw))
    manifest = {name: hashlib.sha256(raw).hexdigest() for name, raw in data}
    if expected is not None and manifest != expected:
        raise ValueError
    return data, manifest


def seal(folder):
    _, manifest = members(folder)
    publish(folder, json.dumps(manifest, sort_keys=True).encode(), "ready.json")


def tick(folder, out):
    with store.db() as c:
        expected = store.latest(c)
    raw = (folder / "ready.json").read_bytes()
    if len(raw) > 4096:
        raise ValueError
    manifest = json.loads(raw)
    if not isinstance(manifest, dict) or not manifest:
        raise ValueError
    data, _ = members(folder, manifest)
    result = store.refresh(data, expected, "Scheduled")
    with store.db(True) as c:
        if store.latest(c) != result["id"]:
            raise ValueError
        content = c.execute("SELECT workbook FROM runs WHERE id=?", (result["id"],)).fetchone()[0]
        publish(out, content, "latest.xlsx")
    return result


def loop(folder, out, interval, cycles=None):
    while True:
        try:
            print(tick(folder, out), flush=True)
        except Exception:
            if cycles == 1:
                raise
            print("Batch not published. Check manifest, sources and storage.", flush=True)
        if cycles is not None:
            cycles -= 1
            if cycles == 0:
                return
        time.sleep(interval)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["seal", "once", "watch"])
    parser.add_argument("--folder", type=Path, default=Path("inbox"))
    parser.add_argument("--out", type=Path, default=Path("exports"))
    parser.add_argument("--seconds", type=int, default=86400)
    args = parser.parse_args()
    if args.mode == "seal":
        seal(args.folder)
    else:
        if args.seconds < 1 or args.folder.resolve() == args.out.resolve():
            parser.error("Use distinct folders and a positive interval")
        store.init()
        loop(args.folder, args.out, args.seconds, 1 if args.mode == "once" else None)
