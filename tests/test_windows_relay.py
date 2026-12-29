import json
import os
from contextlib import nullcontext
from unittest.mock import patch

import pytest

import windows_relay as relay


def test_stop_and_duplicate(tmp_path):
    for owner in (True, False):
        with (
            patch.object(relay, "exclusive", return_value=nullcontext(owner)),
            patch.object(relay, "database") as db,
        ):
            if owner:
                (tmp_path / "stop.requested").touch()
            relay.run(tmp_path, 1)
            db.assert_not_called()
            assert not (tmp_path / "status.json").exists()


def test_retry_recovery(tmp_path, caplog):
    with (
        patch.object(relay, "exclusive", return_value=nullcontext(True)),
        patch.object(relay, "configure", return_value=(tmp_path, tmp_path)),
        patch.object(relay, "database", side_effect=[OSError("private"), None]),
        patch.object(relay.time, "sleep"),
        patch("live.publish", return_value="published") as send,
    ):
        relay.run(tmp_path, 2)
        send.assert_called_once()
        assert json.loads((tmp_path / "status.json").read_text())["state"] == "published"
        assert "private" not in caplog.text


def test_cold_start(tmp_path):
    (tmp_path / "PG_VERSION").write_text("17")
    with (
        patch.dict(os.environ, PGPASSWORD="test", OPS_KEY="private"),
        patch.object(relay.subprocess, "run") as invoke,
    ):
        invoke.return_value.returncode = 3
        relay.database(tmp_path, tmp_path, 58216, tmp_path / "server.log")
        assert invoke.call_count == 2
        args, opts = invoke.call_args
        assert args[0][-1] == "start" and "127.0.0.1" in args[0][6]
        assert "PGPASSWORD" not in opts["env"] and "OPS_KEY" not in opts["env"]
        assert opts["check"] and not opts.get("shell")
        if os.name == "nt":
            assert opts["creationflags"] & relay.subprocess.CREATE_NO_WINDOW
        invoke.reset_mock()
        invoke.return_value.returncode = 0
        relay.database(tmp_path, tmp_path, 58216, tmp_path / "server.log")
        assert invoke.call_count == 1
        invoke.return_value.returncode = 4
        with pytest.raises(RuntimeError):
            relay.database(tmp_path, tmp_path, 58216, tmp_path / "server.log")


def test_reject_config(tmp_path):
    (tmp_path / "settings.json").write_text(
        json.dumps(dict.fromkeys(["bin", "cluster", "source", "writer_file"], "."))
    )
    with pytest.raises(ValueError):
        relay.configure(tmp_path)
