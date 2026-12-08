"""Exercise a running planner and verify a saved result after service recreation."""

import argparse
import json
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen


def exchange(base: str, path: str, method: str = "GET", payload: dict | None = None):
    body = None if payload is None else json.dumps(payload).encode()
    request = Request(base + path, data=body, method=method, headers={"Content-Type": "application/json"})
    with urlopen(request, timeout=20) as response:
        return json.load(response)


def check(base: str, receipt: Path, after_restart: bool) -> None:
    deadline = time.monotonic() + 60
    while True:
        try:
            if exchange(base, "/api/health")["status"] == "ok":
                break
        except (URLError, TimeoutError):
            pass
        if time.monotonic() >= deadline:
            raise RuntimeError("Planner did not become healthy within 60 seconds")
        time.sleep(1)
    with urlopen(base + "/", timeout=20) as portal:
        assert portal.headers.get_content_type() == "text/html"
        assert b'id="root"' in portal.read()

    if after_restart:
        expected = json.loads(receipt.read_text())
        assert exchange(base, "/api/runs/" + expected["id"]) == expected
        print("The recreated service returned the full original run.")
        return

    branch = exchange(base, "/api/scenarios", "POST", {"name": "Release verification"})
    case = "trans-pacific-single"
    saved = exchange(
        base,
        f"/api/scenarios/{branch['id']}/runs",
        "POST",
        {"horizon_months": 1, "failure_sets": [case]},
    )
    snapshot = exchange(base, f"/api/runs/{saved['id']}/failures/{case}?month_offset=0")
    links = snapshot["links"]
    assert links["PAC-SEA-NRT-F"]["active"] is False
    assert links["PAC-SEA-NRT-R"]["active"] is False
    assert abs(links["PAC-SJC-ICN-F"]["load_gbps"] - 324.0) < 1e-6
    receipt.write_text(json.dumps(saved))
    print("The portal served its frontend and the surviving circuit carried 324 Gbps.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt", type=Path)
    parser.add_argument("--base", default="http://127.0.0.1:8000")
    parser.add_argument("--after-restart", action="store_true")
    args = parser.parse_args()
    check(args.base.rstrip("/"), args.receipt, args.after_restart)
