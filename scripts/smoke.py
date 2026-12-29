"""CI only. Run against a fresh disposable instance."""

import base64
import json
from pathlib import Path
from urllib.request import Request, urlopen

keys = dict(line.split("=", 1) for line in Path(".env").read_text().splitlines())


def request(path, data=None, key="OPS_KEY"):
    r = Request(
        "http://127.0.0.1:8200/api/" + path,
        json.dumps(data).encode() if data else None,
        headers={"Content-Type": "application/json", "Authorization": "Bearer " + keys[key]},
    )
    with urlopen(r, timeout=45) as response:
        return json.load(response)


def upload(file):
    return dict(name=file.name, content=base64.b64encode(file.read_bytes()).decode())


body = dict(expected=0, files=[upload(p) for p in Path("examples").iterdir()])
assert not request("import", body)["replayed"]
assert request("import", body)["replayed"]
assert request("dashboard")["profit"] == 1656068
print("Container ETL, replay and profit passed")
