#!/usr/bin/env python3
"""Create the demo projects and their templates through the Semaphore API.

The script uses only the public Semaphore API and is safe to re-run: every
object is looked up by name first and created only when it is missing.

It seeds:
  * the main project with SSH and local templates,
  * a second "Sandbox Project" with a local template, so the project picker in
    the web UI has more than one entry to switch between.
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

import httpx
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")

BASE_URL = os.getenv("SEMAPHORE_URL", "http://127.0.0.1:13000").rstrip("/")
USERNAME = os.getenv("SEMAPHORE_USERNAME", "admin")
PASSWORD = os.getenv("SEMAPHORE_ADMIN_PASSWORD") or os.getenv("SEMAPHORE_PASSWORD", "semaphore")
PROJECT_NAME = os.getenv("SEMAPHORE_PROJECT", "Demo Project")
SANDBOX_PROJECT_NAME = os.getenv("SEMAPHORE_SANDBOX_PROJECT", "Sandbox Project")

# Demo Ansible Vault attached to the "Test VM: My playbook" template. The
# password matches ansible/host_vars/test-vm.yml (encrypted with vault ID demo).
DEMO_VAULT_ID = "demo"
DEMO_VAULT_KEY_NAME = "demo-vault"
DEMO_VAULT_PASSWORD = "vault-demo-pass"


class ApiError(RuntimeError):
    pass


class Api:
    def __init__(self) -> None:
        self.http = httpx.Client(base_url=BASE_URL, timeout=60.0, follow_redirects=True)

    def login(self) -> None:
        last_error: Exception | None = None
        for attempt in range(30):
            try:
                response = self.http.post(
                    "/api/auth/login",
                    json={"auth": USERNAME, "password": PASSWORD},
                )
                if response.status_code in (200, 204):
                    return
                raise ApiError(
                    f"Login failed ({response.status_code}): {self._message(response)}"
                )
            except (httpx.ConnectError, httpx.ReadTimeout) as exc:
                last_error = exc
                time.sleep(2)
        raise ApiError(f"Cannot reach Semaphore at {BASE_URL}: {last_error}")

    @staticmethod
    def _message(response: httpx.Response) -> str:
        try:
            data = response.json()
        except ValueError:
            return response.text.strip() or response.reason_phrase
        if isinstance(data, dict):
            return str(data.get("error") or data.get("message") or data)
        return str(data)

    def request(self, method: str, path: str, **kwargs):
        response = self.http.request(method, path, **kwargs)
        if response.status_code >= 400:
            raise ApiError(
                f"{method} {path} failed ({response.status_code}): {self._message(response)}"
            )
        if response.status_code == 204 or not response.content:
            return None
        return response.json()

    def get(self, path: str):
        return self.request("GET", path)

    def post(self, path: str, payload: dict):
        return self.request("POST", path, json=payload)

    def put(self, path: str, payload: dict):
        return self.request("PUT", path, json=payload)


def find_by_name(items: list[dict], name: str) -> dict | None:
    return next((item for item in items if item.get("name") == name), None)


def project_path(project_id: int, suffix: str = "") -> str:
    return f"/api/project/{project_id}{suffix}"


def ensure_project(api: Api, name: str) -> dict:
    projects = api.get("/api/projects") or []
    if name.isdigit():
        project = next((p for p in projects if p["id"] == int(name)), None)
    else:
        project = find_by_name(projects, name)

    if project:
        print(f"  project        exists   #{project['id']} {project['name']}")
        return project

    project = api.post(
        "/api/projects",
        {"name": name, "alert": False, "max_parallel_tasks": 0},
    )
    print(f"  project        created  #{project['id']} {project['name']}")
    return project


def ensure_key(
    api: Api, project_id: int, name: str, key_type: str, **secret_fields
) -> dict:
    keys = api.get(project_path(project_id, "/keys")) or []
    key = find_by_name(keys, name)
    if key:
        print(f"  access key     exists   #{key['id']} {name} ({key_type})")
        return key

    payload = {"project_id": project_id, "name": name, "type": key_type}
    payload.update(secret_fields)
    key = api.post(project_path(project_id, "/keys"), payload)
    print(f"  access key     created  #{key['id']} {name} ({key_type})")
    return key


def ensure_none_key(api: Api, project_id: int) -> dict:
    keys = api.get(project_path(project_id, "/keys")) or []
    key = next((item for item in keys if item.get("type") == "none"), None)
    if key:
        print(f"  access key     exists   #{key['id']} {key['name']} (none)")
        return key
    return ensure_key(api, project_id, "None", "none")


def ensure_repository(api: Api, project_id: int, none_key_id: int) -> dict:
    repos = api.get(project_path(project_id, "/repositories")) or []
    repo = find_by_name(repos, "Ansible demo repo")
    if repo:
        print(f"  repository     exists   #{repo['id']} {repo['git_url']}")
        return repo

    repo = api.post(
        project_path(project_id, "/repositories"),
        {
            "name": "Ansible demo repo",
            "project_id": project_id,
            "git_url": "/repos/ansible",
            "git_branch": "main",
            "ssh_key_id": none_key_id,
        },
    )
    print(f"  repository     created  #{repo['id']} {repo['git_url']} (local mount)")
    return repo


def ensure_inventory(
    api: Api, project_id: int, name: str, ssh_key_id: int, inventory_text: str
) -> dict:
    inventories = api.get(project_path(project_id, "/inventory")) or []
    inventory = find_by_name(inventories, name)
    if inventory:
        print(f"  inventory      exists   #{inventory['id']} {inventory['name']}")
        return inventory

    inventory = api.post(
        project_path(project_id, "/inventory"),
        {
            "project_id": project_id,
            "name": name,
            "type": "static",
            "inventory": inventory_text,
            "ssh_key_id": ssh_key_id,
        },
    )
    print(f"  inventory      created  #{inventory['id']} {inventory['name']}")
    return inventory


def ensure_template(
    api: Api,
    project_id: int,
    name: str,
    description: str,
    playbook: str,
    repository_id: int,
    inventory_id: int,
) -> dict:
    templates = api.get(project_path(project_id, "/templates")) or []
    template = find_by_name(templates, name)
    if template:
        print(f"  template       exists   #{template['id']} {template['name']}")
        return template

    template = api.post(
        project_path(project_id, "/templates"),
        {
            "project_id": project_id,
            "name": name,
            "description": description,
            "playbook": playbook,
            "repository_id": repository_id,
            "inventory_id": inventory_id,
            "app": "ansible",
            "task_params": {
                "allow_override_inventory": True,
                "allow_override_limit": True,
                "allow_debug": True,
            },
        },
    )
    print(f"  template       created  #{template['id']} {template['name']}")
    return template


def remove_template_vault(
    api: Api, project_id: int, template_id: int, vault_id: str, key_id: int
) -> None:
    template = api.get(project_path(project_id, f"/templates/{template_id}"))
    vaults = template.get("vaults") or []
    label = (vault_id or "default").strip().lower() or "default"
    remaining = [
        item
        for item in vaults
        if not (
            str(item.get("name") or "default").strip().lower() == label
            and item.get("vault_key_id") == key_id
        )
    ]
    if len(remaining) == len(vaults):
        return
    template["vaults"] = remaining
    api.put(project_path(project_id, f"/templates/{template_id}"), template)
    print(
        f"  template vault removed  {label} from #{template_id} "
        f"{template.get('name', '')}"
    )


def ensure_template_vault(
    api: Api, project_id: int, template_id: int, vault_id: str, key_id: int
) -> None:
    template = api.get(project_path(project_id, f"/templates/{template_id}"))
    vaults = [dict(item) for item in (template.get("vaults") or [])]
    label = (vault_id or "default").strip().lower() or "default"
    stored_name = None if label == "default" else label
    existing_index = next(
        (
            index
            for index, item in enumerate(vaults)
            if str(item.get("name") or "default").strip().lower() == label
        ),
        None,
    )
    if existing_index is not None:
        existing = vaults[existing_index]
        if (
            existing.get("type") == "password"
            and existing.get("vault_key_id") == key_id
        ):
            print(
                f"  template vault exists   {label} on #{template_id} "
                f"{template.get('name', '')}"
            )
            return
        entry = {
            key: existing[key]
            for key in ("id", "project_id", "template_id")
            if existing.get(key) is not None
        }
        entry.update(
            {
                "name": stored_name,
                "type": "password",
                "vault_key_id": key_id,
                "script": None,
            }
        )
        vaults[existing_index] = entry
        action = "updated"
    else:
        vaults.append(
            {
                "name": stored_name,
                "type": "password",
                "vault_key_id": key_id,
                "script": None,
            }
        )
        action = "created"

    template["vaults"] = vaults
    api.put(project_path(project_id, f"/templates/{template_id}"), template)
    print(
        f"  template vault {action:<8} {label} on #{template_id} "
        f"{template.get('name', '')}"
    )


def seed_main_project(api: Api, project: dict, private_key: str, ssh_password: str) -> dict:
    project_id = project["id"]

    none_key = ensure_none_key(api, project_id)
    ssh_key = ensure_key(
        api,
        project_id,
        "demo-ssh",
        "ssh",
        ssh={"login": "ansible", "private_key": private_key, "passphrase": ""},
    )
    ensure_key(
        api,
        project_id,
        "demo-password",
        "login_password",
        login_password={"login": "ansible", "password": ssh_password},
    )

    repo = ensure_repository(api, project_id, none_key["id"])
    managed_inventory = ensure_inventory(
        api,
        project_id,
        "Demo managed hosts",
        ssh_key["id"],
        "[demo]\nssh-target ansible_host=ssh-target ansible_user=ansible\n",
    )
    local_inventory = ensure_inventory(
        api,
        project_id,
        "Demo localhost",
        none_key["id"],
        "localhost ansible_connection=local\n",
    )
    test_vm_inventory = ensure_inventory(
        api,
        project_id,
        "Test VM",
        ssh_key["id"],
        "test-vm ansible_host=test-vm ansible_user=ansible\n",
    )

    managed_template = ensure_template(
        api,
        project_id,
        "Demo: Connectivity check",
        "Pings the managed host and prints its demo marker.",
        "demo.yml",
        repo["id"],
        managed_inventory["id"],
    )
    local_template = ensure_template(
        api,
        project_id,
        "Demo: Local check",
        "Runs a playbook locally inside the Semaphore container (no credentials).",
        "local.yml",
        repo["id"],
        local_inventory["id"],
    )
    test_vm_template = ensure_template(
        api,
        project_id,
        "Test VM: My playbook",
        "Edit ansible/my-playbook.yml, then run this template against the Ubuntu test VM.",
        "my-playbook.yml",
        repo["id"],
        test_vm_inventory["id"],
    )
    demo_vault_key = ensure_key(
        api,
        project_id,
        DEMO_VAULT_KEY_NAME,
        "login_password",
        login_password={"login": "vault", "password": DEMO_VAULT_PASSWORD},
    )
    # Ansible Vault is opt-in: keep the normal Test VM template free of the
    # demo vault so pressing Run now works without any vault selected.
    remove_template_vault(
        api,
        project_id,
        test_vm_template["id"],
        DEMO_VAULT_ID,
        demo_vault_key["id"],
    )
    vault_demo_template = ensure_template(
        api,
        project_id,
        "Demo: Ansible Vault (opt-in)",
        "Opt-in Ansible Vault demo: open Ansible Vault, tick Use Ansible Vault for this task, and keep vault demo (credential demo-vault) selected.",
        "vault-demo.yml",
        repo["id"],
        test_vm_inventory["id"],
    )
    ensure_template_vault(
        api,
        project_id,
        vault_demo_template["id"],
        DEMO_VAULT_ID,
        demo_vault_key["id"],
    )

    return {
        "project": project,
        "templates": [
            managed_template,
            local_template,
            test_vm_template,
            vault_demo_template,
        ],
        "inventories": [managed_inventory, local_inventory, test_vm_inventory],
    }


def seed_sandbox_project(api: Api, project: dict) -> dict:
    project_id = project["id"]

    none_key = ensure_none_key(api, project_id)
    repo = ensure_repository(api, project_id, none_key["id"])
    local_inventory = ensure_inventory(
        api,
        project_id,
        "Sandbox localhost",
        none_key["id"],
        "localhost ansible_connection=local\n",
    )
    local_template = ensure_template(
        api,
        project_id,
        "Demo: Local check",
        "Local sandbox playbook, useful for testing project switching.",
        "local.yml",
        repo["id"],
        local_inventory["id"],
    )

    return {
        "project": project,
        "templates": [local_template],
        "inventories": [local_inventory],
    }


def main() -> int:
    private_key_path = ROOT / ".state" / "demo_key"
    if not private_key_path.exists():
        print(
            f"Missing {private_key_path}. Run scripts/setup.py first so the demo "
            "SSH key is generated.",
            file=sys.stderr,
        )
        return 1

    print(f"Seeding Semaphore at {BASE_URL} ...")
    api = Api()
    try:
        api.login()

        main_project = ensure_project(api, PROJECT_NAME)
        main_content = seed_main_project(
            api,
            main_project,
            private_key_path.read_text(encoding="utf-8"),
            os.getenv("SSH_TARGET_PASSWORD", "semaphore"),
        )

        sandbox_content = None
        if SANDBOX_PROJECT_NAME and SANDBOX_PROJECT_NAME != PROJECT_NAME:
            sandbox_project = ensure_project(api, SANDBOX_PROJECT_NAME)
            sandbox_content = seed_sandbox_project(api, sandbox_project)

        print("\nDemo content is ready:")
        for content in [main_content] + ([sandbox_content] if sandbox_content else []):
            project = content["project"]
            print(f"  project  #{project['id']} {project['name']}")
            for template in content["templates"]:
                print(f"    template #{template['id']} {template['name']}")

        print(f"\n  Semaphore UI: {BASE_URL}\n")
    except ApiError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    finally:
        api.http.close()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
