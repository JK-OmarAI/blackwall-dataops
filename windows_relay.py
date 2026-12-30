"""Per-user Windows session supervisor. Launch with pythonw -I -B, no shell."""

import json
import logging
import os
import subprocess
import sys
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from pathlib import Path


@contextmanager
def exclusive(folder):
    import msvcrt

    with (folder / "worker.lock").open("a+b") as lock:
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            yield False
            return
        yield True


def silent():
    if os.name != "nt":
        return {}
    info = subprocess.STARTUPINFO()
    info.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    info.wShowWindow = subprocess.SW_HIDE
    return dict(creationflags=subprocess.CREATE_NO_WINDOW, startupinfo=info)


def database(bin_dir, cluster, port, log):
    if (
        not (cluster / "PG_VERSION").is_file()
        or (cluster / "PG_VERSION").read_text().strip() != "17"
    ):
        raise ValueError
    env = {
        k: v
        for k, v in os.environ.items()
        if k.upper()
        in {
            "SYSTEMROOT",
            "WINDIR",
            "PATH",
            "COMSPEC",
            "PATHEXT",
            "SYSTEMDRIVE",
            "PROGRAMDATA",
            "USERNAME",
            "COMPUTERNAME",
            "NUMBER_OF_PROCESSORS",
            "PROCESSOR_ARCHITECTURE",
            "TEMP",
            "TMP",
            "USERPROFILE",
            "APPDATA",
            "LOCALAPPDATA",
        }
    }
    opts = dict(cwd=bin_dir, env=env, stdin=subprocess.DEVNULL, **silent())
    result = subprocess.run(
        [str(bin_dir / "pg_ctl.exe"), "status", "-D", str(cluster)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        timeout=10,
        **opts,
    )
    if result.returncode == 0:
        return
    if result.returncode != 3:
        raise RuntimeError
    # pg_ctl provides PostgreSQL's Windows startup and waits for readiness.
    subprocess.run(
        [
            str(bin_dir / "pg_ctl.exe"),
            "-D",
            str(cluster),
            "-l",
            str(log),
            "-o",
            f"-p {int(port)} -h 127.0.0.1",
            "-t",
            "25",
            "-w",
            "start",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        timeout=35,
        check=True,
        **opts,
    )


def configure(profile):
    config = json.loads((profile / "settings.json").read_bytes())
    paths = [Path(config[key]) for key in ("bin", "cluster", "source", "writer_file")]
    if not all(p.is_absolute() and p.exists() for p in paths):
        raise ValueError
    binaries, cluster, source, writer = paths
    if not (source / "reports.sqlite").is_file():
        raise ValueError
    for key in list(os.environ):
        if key.upper().startswith("PG"):
            del os.environ[key]
    os.environ.update(
        DATA_DIR=str(source),
        PGHOST="127.0.0.1",
        PGPORT="58216",
        PGDATABASE="dataops",
        PGUSER="ops_writer",
        PGPASSWORD=writer.read_text().strip(),
        PGREQUIREAUTH="scram-sha-256",
    )
    return binaries, cluster


def run(profile, cycles=None):
    import monitor
    from live import publish

    stop = profile / "stop.requested"
    with exclusive(profile) as owner:
        if not owner or stop.exists():
            return
        previous = None
        while not stop.exists():
            configured = False
            ready = False
            try:
                binaries, cluster = configure(profile)
                configured = True
                database(binaries, cluster, 58216, profile / "postgres.log")
                if stop.exists():
                    break
                ready = True
                state = publish()
            except Exception as e:
                if configured and not ready and os.getenv("DATA_DIR"):
                    try:
                        monitor.record("unavailable")
                    except OSError:
                        pass
                state = "retry-" + type(e).__name__
            if state != previous:
                logging.info("%s", state)
                previous = state
            record = dict(state=state, utc=datetime.now(timezone.utc).isoformat(), pid=os.getpid())
            tmp = profile / "status.tmp"
            tmp.write_text(json.dumps(record), encoding="utf8")
            tmp.replace(profile / "status.json")
            if cycles is not None:
                cycles -= 1
                if cycles <= 0:
                    break
            for _ in range(15):
                if stop.exists():
                    break
                time.sleep(1)


if __name__ == "__main__":
    if os.name != "nt" or len(sys.argv) != 2:
        raise SystemExit(2)
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    home = Path(sys.argv[1]).resolve(strict=True)
    logging.basicConfig(
        handlers=[RotatingFileHandler(home / "relay.log", maxBytes=262144, backupCount=2)],
        level=logging.INFO,
        format="%(asctime)s %(message)s",
    )
    try:
        run(home)
    except Exception as e:
        logging.error("Stopped: %s", type(e).__name__)
        raise SystemExit(1) from None
