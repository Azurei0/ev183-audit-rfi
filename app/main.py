"""FastAPI backend that drives Semaphore UI task templates for the demo UI."""

from __future__ import annotations

import logging
import os
import re
import tempfile
import threading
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

from .ansible_vault import (
    VaultError,
    decrypt_vault_text,
    encrypt_vault_text,
    is_vault_data,
    vault_id_from_header,
)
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
_ANSIBLE_REPO_DIR = Path(os.getenv("ANSIBLE_REPO_DIR", "ansible"))
if not _ANSIBLE_REPO_DIR.is_absolute():
    _ANSIBLE_REPO_DIR = ROOT / _ANSIBLE_REPO_DIR
ANSIBLE_REPO_DIR = _ANSIBLE_REPO_DIR.resolve()
VAULT_ID_RE = re.compile(r"^[a-z0-9_.-]+$")

FINISHED_STATUSES = {"success", "error", "stopped", "rejected"}
logger = logging.getLogger(__name__)
# Semaphore loads the template snapshot synchronously when a task is queued.
# Serialize the brief apply -> create task -> restore window so concurrent runs
# cannot observe another run's temporary vault selection.
_vault_write_lock = threading.Lock()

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


class NewSudoInput(BaseModel):
    name: str = ""
    login: str = "root"
    password: str = ""


class SudoInput(BaseModel):
    mode: Literal["inventory", "none", "existing", "new"] = "inventory"
    key_id: int | None = None
    new_key: NewSudoInput | None = None


class InventoryInput(BaseModel):
    mode: Literal["template", "existing", "custom"] = "template"
    inventory_id: int | None = None
    format: Literal["ini", "yaml"] = "ini"
    text: str = ""
    name: str = ""


class RunOptionsInput(BaseModel):
    limit: list[str] = Field(default_factory=list)
    debug_level: int = 0


class NewVaultCredentialInput(BaseModel):
    name: str = ""
    password: str = ""


class VaultInput(BaseModel):
    name: str = ""
    key_id: int | None = None
    new_credential: NewVaultCredentialInput | None = None


class VaultCreateInput(BaseModel):
    project_id: int | None = None
    template_id: int
    vault: VaultInput


class VaultFileReadInput(BaseModel):
    path: str
    password: str


class VaultFileWriteInput(BaseModel):
    path: str
    password: str
    content: str
    vault_id: str = ""
    overwrite: bool = False


class RunInput(BaseModel):
    template_id: int
    project_id: int | None = None
    inventory: InventoryInput = Field(default_factory=InventoryInput)
    credentials: CredentialsInput = Field(default_factory=CredentialsInput)
    sudo: SudoInput = Field(default_factory=SudoInput)
    vault: VaultInput | None = None
    selected_vaults: list[str] | None = None
    options: RunOptionsInput = Field(default_factory=RunOptionsInput)


def _limit_list(value: Any) -> list[str]:
    """Normalise Semaphore template task_params.limit to a list of strings."""

    if value is None:
        return []
    if isinstance(value, str):
        return [part.strip() for part in value.split(",") if part.strip()]
    if isinstance(value, (list, tuple)):
        return [str(item).strip() for item in value if str(item).strip()]
    return []


def _public_vaults(
    vaults: list[dict[str, Any]], keys_by_id: dict[int, dict[str, Any]]
) -> list[dict[str, Any]]:
    """Return safe-to-display vault metadata without exposing any secrets."""

    result = []
    for vault in vaults or []:
        name = vault.get("name") or "default"
        vault_type = vault.get("type") or "password"
        item: dict[str, Any] = {
            "id": vault.get("id"),
            "name": name,
            "type": vault_type,
            "vault_key_id": vault.get("vault_key_id"),
            "script": vault.get("script"),
            "credential": None,
        }
        if vault_type == "password":
            key_id = vault.get("vault_key_id")
            key = keys_by_id.get(key_id) if key_id else None
            if key is not None:
                item["credential"] = key.get("name", "")
            elif key_id is not None:
                item["credential"] = f"missing key #{key_id}"
        result.append(item)
    return result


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
    keys_by_id = {key["id"]: key for key in keys}

    public_templates = []
    for template in templates:
        # The collection endpoint does not load template vaults; read the
        # individual template to show the vaults attached to it.
        detail = template
        try:
            detail = client.get_template(pid, template["id"])
        except SemaphoreError:
            detail = template
        last_task = template.get("last_task") or detail.get("last_task") or None
        task_params = detail.get("task_params") or template.get("task_params") or {}
        public_templates.append(
            {
                "id": template["id"],
                "name": template.get("name", ""),
                "description": template.get("description"),
                "playbook": template.get("playbook"),
                "app": detail.get("app") or "ansible",
                "inventory_id": template.get("inventory_id"),
                "repository_id": template.get("repository_id"),
                "type": template.get("type") or "",
                "allow_override_inventory": bool(
                    task_params.get("allow_override_inventory")
                ),
                "allow_override_limit": bool(
                    task_params.get("allow_override_limit")
                ),
                "allow_debug": bool(task_params.get("allow_debug")),
                "limit": _limit_list(task_params.get("limit")),
                "vaults": _public_vaults(detail.get("vaults") or [], keys_by_id),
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
        "vault_files": _list_vault_files(),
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
    try:
        return client.get_template(project_id, template_id)
    except SemaphoreError as exc:
        if exc.status_code == 404:
            raise HTTPException(
                status_code=404,
                detail=f"Task template #{template_id} was not found in Semaphore.",
            ) from exc
        raise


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
    keys: dict[int, dict[str, Any]],
) -> tuple[int | None, str]:
    """Resolve the managed-host login key. Returns (key id, label)."""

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


def _new_sudo_key(
    client: SemaphoreClient, project_id: int, model: NewSudoInput
) -> dict[str, Any]:
    if not model.password:
        raise HTTPException(
            status_code=400,
            detail="A password is required when creating a new sudo credential.",
        )

    name = model.name.strip() or f"ui-sudo-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
    return client.create_key(
        project_id,
        {
            "project_id": project_id,
            "name": name,
            "type": "login_password",
            "login_password": {
                "login": model.login.strip() or "root",
                "password": model.password,
            },
        },
    )


def _resolve_sudo(
    client: SemaphoreClient,
    project_id: int,
    sudo: SudoInput,
    inherited_become_key_id: int | None,
    keys: dict[int, dict[str, Any]],
) -> tuple[int | None, str]:
    """Resolve the sudo/become key. Returns (key id, label).

    Semaphore stores this as Inventory.become_key_id. Only login_password keys
    (and the special none key) are valid become credentials.
    """

    if sudo.mode == "inventory":
        key = keys.get(inherited_become_key_id) if inherited_become_key_id else None
        if key is None:
            return None, "no sudo password (default)"
        if key.get("type") == "none":
            return key["id"], "no sudo password (default)"
        return key["id"], f"{key.get('name')} (inventory sudo)"

    if sudo.mode == "none":
        return None, "no sudo password"

    if sudo.mode == "existing":
        if sudo.key_id is None or sudo.key_id not in keys:
            raise HTTPException(
                status_code=400,
                detail="Choose an existing sudo password key or add a new one.",
            )
        key = keys[sudo.key_id]
        if key.get("type") != "login_password":
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Access key '{key.get('name')}' is not a password key. "
                    "Sudo credentials must be a login/password key."
                ),
            )
        return key["id"], f"{key.get('name')} (sudo password)"

    if sudo.new_key is None:
        raise HTTPException(
            status_code=400,
            detail="New sudo credentials were selected but no key details were supplied.",
        )
    key = _new_sudo_key(client, project_id, sudo.new_key)
    return key["id"], f"{key.get('name')} (new sudo password)"


def _normalise_vault_name(value: str) -> tuple[str | None, str]:
    """Return (stored name, display label). Empty means the default vault ID."""

    cleaned = value.strip().lower()
    if not cleaned or cleaned == "default":
        return None, "default"
    return cleaned, cleaned


def _validate_vault_input(
    template: dict[str, Any],
    vault: VaultInput | None,
    keys: dict[int, dict[str, Any]],
) -> None:
    if vault is None:
        return
    if (template.get("app") or "ansible") != "ansible":
        raise HTTPException(
            status_code=400,
            detail="Ansible Vault can only be attached to Ansible templates.",
        )
    if vault.new_credential is not None:
        if vault.key_id is not None:
            raise HTTPException(
                status_code=400,
                detail=(
                    "Choose either an existing vault credential or create a new "
                    "one, not both."
                ),
            )
        if not vault.new_credential.password:
            raise HTTPException(
                status_code=400,
                detail=(
                    "A vault password is required when creating a new vault "
                    "credential."
                ),
            )
        return
    if vault.key_id is None or vault.key_id not in keys:
        raise HTTPException(
            status_code=400,
            detail="Choose an existing vault password credential or create a new one.",
        )
    key = keys[vault.key_id]
    if key.get("type") != "login_password":
        raise HTTPException(
            status_code=400,
            detail=(
                f"Access key '{key.get('name')}' is not a password key. "
                "Vault credentials must be a login/password key."
            ),
        )


def _create_vault_credential(
    client: SemaphoreClient, project_id: int, model: NewVaultCredentialInput
) -> dict[str, Any]:
    name = model.name.strip() or f"ui-vault-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
    return client.create_key(
        project_id,
        {
            "project_id": project_id,
            "name": name,
            "type": "login_password",
            "login_password": {
                "login": "vault",
                "password": model.password,
            },
        },
    )


def _vault_label(vault: dict[str, Any]) -> str:
    return str(vault.get("name") or "default").strip().lower() or "default"


def _validate_selected_vaults(
    template: dict[str, Any],
    selected_vaults: list[str] | None,
    vault: VaultInput | None,
) -> None:
    if selected_vaults is None:
        return
    available = {_vault_label(item) for item in (template.get("vaults") or [])}
    new_label = None
    if vault is not None:
        _, new_label = _normalise_vault_name(vault.name)
    for raw in selected_vaults:
        label = str(raw or "default").strip().lower() or "default"
        if label not in available and label != new_label:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Vault '{label}' is not attached to this template. "
                    "Refresh the page and choose an available vault."
                ),
            )


def _resolve_vault_key(
    client: SemaphoreClient,
    project_id: int,
    template: dict[str, Any],
    vault: VaultInput,
    keys: dict[int, dict[str, Any]],
) -> tuple[int, dict[str, Any] | None]:
    """Validate the vault input and create/reuse its password credential."""

    _validate_vault_input(template, vault, keys)
    created_credential: dict[str, Any] | None = None
    key_id = vault.key_id
    if vault.new_credential is not None:
        created = _create_vault_credential(client, project_id, vault.new_credential)
        key_id = created["id"]
        created_credential = {
            "id": created["id"],
            "name": created.get("name", ""),
            "type": created.get("type") or "login_password",
        }
        keys[created["id"]] = created_credential
    if key_id is None:
        raise HTTPException(
            status_code=400,
            detail="Choose an existing vault password credential or create a new one.",
        )
    return key_id, created_credential


def _vaults_for_update(vaults: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Send vaults without row IDs so Semaphore inserts the exact desired set.

    UpdateTemplateVaults updates by ID and deletes rows missing from the
    request. Restoring a vault that was temporarily removed must therefore
    insert it fresh, not update a deleted row ID.
    """

    return [
        {
            "name": item.get("name"),
            "type": item.get("type") or "password",
            "vault_key_id": item.get("vault_key_id"),
            "script": item.get("script"),
        }
        for item in vaults
    ]


def _save_template_vaults(
    client: SemaphoreClient,
    project_id: int,
    template: dict[str, Any],
    updated_vaults: list[dict[str, Any]],
    created_credential: dict[str, Any] | None,
) -> None:
    payload = dict(template)
    payload["vaults"] = _vaults_for_update(updated_vaults)
    try:
        client.update_template(project_id, template["id"], payload)
    except Exception:
        if created_credential is not None:
            try:
                client.delete_key(project_id, created_credential["id"])
            except Exception:
                pass
        raise
    template["vaults"] = updated_vaults


def _apply_vault_to_template(
    client: SemaphoreClient,
    project_id: int,
    template: dict[str, Any],
    vault: VaultInput,
    keys: dict[int, dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    """Create a vault credential if needed and attach/update the template vault."""

    key_id, created_credential = _resolve_vault_key(
        client, project_id, template, vault, keys
    )
    stored_name, label = _normalise_vault_name(vault.name)
    updated_vaults = [dict(item) for item in (template.get("vaults") or [])]
    new_entry: dict[str, Any] = {
        "name": stored_name,
        "type": "password",
        "vault_key_id": key_id,
        "script": None,
    }
    existing_index = next(
        (
            index
            for index, item in enumerate(updated_vaults)
            if _vault_label(item) == label
        ),
        None,
    )
    if existing_index is not None:
        existing = updated_vaults[existing_index]
        if existing.get("id") is not None:
            new_entry["id"] = existing["id"]
        updated_vaults[existing_index] = new_entry
    else:
        updated_vaults.append(new_entry)

    _save_template_vaults(
        client, project_id, template, updated_vaults, created_credential
    )
    return _public_vaults(updated_vaults, keys), created_credential


def _vault_signature(vaults: list[dict[str, Any]]) -> list[tuple[Any, ...]]:
    return [
        (
            _vault_label(item),
            item.get("type") or "password",
            item.get("vault_key_id"),
            item.get("script"),
        )
        for item in vaults
    ]


def _upsert_vault_entry(
    vaults: list[dict[str, Any]],
    entry: dict[str, Any],
    label: str,
    fallback: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    updated = [dict(item) for item in vaults]
    existing_index = next(
        (
            index
            for index, item in enumerate(updated)
            if _vault_label(item) == label
        ),
        None,
    )
    if existing_index is not None:
        existing = updated[existing_index]
        if existing.get("id") is not None:
            entry["id"] = existing["id"]
        updated[existing_index] = entry
    else:
        if fallback is not None and fallback.get("id") is not None:
            entry["id"] = fallback["id"]
        updated.append(entry)
    return updated


def _plan_run_vaults(
    client: SemaphoreClient,
    project_id: int,
    template: dict[str, Any],
    request: RunInput,
    keys: dict[int, dict[str, Any]],
) -> dict[str, Any]:
    """Build the task's active vault set and the template's saved vault catalog.

    Vaults are opt-in for a run: an omitted or empty ``selected_vaults`` starts
    with no existing template vaults. A new/updated ``vault`` in the request is
    always included in the task's active set and is also saved to the catalog.
    """

    original_vaults = [dict(item) for item in (template.get("vaults") or [])]
    available: dict[str, dict[str, Any]] = {}
    for item in original_vaults:
        available[_vault_label(item)] = item

    new_label: str | None = None
    if request.vault is not None:
        _, new_label = _normalise_vault_name(request.vault.name)

    selected_labels: set[str] = set()
    for raw in request.selected_vaults or []:
        label = str(raw or "default").strip().lower() or "default"
        if label not in available and label != new_label:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Vault '{label}' is not attached to this template. "
                    "Refresh the page and choose an available vault."
                ),
            )
        selected_labels.add(label)

    active_vaults = [
        dict(item)
        for item in original_vaults
        if _vault_label(item) in selected_labels
    ]
    catalog_vaults = [dict(item) for item in original_vaults]
    created_credential: dict[str, Any] | None = None

    if request.vault is not None:
        key_id, created_credential = _resolve_vault_key(
            client, project_id, template, request.vault, keys
        )
        assert key_id is not None
        stored_name, label = _normalise_vault_name(request.vault.name)
        entry = {
            "name": stored_name,
            "type": "password",
            "vault_key_id": key_id,
            "script": None,
        }
        original = available.get(label)
        catalog_vaults = _upsert_vault_entry(
            catalog_vaults, dict(entry), label, original
        )
        active_vaults = _upsert_vault_entry(
            active_vaults, dict(entry), label, original
        )

    return {
        "original": original_vaults,
        "active": active_vaults,
        "catalog": catalog_vaults,
        "created_credential": created_credential,
    }


def _build_inventory_payload(
    project_id: int,
    template: dict[str, Any],
    request: RunInput,
    base_inventory: dict[str, Any] | None,
    key_id: int | None,
    become_key_id: int | None,
    stamp: str,
) -> dict[str, Any]:
    """Build the inventory copy used when servers, login or sudo are overridden."""

    inventory_input = request.inventory
    template_name = template.get("name", "task")

    if inventory_input.mode == "custom":
        text = inventory_input.text
        if not text.strip():
            raise HTTPException(
                status_code=400,
                detail="Custom inventory content is empty.",
            )
        inventory_type = "static-yaml" if inventory_input.format == "yaml" else "static"
        suggested_name = f"UI: {template_name} (custom, {stamp})"
    else:
        if base_inventory is None:
            raise HTTPException(
                status_code=400,
                detail=(
                    "No base inventory is available to copy. "
                    "Choose an existing inventory or enter a custom server list."
                ),
            )
        if base_inventory.get("type") not in ("static", "static-yaml"):
            raise HTTPException(
                status_code=400,
                detail=(
                    "Only static inventories can be copied when overriding the login "
                    "or sudo credential. Keep this inventory's saved credentials, "
                    "or use a custom server list."
                ),
            )
        text = base_inventory.get("inventory") or ""
        inventory_type = base_inventory.get("type")
        suggested_name = f"UI: {template_name} ({stamp})"

    payload: dict[str, Any] = {
        "project_id": project_id,
        "name": (inventory_input.name.strip() or suggested_name)[:200],
        "type": inventory_type,
        "inventory": text,
        "ssh_key_id": key_id,
    }
    # Omit become_key_id when the user selected "no sudo password" so the copy
    # does not inherit a sudo credential from the base inventory.
    if become_key_id is not None:
        payload["become_key_id"] = become_key_id

    return payload


@app.post("/api/runs")
def create_run(request: RunInput) -> dict[str, Any]:
    client = get_client()
    project = client.get_project(request.project_id)
    project_id = project["id"]
    template = _find_template(client, project_id, request.template_id)
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    task_params = template.get("task_params") or {}
    allow_override_limit = bool(task_params.get("allow_override_limit"))
    allow_debug = bool(task_params.get("allow_debug"))
    template_limit = _limit_list(task_params.get("limit"))

    limit_items = [str(item).strip() for item in request.options.limit if str(item).strip()]
    debug_level = int(request.options.debug_level)

    if limit_items and not allow_override_limit:
        raise HTTPException(
            status_code=400,
            detail=(
                "This template does not allow overriding the host limit. "
                "Enable 'Allow override limit' on the template in Semaphore."
            ),
        )
    if debug_level < 0 or debug_level > 6:
        raise HTTPException(
            status_code=400,
            detail="Debug verbosity must be between 0 (off) and 6 (-vvvvvv).",
        )
    if debug_level > 0 and not allow_debug:
        raise HTTPException(
            status_code=400,
            detail=(
                "This template does not allow debug output. "
                "Enable 'Allow debug' on the template in Semaphore."
            ),
        )

    template_inventory_id = template.get("inventory_id")
    template_inventory = None
    if template_inventory_id:
        try:
            template_inventory = client.get_inventory(project_id, template_inventory_id)
        except SemaphoreError:
            template_inventory = None

    inventory_mode = request.inventory.mode
    selected_inventory = None
    if inventory_mode == "existing":
        if request.inventory.inventory_id is None:
            raise HTTPException(
                status_code=400,
                detail=(
                    "Choose an existing inventory, or switch back to the template's servers."
                ),
            )
        try:
            selected_inventory = client.get_inventory(
                project_id, request.inventory.inventory_id
            )
        except SemaphoreError as exc:
            raise HTTPException(
                status_code=400,
                detail=(
                    "The selected inventory was not found in this project. "
                    "Refresh the page and choose another inventory."
                ),
            ) from exc
        base_inventory = selected_inventory
    elif inventory_mode == "template":
        if not template_inventory_id:
            raise HTTPException(
                status_code=400,
                detail=(
                    "The selected template has no inventory. "
                    "Choose an existing inventory or enter a custom server list."
                ),
            )
        if template_inventory is None:
            raise HTTPException(
                status_code=400,
                detail=(
                    "The template inventory no longer exists. "
                    "Choose an existing inventory or enter a custom server list."
                ),
            )
        base_inventory = template_inventory
    else:
        # A custom list still inherits the template inventory's saved login and
        # sudo credential when the user leaves those selectors on their defaults.
        base_inventory = template_inventory

    keys = {key["id"]: key for key in client.list_keys(project_id)}
    _validate_vault_input(template, request.vault, keys)
    _validate_selected_vaults(template, request.selected_vaults, request.vault)

    inherited_key_id = base_inventory.get("ssh_key_id") if base_inventory else None
    key_id, key_label = _resolve_credential(
        client, project_id, request.credentials, inherited_key_id, keys
    )

    inherited_become_key_id = (
        base_inventory.get("become_key_id") if base_inventory else None
    )
    become_key_id, sudo_label = _resolve_sudo(
        client, project_id, request.sudo, inherited_become_key_id, keys
    )

    credential_override = request.credentials.mode != "inventory"
    sudo_override = request.sudo.mode != "inventory"
    needs_inventory_copy = (
        inventory_mode == "custom" or credential_override or sudo_override
    )
    allow_override = bool(task_params.get("allow_override_inventory"))

    inventory_id = None
    inventory_name = base_inventory.get("name") if base_inventory else None

    if not needs_inventory_copy:
        if inventory_mode == "existing":
            assert selected_inventory is not None
            selected_id = selected_inventory["id"]
            if selected_id != template_inventory_id:
                if not allow_override:
                    raise HTTPException(
                        status_code=400,
                        detail=(
                            "This template does not allow choosing a different inventory. "
                            "Enable 'Allow override inventory' on the template in Semaphore, "
                            "or keep the template's own servers."
                        ),
                    )
                # Reuse the existing inventory directly, without creating a copy.
                inventory_id = selected_id
            inventory_name = selected_inventory.get("name")
        # Template mode with no overrides uses the template inventory directly.
    else:
        if not allow_override:
            raise HTTPException(
                status_code=400,
                detail=(
                    "This template does not allow overriding its inventory, login or "
                    "sudo credential at run time. Enable 'Allow override inventory' "
                    "on the template in Semaphore, or keep the template's saved defaults."
                ),
            )
        payload = _build_inventory_payload(
            project_id,
            template,
            request,
            base_inventory,
            key_id,
            become_key_id,
            stamp,
        )
        inventory = client.create_inventory(project_id, payload)
        inventory_id = inventory["id"]
        inventory_name = inventory.get("name")

    run_params: dict[str, Any] = {}
    if limit_items:
        run_params["limit"] = limit_items
    if debug_level > 0:
        run_params["debug"] = True
        run_params["debug_level"] = debug_level

    vault_plan = _plan_run_vaults(client, project_id, template, request, keys)
    active_vaults = vault_plan["active"]
    catalog_vaults = vault_plan["catalog"]
    original_vaults = vault_plan["original"]
    created_vault_credential = vault_plan["created_credential"]

    task_payload: dict[str, Any] = {"template_id": template["id"]}
    if inventory_id is not None:
        task_payload["inventory_id"] = inventory_id
    if run_params:
        task_payload["params"] = run_params

    with _vault_write_lock:
        active_written = False
        if _vault_signature(active_vaults) != _vault_signature(original_vaults):
            payload = dict(template)
            payload["vaults"] = _vaults_for_update(active_vaults)
            try:
                client.update_template(project_id, template["id"], payload)
            except Exception:
                if created_vault_credential is not None:
                    try:
                        client.delete_key(project_id, created_vault_credential["id"])
                    except Exception:
                        pass
                raise
            active_written = True
            template["vaults"] = active_vaults

        try:
            task = client.create_task(project_id, task_payload)
        finally:
            if active_written and _vault_signature(catalog_vaults) != _vault_signature(
                active_vaults
            ):
                restore_payload = dict(template)
                restore_payload["vaults"] = _vaults_for_update(catalog_vaults)
                try:
                    client.update_template(project_id, template["id"], restore_payload)
                    template["vaults"] = catalog_vaults
                except Exception as exc:
                    logger.warning(
                        "Could not restore vault catalog for template %s: %s",
                        template["id"],
                        exc,
                    )

    public_vaults = _public_vaults(active_vaults, keys)
    public_template_vaults = _public_vaults(catalog_vaults, keys)
    effective_limit = limit_items if limit_items else template_limit
    return {
        "task_id": task["id"],
        "status": task.get("status"),
        "project": {"id": project_id, "name": project["name"]},
        "template": {"id": template["id"], "name": template.get("name")},
        "inventory_id": inventory_id,
        "inventory_name": inventory_name,
        "credential": key_label,
        "sudo": sudo_label,
        "vaults": public_vaults,
        "template_vaults": public_template_vaults,
        "created_vault_credential": created_vault_credential,
        "options": {
            "limit": effective_limit,
            "debug_level": debug_level if allow_debug else 0,
        },
    }


def _resolve_vault_file_path(value: str) -> tuple[str, Path]:
    raw = value.strip().replace("\\", "/")
    if not raw:
        raise HTTPException(
            status_code=400,
            detail=(
                "Enter a file path relative to the repository "
                "(for example vault-demo-secrets.yml)."
            ),
        )
    relative = Path(raw)
    if relative.is_absolute() or ".." in relative.parts:
        raise HTTPException(
            status_code=400,
            detail="Vault file path must be relative to the repository and cannot contain '..'.",
        )
    if relative.suffix.lower() not in {".yml", ".yaml", ".vault"}:
        raise HTTPException(
            status_code=400,
            detail="Vault file path must end in .yml, .yaml or .vault.",
        )
    target = (ANSIBLE_REPO_DIR / relative).resolve()
    try:
        target.relative_to(ANSIBLE_REPO_DIR)
    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail="Vault file path must stay inside the configured repository directory.",
        ) from exc
    return target.relative_to(ANSIBLE_REPO_DIR).as_posix(), target


def _normalise_file_vault_id(value: str) -> tuple[str | None, str]:
    label = value.strip().lower() or "default"
    if label == "default":
        return None, "default"
    if not VAULT_ID_RE.match(label):
        raise HTTPException(
            status_code=400,
            detail=(
                "Vault ID can contain only letters, numbers, dots, "
                "underscores and hyphens."
            ),
        )
    return label, label


def _list_vault_files() -> list[dict[str, str]]:
    root = ANSIBLE_REPO_DIR
    if not root.is_dir():
        return []
    files: list[dict[str, str]] = []
    for path in root.rglob("*"):
        try:
            if not path.is_file():
                continue
            if path.suffix.lower() not in {".yml", ".yaml", ".vault"}:
                continue
            with path.open("rb") as handle:
                first_line = handle.readline(512)
        except OSError:
            continue
        if not first_line.startswith(b"$ANSIBLE_VAULT"):
            continue
        try:
            relative = path.resolve().relative_to(root).as_posix()
        except ValueError:
            continue
        files.append(
            {
                "path": relative,
                "vault_id": vault_id_from_header(first_line),
            }
        )
    files.sort(key=lambda item: item["path"].lower())
    return files


@app.get("/api/vault-files")
def list_vault_files() -> dict[str, Any]:
    return {"files": _list_vault_files()}


@app.post("/api/vault-files/read")
def read_vault_file(request: VaultFileReadInput) -> dict[str, Any]:
    relative, target = _resolve_vault_file_path(request.path)
    if not target.is_file():
        raise HTTPException(
            status_code=404,
            detail=f"Vault file '{relative}' was not found in the repository.",
        )
    try:
        raw = target.read_bytes()
    except OSError as exc:
        raise HTTPException(
            status_code=400, detail=f"Could not read {relative}: {exc}"
        ) from exc
    if not is_vault_data(raw):
        raise HTTPException(
            status_code=400,
            detail=f"{relative} is not an Ansible Vault encrypted file.",
        )
    if not request.password:
        raise HTTPException(
            status_code=400,
            detail="A vault password is required to decrypt the file.",
        )
    try:
        content = decrypt_vault_text(raw, request.password)
    except VaultError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "path": relative,
        "vault_id": vault_id_from_header(raw),
        "content": content,
    }


@app.post("/api/vault-files/write")
def write_vault_file(request: VaultFileWriteInput) -> dict[str, Any]:
    relative, target = _resolve_vault_file_path(request.path)
    stored_vault_id, vault_id_label = _normalise_file_vault_id(request.vault_id)
    if not request.password:
        raise HTTPException(
            status_code=400,
            detail="A vault password is required to encrypt the file.",
        )
    if not request.content.strip():
        raise HTTPException(
            status_code=400,
            detail="Vault file content is empty.",
        )
    if len(request.content.encode("utf-8")) > 1_000_000:
        raise HTTPException(
            status_code=400,
            detail="Vault file content is too large (limit 1 MB).",
        )

    exists = target.exists()
    if exists:
        if not target.is_file():
            raise HTTPException(
                status_code=400, detail=f"Path '{relative}' is not a file."
            )
        try:
            existing_plain = target.read_bytes()
        except OSError as exc:
            raise HTTPException(
                status_code=400, detail=f"Could not read {relative}: {exc}"
            ) from exc
        if not is_vault_data(existing_plain):
            raise HTTPException(
                status_code=400,
                detail=(
                    f"A non-vault file already exists at '{relative}'. "
                    "Choose another path."
                ),
            )
        if not request.overwrite:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"Vault file '{relative}' already exists. Select it from the "
                    "list to edit, or choose a new path."
                ),
            )
    elif request.overwrite:
        raise HTTPException(
            status_code=404,
            detail=(
                f"Vault file '{relative}' no longer exists. Refresh the file "
                "list or create it as a new file."
            ),
        )

    try:
        encrypted = encrypt_vault_text(
            request.content, request.password, stored_vault_id
        )
    except VaultError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, temp_name = tempfile.mkstemp(
            dir=str(target.parent), prefix=".vault-", suffix=".tmp"
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(encrypted)
            os.replace(temp_name, target)
        except Exception:
            try:
                if os.path.exists(temp_name):
                    os.unlink(temp_name)
            except OSError:
                pass
            raise
    except OSError as exc:
        raise HTTPException(
            status_code=400, detail=f"Could not write {relative}: {exc}"
        ) from exc

    return {
        "path": relative,
        "vault_id": vault_id_label,
        "files": _list_vault_files(),
    }


@app.post("/api/vaults")
def create_vault(request: VaultCreateInput) -> dict[str, Any]:
    client = get_client()
    project = client.get_project(request.project_id)
    project_id = project["id"]
    template = _find_template(client, project_id, request.template_id)
    keys = {key["id"]: key for key in client.list_keys(project_id)}
    public_vaults, created_vault_credential = _apply_vault_to_template(
        client, project_id, template, request.vault, keys
    )
    return {
        "project": {"id": project_id, "name": project["name"]},
        "template": {"id": template["id"], "name": template.get("name")},
        "vaults": public_vaults,
        "created_vault_credential": created_vault_credential,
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
