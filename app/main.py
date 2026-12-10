"""FastAPI backend that drives Semaphore UI task templates for the demo UI."""

from __future__ import annotations

import os
import time
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .semaphore_client import SemaphoreClient, SemaphoreError

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")

SEMAPHORE_URL = os.getenv("SEMAPHORE_URL", "http://127.0.0.1:13000").rstrip("/")
SEMAPHORE_USERNAME = os.getenv("SEMAPHORE_USERNAME", "admin")
SEMAPHORE_PASSWORD = os.getenv("SEMAPHORE_ADMIN_PASSWORD") or os.getenv(
    "SEMAPHORE_PASSWORD", "semaphore"
)
SEMAPHORE_API_TOKEN = os.getenv("SEMAPHORE_API_TOKEN", "").strip()
SEMAPHORE_PROJECT = os.getenv("SEMAPHORE_PROJECT", "Demo Project")
SEMAPHORE_VERIFY_SSL = os.getenv("SEMAPHORE_VERIFY_SSL", "1").strip().lower() not in {
    "0",
    "false",
    "no",
}
STATIC_DIR = Path(__file__).parent / "static"

FINISHED_STATUSES = {"success", "error", "stopped", "rejected"}

app = FastAPI(
    title="Semaphore Runner",
    description="A small web UI around the Semaphore UI task API.",
)


@lru_cache(maxsize=1)
def get_client() -> SemaphoreClient:
    return SemaphoreClient(
        base_url=SEMAPHORE_URL,
        username=SEMAPHORE_USERNAME,
        password=SEMAPHORE_PASSWORD,
        api_token=SEMAPHORE_API_TOKEN,
        project_name=SEMAPHORE_PROJECT,
        verify_ssl=SEMAPHORE_VERIFY_SSL,
    )


class NewKeyInput(BaseModel):
    name: str = ""
    login: str = ""
    private_key: str = ""
    passphrase: str = ""


class CredentialsInput(BaseModel):
    mode: Literal["inventory", "none", "existing", "new"] = "inventory"
    key_id: int | None = None
    new_key: NewKeyInput | None = None


class InventoryInput(BaseModel):
    mode: Literal["template", "custom"] = "template"
    format: Literal["ini", "yaml"] = "ini"
    text: str = ""
    name: str = ""


class RunInput(BaseModel):
    template_id: int
    project_id: int | None = None
    inventory: InventoryInput = Field(default_factory=InventoryInput)
    credentials: CredentialsInput = Field(default_factory=CredentialsInput)


@app.exception_handler(SemaphoreError)
async def semaphore_error_handler(_request, exc: SemaphoreError) -> JSONResponse:
    if exc.status_code is None:
        status = 502
    elif exc.status_code == 404:
        status = 404
    elif 400 <= exc.status_code < 500 and exc.status_code not in (401, 403):
        status = 400
    else:
        status = 502
    return JSONResponse(status_code=status, content={"detail": str(exc)})


@app.get("/api/health")
def health() -> dict[str, Any]:
    project = get_client().get_project()
    return {
        "ok": True,
        "semaphore_url": SEMAPHORE_URL,
        "project": {"id": project["id"], "name": project["name"]},
    }


@app.get("/api/state")
def state(project_id: int | None = None) -> dict[str, Any]:
    client = get_client()
    projects = client.list_projects()
    project = client.get_project(project_id)
    pid = project["id"]
    templates = client.list_templates(pid)
    inventories = client.list_inventories(pid)
    keys = client.list_keys(pid)
    repositories = client.list_repositories(pid)

    public_templates = []
    for template in templates:
        last_task = template.get("last_task") or None
        public_templates.append(
            {
                "id": template["id"],
                "name": template.get("name", ""),
                "description": template.get("description"),
                "playbook": template.get("playbook"),
                "app": template.get("app") or "ansible",
                "inventory_id": template.get("inventory_id"),
                "repository_id": template.get("repository_id"),
                "type": template.get("type") or "",
                "last_task": (
                    {
                        "id": last_task.get("id"),
                        "status": last_task.get("status"),
                        "start": last_task.get("start"),
                        "end": last_task.get("end"),
                    }
                    if last_task
                    else None
                ),
            }
        )

    public_inventories = [
        {
            "id": inventory["id"],
            "name": inventory.get("name", ""),
            "type": inventory.get("type", ""),
            "ssh_key_id": inventory.get("ssh_key_id"),
            "become_key_id": inventory.get("become_key_id"),
            "inventory": inventory.get("inventory") or "",
        }
        for inventory in inventories
    ]

    public_keys = [
        {
            "id": key["id"],
            "name": key.get("name", ""),
            "type": key.get("type", ""),
        }
        for key in keys
    ]

    return {
        "semaphore_url": SEMAPHORE_URL,
        "project": {"id": project["id"], "name": project["name"]},
        "projects": sorted(
            [
                {"id": item["id"], "name": item.get("name", "")}
                for item in projects
            ],
            key=lambda item: item["name"].lower(),
        ),
        "templates": public_templates,
        "inventories": public_inventories,
        "keys": public_keys,
        "repositories": [
            {
                "id": repository["id"],
                "name": repository.get("name", ""),
                "git_url": repository.get("git_url", ""),
            }
            for repository in repositories
        ],
    }


def _find_template(
    client: SemaphoreClient, project_id: int, template_id: int
) -> dict[str, Any]:
    template = next(
        (
            item
            for item in client.list_templates(project_id)
            if item["id"] == template_id
        ),
        None,
    )
    if template is None:
        raise HTTPException(
            status_code=404,
            detail=f"Task template #{template_id} was not found in Semaphore.",
        )
    return template


def _new_key(
    client: SemaphoreClient, project_id: int, model: NewKeyInput
) -> dict[str, Any]:
    private_key = model.private_key.strip()
    if not private_key:
        raise HTTPException(
            status_code=400,
            detail="A private key is required when creating new credentials.",
        )
    if "PRIVATE KEY" not in private_key:
        raise HTTPException(
            status_code=400,
            detail=(
                "The supplied value does not look like a PEM/OpenSSH private key. "
                "Paste the full key, including the BEGIN/END lines."
            ),
        )

    name = model.name.strip() or f"ui-key-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
    return client.create_key(
        project_id,
        {
            "project_id": project_id,
            "name": name,
            "type": "ssh",
            "ssh": {
                "login": model.login.strip(),
                "private_key": private_key,
                "passphrase": model.passphrase,
            },
        },
    )


def _resolve_credential(
    client: SemaphoreClient,
    project_id: int,
    credentials: CredentialsInput,
    inherited_key_id: int | None,
) -> tuple[int | None, str]:
    """Return (access key id, human readable label)."""

    keys = {key["id"]: key for key in client.list_keys(project_id)}

    if credentials.mode == "inventory":
        key = keys.get(inherited_key_id) if inherited_key_id else None
        if key is None:
            return None, "no login"
        return key["id"], f"{key.get('name')} (saved login)"

    if credentials.mode == "none":
        return None, "no login"

    if credentials.mode == "existing":
        if credentials.key_id is None or credentials.key_id not in keys:
            raise HTTPException(
                status_code=400,
                detail="Choose an existing access key or add a new one.",
            )
        key = keys[credentials.key_id]
        if key.get("type") not in ("ssh", "login_password", "none"):
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Access key '{key.get('name')}' has type '{key.get('type')}' "
                    "and cannot be used as managed-host credentials."
                ),
            )
        return key["id"], f"{key.get('name')} (selected login)"

    if credentials.new_key is None:
        raise HTTPException(
            status_code=400,
            detail="New credentials were selected but no key details were supplied.",
        )
    key = _new_key(client, project_id, credentials.new_key)
    return key["id"], f"{key.get('name')} (new login)"


def _build_inventory_payload(
    project_id: int,
    template: dict[str, Any],
    request: RunInput,
    source_inventory: dict[str, Any] | None,
    key_id: int | None,
    stamp: str,
) -> dict[str, Any]:
    """Build the Semaphore inventory that the task will run against."""

    inventory_input = request.inventory
    template_name = template.get("name", "task")

    if inventory_input.mode == "template":
        if source_inventory is None:
            raise HTTPException(
                status_code=400,
                detail="The selected template has no inventory. Use a custom inventory.",
            )
        if source_inventory.get("type") not in ("static", "static-yaml"):
            raise HTTPException(
                status_code=400,
                detail=(
                    "This demo can only copy static inventories. "
                    "Use a custom inventory for this template."
                ),
            )
        text = source_inventory.get("inventory") or ""
        inventory_type = source_inventory.get("type")
        suggested_name = f"UI: {template_name} ({stamp})"
    else:
        text = inventory_input.text
        if not text.strip():
            raise HTTPException(
                status_code=400,
                detail="Custom inventory content is empty.",
            )
        inventory_type = "static-yaml" if inventory_input.format == "yaml" else "static"
        suggested_name = f"UI: {template_name} (custom, {stamp})"

    payload: dict[str, Any] = {
        "project_id": project_id,
        "name": (inventory_input.name.strip() or suggested_name)[:200],
        "type": inventory_type,
        "inventory": text,
        "ssh_key_id": key_id,
    }
    if source_inventory and source_inventory.get("become_key_id"):
        payload["become_key_id"] = source_inventory["become_key_id"]

    return payload


@app.post("/api/runs")
def create_run(request: RunInput) -> dict[str, Any]:
    client = get_client()
    project = client.get_project(request.project_id)
    project_id = project["id"]
    template = _find_template(client, project_id, request.template_id)
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    if request.inventory.mode == "template" and not template.get("inventory_id"):
        raise HTTPException(
            status_code=400,
            detail="The selected template has no inventory. Use a custom inventory.",
        )

    source_inventory = None
    if template.get("inventory_id"):
        try:
            source_inventory = client.get_inventory(
                project_id, template["inventory_id"]
            )
        except SemaphoreError:
            source_inventory = None

    if request.inventory.mode == "template" and source_inventory is None:
        raise HTTPException(
            status_code=400,
            detail="The template inventory no longer exists. Use a custom inventory.",
        )

    inherited_key_id = source_inventory.get("ssh_key_id") if source_inventory else None
    key_id, key_label = _resolve_credential(
        client, project_id, request.credentials, inherited_key_id
    )

    # When the template inventory and its credential are both kept, the task can
    # simply use the template as-is. Any override needs a fresh inventory that
    # points at the chosen credential.
    needs_inventory = (
        request.inventory.mode == "custom" or request.credentials.mode != "inventory"
    )

    inventory_id = None
    inventory_name = source_inventory.get("name") if source_inventory else None
    if needs_inventory:
        payload = _build_inventory_payload(
            project_id, template, request, source_inventory, key_id, stamp
        )
        inventory = client.create_inventory(project_id, payload)
        inventory_id = inventory["id"]
        inventory_name = inventory.get("name")

    task_payload: dict[str, Any] = {"template_id": template["id"]}
    if inventory_id is not None:
        task_payload["inventory_id"] = inventory_id

    task = client.create_task(project_id, task_payload)
    return {
        "task_id": task["id"],
        "status": task.get("status"),
        "project": {"id": project_id, "name": project["name"]},
        "template": {"id": template["id"], "name": template.get("name")},
        "inventory_id": inventory_id,
        "inventory_name": inventory_name,
        "credential": key_label,
    }


def _output_signature(output: list[dict[str, Any]]) -> tuple[int, int]:
    return (
        len(output),
        sum(len(line.get("output", "")) for line in output),
    )


def _get_settled_output(
    client: SemaphoreClient, project_id: int, task_id: int, finished: bool
) -> list[dict[str, Any]]:
    """Return output, waiting briefly for Semaphore's async log flush.

    Semaphore can flip the task status to success/error just before its log
    writer stores the last lines. Re-reading until the output is stable avoids
    returning a truncated tail to the UI.
    """

    output = client.get_task_output(project_id, task_id)
    if not finished:
        return output

    previous = _output_signature(output)
    stable_checks = 0
    deadline = time.monotonic() + 2.0

    while time.monotonic() < deadline:
        time.sleep(0.25)
        fresh = client.get_task_output(project_id, task_id)
        signature = _output_signature(fresh)
        if signature == previous:
            stable_checks += 1
            if stable_checks >= 2:
                return fresh
        else:
            stable_checks = 0
            previous = signature
        output = fresh

    return output


@app.get("/api/runs/{task_id}")
def get_run(task_id: int, project_id: int | None = None) -> dict[str, Any]:
    client = get_client()
    if project_id is None:
        project_id = client.get_project(None)["id"]

    task = client.get_task(project_id, task_id)
    finished = task.get("status") in FINISHED_STATUSES
    output = _get_settled_output(client, project_id, task_id, finished)
    return {
        "project_id": project_id,
        "task": {
            "id": task.get("id"),
            "status": task.get("status"),
            "created": task.get("created"),
            "start": task.get("start"),
            "end": task.get("end"),
            "message": task.get("message", ""),
            "inventory_id": task.get("inventory_id"),
        },
        "output": [line.get("output", "") for line in output],
        "finished": finished,
    }


@app.post("/api/runs/{task_id}/stop")
def stop_run(task_id: int, project_id: int | None = None) -> dict[str, Any]:
    client = get_client()
    if project_id is None:
        project_id = client.get_project(None)["id"]
    client.stop_task(project_id, task_id)
    return {"ok": True}


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")
