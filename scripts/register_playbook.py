#!/usr/bin/env python3
"""Register a playbook from the mounted ansible/ folder as a Semaphore template.

Examples:
    .venv\\Scripts\\python.exe scripts\\register_playbook.py ansible/my-web.yml
    .venv\\Scripts\\python.exe scripts\\register_playbook.py my-web.yml --name "My web app" --inventory "Test VM"

The playbook file must live under ansible/ (which is mounted into Semaphore at
/repos/ansible). No git commit is needed for the demo's local repository.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

import httpx
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
ANSIBLE_DIR = ROOT / "ansible"
load_dotenv(ROOT / ".env")

BASE_URL = os.getenv("SEMAPHORE_URL", "http://127.0.0.1:13000").rstrip("/")
USERNAME = os.getenv("SEMAPHORE_USERNAME", "admin")
PASSWORD = os.getenv("SEMAPHORE_ADMIN_PASSWORD") or os.getenv("SEMAPHORE_PASSWORD", "semaphore")
DEFAULT_PROJECT = os.getenv("SEMAPHORE_PROJECT", "Demo Project")
DEFAULT_INVENTORY = os.getenv("DEMO_TEST_VM_INVENTORY", "Test VM")
DEFAULT_REPOSITORY = os.getenv("DEMO_REPOSITORY", "Ansible demo repo")


class ApiError(RuntimeError):
    pass


class Api:
    def __init__(self) -> None:
        self.http = httpx.Client(base_url=BASE_URL, timeout=60.0, follow_redirects=True)

    def login(self) -> None:
        response = self.http.post(
            "/api/auth/login",
            json={"auth": USERNAME, "password": PASSWORD},
        )
        if response.status_code not in (200, 204):
            raise ApiError(
                f"Login failed ({response.status_code}). Check .env credentials."
            )

    def request(self, method: str, path: str, **kwargs):
        response = self.http.request(method, path, **kwargs)
        if response.status_code >= 400:
            try:
                data = response.json()
                detail = data.get("error") or data.get("message") or data
            except ValueError:
                detail = response.text.strip() or response.reason_phrase
            raise ApiError(f"{method} {path} failed ({response.status_code}): {detail}")
        if response.status_code == 204 or not response.content:
            return None
        return response.json()

    def get(self, path: str):
        return self.request("GET", path)

    def post(self, path: str, payload: dict):
        return self.request("POST", path, json=payload)


def find_by_name(items: list[dict], name: str, kind: str) -> dict:
    item = next((entry for entry in items if entry.get("name") == name), None)
    if item is None:
        available = ", ".join(entry.get("name", "?") for entry in items) or "none"
        raise ApiError(f"{kind} '{name}' was not found. Available: {available}")
    return item


def resolve_playbook(argument: str) -> tuple[str, Path]:
    candidate = Path(argument)
    if candidate.is_absolute():
        try:
            relative = candidate.resolve().relative_to(ANSIBLE_DIR.resolve())
        except ValueError as exc:
            raise ApiError(
                f"Playbook must live under {ANSIBLE_DIR} (the mounted repository)."
            ) from exc
    else:
        parts = list(candidate.parts)
        if parts and parts[0].lower() == "ansible":
            parts = parts[1:]
        relative = Path(*parts)

    relative = Path(relative)
    if relative.is_absolute() or ".." in relative.parts:
        raise ApiError("Use a playbook path relative to the ansible/ folder.")

    local_path = (ANSIBLE_DIR / relative).resolve()
    if not local_path.is_relative_to(ANSIBLE_DIR.resolve()):
        raise ApiError("Playbook path must stay inside the ansible/ folder.")
    if not local_path.exists():
        raise ApiError(f"Playbook file not found: {local_path}")
    if local_path.suffix.lower() not in (".yml", ".yaml"):
        raise ApiError("Playbook must be a .yml or .yaml file.")

    text = local_path.read_text(encoding="utf-8", errors="replace")
    if not text.strip():
        raise ApiError(f"Playbook file is empty: {local_path}")
    if "hosts:" not in text and "import_playbook:" not in text:
        print(
            "WARNING: the file does not contain 'hosts:' or 'import_playbook:'. "
            "It may not be a valid playbook.",
            file=sys.stderr,
        )

    return relative.as_posix(), local_path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "playbook",
        help="playbook file under ansible/, e.g. ansible/my-web.yml or my-web.yml",
    )
    parser.add_argument(
        "--name",
        help="template name (default: the playbook file name without extension)",
    )
    parser.add_argument(
        "--inventory",
        default=DEFAULT_INVENTORY,
        help=f"Semaphore inventory name (default: {DEFAULT_INVENTORY})",
    )
    parser.add_argument(
        "--repository",
        default=DEFAULT_REPOSITORY,
        help=f"Semaphore repository name (default: {DEFAULT_REPOSITORY})",
    )
    parser.add_argument(
        "--project",
        default=DEFAULT_PROJECT,
        help=f"Semaphore project name (default: {DEFAULT_PROJECT})",
    )
    parser.add_argument(
        "--description",
        help="optional template description",
    )
    args = parser.parse_args()

    playbook, local_path = resolve_playbook(args.playbook)
    template_name = (args.name or local_path.stem).strip()
    if not template_name:
        raise ApiError("Template name cannot be empty.")

    api = Api()
    try:
        api.login()

        projects = api.get("/api/projects") or []
        project = find_by_name(projects, args.project, "Project")
        project_id = project["id"]

        base = f"/api/project/{project_id}"
        inventories = api.get(f"{base}/inventory") or []
        inventory = find_by_name(inventories, args.inventory, "Inventory")

        repositories = api.get(f"{base}/repositories") or []
        repository = find_by_name(repositories, args.repository, "Repository")

        templates = api.get(f"{base}/templates") or []
        existing = next(
            (item for item in templates if item.get("name") == template_name), None
        )
        if existing:
            print(
                f"Template '{template_name}' already exists (#{existing['id']}). "
                "Edit it in the Semaphore UI if you need a different playbook."
            )
            return 0

        template = api.post(
            f"{base}/templates",
            {
                "project_id": project_id,
                "name": template_name,
                "description": args.description
                or f"Runs {playbook} against the {args.inventory} inventory.",
                "playbook": playbook,
                "repository_id": repository["id"],
                "inventory_id": inventory["id"],
                "app": "ansible",
                "task_params": {
                    "allow_override_inventory": True,
                    "allow_override_limit": True,
                    "allow_debug": True,
                },
            },
        )

        print(
            "\nTemplate created:\n"
            f"  name      : {template_name}\n"
            f"  id        : #{template['id']}\n"
            f"  playbook  : {playbook}\n"
            f"  inventory : {args.inventory}\n"
            f"  project   : {args.project}\n"
            f"\nRun it in the web UI: http://127.0.0.1:8000\n"
            f"  {args.project} -> {template_name} -> Run now\n"
            "If the web UI is already open, press Refresh to load the new template.\n"
        )
        return 0
    except ApiError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    finally:
        api.http.close()


if __name__ == "__main__":
    raise SystemExit(main())
