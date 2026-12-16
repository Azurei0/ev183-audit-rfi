#!/usr/bin/env python3
"""End-to-end smoke test for the demo web UI.

Start the web UI first (scripts/run.ps1 or scripts/run.sh), then run:

    .venv\\Scripts\\python.exe scripts\\smoke_test.py

The test launches a real Semaphore task with:
  * a custom INI inventory,
  * a newly created SSH credential (using .state/demo_key),
and waits for the Ansible output.
"""

from __future__ import annotations

import os
import sys
import time
from datetime import datetime
from pathlib import Path

import httpx
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")

UI_HOST = os.getenv("APP_HOST", "127.0.0.1")
if UI_HOST in ("0.0.0.0", "::"):
    UI_HOST = "127.0.0.1"
UI_PORT = os.getenv("APP_PORT", "8000")
WEBUI_URL = (os.getenv("WEBUI_URL") or f"http://{UI_HOST}:{UI_PORT}").rstrip("/")
TEMPLATE_NAME = os.getenv("DEMO_TEMPLATE_NAME", "Demo: Connectivity check")
TARGET_HOST = os.getenv("DEMO_TARGET_HOST", "ssh-target")
TARGET_USER = os.getenv("DEMO_TARGET_USER", "ansible")
TIMEOUT_SECONDS = int(os.getenv("SMOKE_TIMEOUT", "300"))
MARKER = "This host is managed by Semaphore UI"
UI_USERNAME = os.getenv("WEBUI_USERNAME") or os.getenv("SEMAPHORE_USERNAME", "admin")
UI_PASSWORD = (
    os.getenv("WEBUI_PASSWORD")
    or os.getenv("SEMAPHORE_ADMIN_PASSWORD")
    or os.getenv("SEMAPHORE_PASSWORD", "semaphore")
)


def api_error(response: httpx.Response) -> str:
    try:
        data = response.json()
    except ValueError:
        return response.text.strip() or response.reason_phrase
    if isinstance(data, dict):
        return str(data.get("detail") or data.get("error") or data)
    return str(data)


def main() -> int:
    private_key_path = ROOT / ".state" / "demo_key"
    if not private_key_path.exists():
        print(f"Missing {private_key_path}. Run scripts/setup.py first.", file=sys.stderr)
        return 1

    client = httpx.Client(base_url=WEBUI_URL, timeout=30.0)

    try:
        response = client.post(
            "/api/auth/login",
            json={"username": UI_USERNAME, "password": UI_PASSWORD},
        )
        if response.status_code != 200:
            raise RuntimeError(
                f"Web UI sign-in failed ({response.status_code}): "
                f"{api_error(response)}. Check WEBUI_USERNAME/WEBUI_PASSWORD or "
                "SEMAPHORE_USERNAME/SEMAPHORE_ADMIN_PASSWORD."
            )

        response = client.get("/api/state")
        if response.status_code != 200:
            raise RuntimeError(
                f"Cannot read the web UI state ({response.status_code}): "
                f"{api_error(response)}. Is scripts/run.ps1 running?"
            )
        state = response.json()

        templates = state.get("templates") or []
        template = next(
            (item for item in templates if item.get("name") == TEMPLATE_NAME),
            templates[0] if templates else None,
        )
        if template is None:
            raise RuntimeError(
                "No task templates found. Run scripts/bootstrap_semaphore.py."
            )

        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        inventory_text = (
            "[demo]\n"
            f"{TARGET_HOST} ansible_host={TARGET_HOST} ansible_user={TARGET_USER}\n"
        )

        payload = {
            "template_id": template["id"],
            "inventory": {
                "mode": "custom",
                "format": "ini",
                "text": inventory_text,
                "name": f"Smoke test {stamp}",
            },
            "credentials": {
                "mode": "new",
                "new_key": {
                    "name": f"smoke-ssh-{stamp}",
                    "login": TARGET_USER,
                    "private_key": private_key_path.read_text(encoding="utf-8"),
                    "passphrase": "",
                },
            },
        }

        print(f"Web UI      : {WEBUI_URL}")
        print(f"Template    : {template['name']}")
        print(f"Target      : {TARGET_USER}@{TARGET_HOST}")
        print("Credentials : new SSH key (created by the web UI backend)")

        response = client.post("/api/runs", json=payload)
        if response.status_code != 200:
            raise RuntimeError(
                f"Starting the run failed ({response.status_code}): {api_error(response)}"
            )

        run = response.json()
        task_id = run["task_id"]
        print(f"Task        : #{task_id}")
        print(f"Inventory   : {run.get('inventory_name')}")

        deadline = time.time() + TIMEOUT_SECONDS
        last_status = None
        result = None
        while time.time() < deadline:
            response = client.get(f"/api/runs/{task_id}")
            if response.status_code != 200:
                raise RuntimeError(
                    f"Polling the run failed ({response.status_code}): {api_error(response)}"
                )
            result = response.json()
            status = result["task"].get("status")
            if status != last_status:
                print(f"Status      : {status}")
                last_status = status
            if result.get("finished"):
                break
            time.sleep(2)

        if result is None or not result.get("finished"):
            raise RuntimeError(
                f"Task #{task_id} did not finish within {TIMEOUT_SECONDS} seconds."
            )

        output = "\n".join(result.get("output") or [])
        tail = "\n".join(output.splitlines()[-30:])

        print("\n--- last output lines ------------------------------------")
        print(tail)
        print("----------------------------------------------------------\n")

        status = result["task"].get("status")
        if status != "success":
            raise RuntimeError(f"Task finished with status '{status}'.")

        if MARKER not in output:
            raise RuntimeError(
                "Task succeeded, but the expected demo marker was not found in the output."
            )

        print(f"PASS: task #{task_id} succeeded and returned the managed-host output.")
        return 0
    except (httpx.HTTPError, RuntimeError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1
    finally:
        client.close()


if __name__ == "__main__":
    raise SystemExit(main())
