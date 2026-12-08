"""Start isolated native planner processes and verify queue persistence across restarts."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from verification_api import Planner, verify_durability, verify_planning

ROOT = Path(__file__).resolve().parents[1]


@contextmanager
def process(args: list[str], env: dict[str, str], log_path: Path):
    with log_path.open("a", encoding="utf-8") as log:
        running = subprocess.Popen([sys.executable, "-m", *args], cwd=ROOT, env=env, stdout=log, stderr=log)
        try:
            yield running
        finally:
            if running.poll() is None:
                running.terminate()
                try:
                    running.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    running.kill()
                    running.wait(timeout=3)


def check_stack(
    output: Path,
    database: str,
    port: int,
    browser_python: str | None,
    browser: str | None,
    frames: Path | None,
    screenshots: Path | None,
) -> dict:
    base = f"http://127.0.0.1:{port}"
    client = Planner(base)
    output.mkdir(parents=True, exist_ok=True)
    server = ["uvicorn", "api.main:app", "--host", "127.0.0.1", "--port", str(port)]
    env = dict(os.environ)
    env.pop("BACKBONE_DATABASE_URL", None)
    env["BACKBONE_EMBEDDED_WORKER"] = "0"
    env["BACKBONE_WEB_DIST"] = str(ROOT / "web" / "dist")
    if database == "postgresql":
        if "BACKBONE_TEST_POSTGRES_URL" not in env:
            raise RuntimeError("Set BACKBONE_TEST_POSTGRES_URL for an isolated PostgreSQL test database.")
        env["BACKBONE_DATABASE_URL"] = env["BACKBONE_TEST_POSTGRES_URL"]

    receipt = output / "durability-receipt.json"
    with TemporaryDirectory(prefix="backbone-verification-") as temp:
        env["BACKBONE_DB_PATH"] = str(Path(temp) / "planner.sqlite3")
        service_log = output / "service.log"
        worker_log = output / "worker.log"
        with process(server, env, service_log):
            health = client.ready(database)
            enqueued = verify_durability(client, "enqueue", receipt)
        with process(server, env, service_log):
            client.ready(database)
            pending = verify_durability(client, "assert-queued", receipt)
            with process(["api.jobs"], env, worker_log):
                completed = verify_durability(client, "assert-complete", receipt)
        with process(server, env, service_log), process(["api.jobs"], env, worker_log):
            client.ready(database)
            restored = verify_durability(client, "after-restart", receipt)
            workflow = verify_planning(client, queued=True)
            if browser_python is not None:
                check_browser(base, output, browser_python, browser, frames, screenshots)
    return {
        "database": health["database"],
        "durability": {
            "enqueued": enqueued,
            "after_api_recreation": pending,
            "external_worker_completion": completed,
            "after_full_recreation": restored,
        },
        "workflow": workflow,
    }


def check_browser(
    base: str,
    output: Path,
    browser_python: str,
    browser: str | None,
    frames: Path | None,
    screenshots: Path | None,
) -> None:
    args = [
        browser_python,
        str(ROOT / "scripts" / "verification_browser.py"),
        "--base",
        base,
        "--expanded",
        "--report",
        str(output / "browser.json"),
    ]
    for option, value in (("--browser", browser), ("--frames", frames), ("--screenshots", screenshots)):
        if value is not None:
            args += [option, str(value)]
    subprocess.run(args, cwd=ROOT, check=True, timeout=180)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", choices=("sqlite", "postgresql"), required=True)
    parser.add_argument("--port", type=int, default=8899)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--browser-python", type=str, help="Python environment containing Playwright")
    parser.add_argument("--browser", type=str, help="Optional Chromium executable")
    parser.add_argument("--frames", type=Path)
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    results = check_stack(
        args.output,
        args.database,
        args.port,
        args.browser_python,
        args.browser,
        args.frames,
        args.screenshots,
    )
    encoded = json.dumps(results, indent=2)
    (args.output / "stack.json").write_text(encoded + "\n", encoding="utf-8")
    print(encoded)


if __name__ == "__main__":
    main()
