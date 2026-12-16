"""FastAPI backend that drives Semaphore UI task templates for the demo UI."""

from __future__ import annotations

import os
import secrets
import threading
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .semaphore_client import SemaphoreClient, SemaphoreError

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")

SEMAPHORE_URL = os.getenv("SEMAPHORE_URL", "http://127.0.0.1:13000").rstrip("/")
SEMAPHORE_PROJECT = os.getenv("SEMAPHORE_PROJECT", "Demo Project")
SEMAPHORE_VERIFY_SSL = os.getenv("SEMAPHORE_VERIFY_SSL", "1").strip().lower() not in {
    "0",
    "false",
    "no",
}
SESSION_COOKIE = "semaphore_runner_session"
SESSION_TTL_SECONDS = int(os.getenv("UI_SESSION_TTL_SECONDS", str(12 * 3600)))
SESSION_COOKIE_SECURE = os.getenv("UI_COOKIE_SECURE", "0").strip().lower() in {
    "1",
    "true",
    "yes",
}
STATIC_DIR = Path(__file__).parent / "static"

FINISHED_STATUSES = {"success", "error", "stopped", "rejected"}

app = FastAPI(
    title="Semaphore Runner",
    description="A small web UI around the Semaphore UI task API.",
)


@dataclass
class UserSession:
    username: str
    user: dict[str, Any]
    client: SemaphoreClient
    expires_at: float


_sessions: dict[str, UserSession] = {}
_sessions_lock = threading.Lock()


def _public_user(user: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": user.get("id"),
        "username": user.get("username", ""),
        "name": user.get("name", ""),
        "admin": bool(user.get("admin")),
    }


def _close_sessions(sessions: list[UserSession]) -> None:
    for session in sessions:
        try:
            session.client.close()
        except Exception:
            pass


def _purge_expired_sessions_locked(now: float) -> None:
    expired = [
        token
        for token, session in _sessions.items()
        if session.expires_at <= now
    ]
    sessions = [
        _sessions.pop(token)
        for token in expired
        if token in _sessions
    ]
    _close_sessions(sessions)


def _get_session(request: Request) -> UserSession | None:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        return None
    now = time.time()
    with _sessions_lock:
        session = _sessions.get(token)
        if session is None:
            return None
        if session.expires_at <= now:
            expired = _sessions.pop(token, None)
            if expired is not None:
                _close_sessions([expired])
            return None
        session.expires_at = now + SESSION_TTL_SECONDS
        return session


def _require_client(request: Request) -> SemaphoreClient:
    session = _get_session(request)
    if session is None:
        raise HTTPException(
            status_code=401,
            detail="Sign in with your Semaphore account to continue.",
        )
    return session.client


class NewKeyInput(BaseModel):
    name: str = ""
    login: str = ""
    private_key: str = ""
    passphrase: str = ""


class NewPasswordInput(BaseModel):
    name: str = ""
    login: str = ""
    password: str = ""


class CredentialsInput(BaseModel):
    mode: Literal["inventory", "none", "existing", "new", "new_password"] = "inventory"
    key_id: int | None = None
    new_key: NewKeyInput | None = None
    new_password: NewPasswordInput | None = None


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


class RunInput(BaseModel):
    template_id: int
    project_id: int | None = None
    inventory: InventoryInput = Field(default_factory=InventoryInput)
    credentials: CredentialsInput = Field(default_factory=CredentialsInput)
    sudo: SudoInput = Field(default_factory=SudoInput)
    options: RunOptionsInput = Field(default_factory=RunOptionsInput)


class LoginInput(BaseModel):
    username: str
    password: str


def _limit_list(value: Any) -> list[str]:
    """Normalise Semaphore template task_params.limit to a list of strings."""

    if value is None:
        return []
    if isinstance(value, str):
        return [part.strip() for part in value.split(",") if part.strip()]
    if isinstance(value, (list, tuple)):
        return [str(item).strip() for item in value if str(item).strip()]
    return []


@app.exception_handler(SemaphoreError)
async def semaphore_error_handler(_request, exc: SemaphoreError) -> JSONResponse:
    message = str(exc)
    if exc.status_code is None:
        status = 502
    elif exc.status_code == 403:
        status = 403
        message = (
            "Permission denied by Semaphore. Your account's project role does "
            "not allow this action."
        )
    elif exc.status_code in (401, 404):
        status = exc.status_code
    elif 400 <= exc.status_code < 500:
        status = 400
    else:
        status = 502
    return JSONResponse(status_code=status, content={"detail": message})


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {"ok": True, "semaphore_url": SEMAPHORE_URL, "auth_required": True}


@app.post("/api/auth/login")
def auth_login(payload: LoginInput) -> JSONResponse:
    username = payload.username.strip()
    if not username or not payload.password:
        raise HTTPException(
            status_code=400,
            detail="Enter your Semaphore username and password.",
        )

    client = SemaphoreClient(
        base_url=SEMAPHORE_URL,
        username=username,
        password=payload.password,
        project_name=SEMAPHORE_PROJECT,
        verify_ssl=SEMAPHORE_VERIFY_SSL,
    )
    try:
        client.login()
        user_obj = client.request("GET", "/api/user")
    except SemaphoreError as exc:
        try:
            client.close()
        except Exception:
            pass
        if exc.status_code in (401, 403):
            raise HTTPException(
                status_code=401,
                detail="Invalid Semaphore username or password.",
            ) from exc
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    user = (
        _public_user(user_obj)
        if isinstance(user_obj, dict)
        else {"id": None, "username": username, "name": username, "admin": False}
    )
    user["username"] = user.get("username") or username
    token = secrets.token_urlsafe(32)
    now = time.time()
    with _sessions_lock:
        _purge_expired_sessions_locked(now)
        _sessions[token] = UserSession(
            username=username,
            user=user,
            client=client,
            expires_at=now + SESSION_TTL_SECONDS,
        )

    response = JSONResponse({"ok": True, "user": user})
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=SESSION_TTL_SECONDS,
        httponly=True,
        samesite="lax",
        secure=SESSION_COOKIE_SECURE,
        path="/",
    )
    return response


@app.post("/api/auth/logout")
def auth_logout(request: Request) -> JSONResponse:
    token = request.cookies.get(SESSION_COOKIE)
    session = None
    if token:
        with _sessions_lock:
            session = _sessions.pop(token, None)
    if session is not None:
        _close_sessions([session])
    response = JSONResponse({"ok": True})
    response.delete_cookie(SESSION_COOKIE, path="/")
    return response


@app.get("/api/auth/session")
def auth_session(request: Request) -> dict[str, Any]:
    session = _get_session(request)
    if session is None:
        return {"authenticated": False}
    return {
        "authenticated": True,
        "user": session.user,
        "semaphore_url": SEMAPHORE_URL,
    }


@app.get("/api/state")
def state(request: Request, project_id: int | None = None) -> dict[str, Any]:
    client = _require_client(request)
    projects = client.list_projects()
    project = client.get_project(project_id)
    pid = project["id"]
    templates = client.list_templates(pid)
    inventories = client.list_inventories(pid)
    keys = client.list_keys(pid)
    repositories = client.list_repositories(pid)

    permissions: dict[str, Any] = {
        "roles": [],
        "can_run_tasks": True,
        "can_update_project": True,
        "can_manage_resources": True,
        "can_manage_users": True,
    }
    try:
        role_info = client.request("GET", f"/api/project/{pid}/role") or {}
    except SemaphoreError:
        role_info = None
    if isinstance(role_info, dict):
        try:
            permission_mask = int(role_info.get("permissions") or 0)
        except (TypeError, ValueError):
            permission_mask = 0
        roles = role_info.get("roles") or []
        if not roles and role_info.get("role"):
            roles = [role_info.get("role")]
        permissions = {
            "roles": roles,
            "can_run_tasks": bool(permission_mask & 1),
            "can_update_project": bool(permission_mask & 2),
            "can_manage_resources": bool(permission_mask & 4),
            "can_manage_users": bool(permission_mask & 8),
        }

    public_templates = []
    for template in templates:
        last_task = template.get("last_task") or None
        task_params = template.get("task_params") or {}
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
                "allow_override_inventory": bool(
                    task_params.get("allow_override_inventory")
                ),
                "allow_override_limit": bool(
                    task_params.get("allow_override_limit")
                ),
                "allow_debug": bool(task_params.get("allow_debug")),
                "limit": _limit_list(task_params.get("limit")),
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
        "permissions": permissions,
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
    try:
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
    except SemaphoreError as exc:
        if exc.status_code == 403:
            raise HTTPException(
                status_code=403,
                detail=(
                    "Your Semaphore project role does not allow creating access "
                    "keys. Choose an existing credential, or ask a project "
                    "Manager/Owner for more access."
                ),
            ) from exc
        raise


def _new_password_key(
    client: SemaphoreClient, project_id: int, model: NewPasswordInput
) -> dict[str, Any]:
    login = model.login.strip()
    if not login:
        raise HTTPException(
            status_code=400,
            detail=(
                "A username is required when creating a new password credential."
            ),
        )
    if not model.password:
        raise HTTPException(
            status_code=400,
            detail="A password is required when creating a new password credential.",
        )

    name = model.name.strip() or (
        f"ui-password-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
    )
    try:
        return client.create_key(
            project_id,
            {
                "project_id": project_id,
                "name": name,
                "type": "login_password",
                "login_password": {
                    "login": login,
                    "password": model.password,
                },
            },
        )
    except SemaphoreError as exc:
        if exc.status_code == 403:
            raise HTTPException(
                status_code=403,
                detail=(
                    "Your Semaphore project role does not allow creating access "
                    "keys. Choose an existing credential, or ask a project "
                    "Manager/Owner for more access."
                ),
            ) from exc
        raise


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

    if credentials.mode == "new_password":
        if credentials.new_password is None:
            raise HTTPException(
                status_code=400,
                detail=(
                    "New password credentials were selected but no credential "
                    "details were supplied."
                ),
            )
        key = _new_password_key(client, project_id, credentials.new_password)
        return key["id"], f"{key.get('name')} (new password)"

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
    try:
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
    except SemaphoreError as exc:
        if exc.status_code == 403:
            raise HTTPException(
                status_code=403,
                detail=(
                    "Your Semaphore project role does not allow creating access "
                    "keys. Choose an existing credential, or ask a project "
                    "Manager/Owner for more access."
                ),
            ) from exc
        raise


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
def create_run(request: RunInput, http_request: Request) -> dict[str, Any]:
    client = _require_client(http_request)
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
        try:
            inventory = client.create_inventory(project_id, payload)
        except SemaphoreError as exc:
            if exc.status_code == 403:
                raise HTTPException(
                    status_code=403,
                    detail=(
                        "Your Semaphore project role does not allow creating "
                        "inventories. Keep the template's saved servers and "
                        "login/sudo, reuse an existing inventory without "
                        "overrides, or ask a project Manager/Owner for more access."
                    ),
                ) from exc
            raise
        inventory_id = inventory["id"]
        inventory_name = inventory.get("name")

    run_params: dict[str, Any] = {}
    if limit_items:
        run_params["limit"] = limit_items
    if debug_level > 0:
        run_params["debug"] = True
        run_params["debug_level"] = debug_level

    task_payload: dict[str, Any] = {"template_id": template["id"]}
    if inventory_id is not None:
        task_payload["inventory_id"] = inventory_id
    if run_params:
        task_payload["params"] = run_params

    try:
        task = client.create_task(project_id, task_payload)
    except SemaphoreError as exc:
        if exc.status_code == 403:
            raise HTTPException(
                status_code=403,
                detail=(
                    "Your Semaphore project role does not allow starting tasks in "
                    "this project. Ask a Semaphore project Manager/Owner to grant "
                    "Task Runner or higher access."
                ),
            ) from exc
        raise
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
        "options": {
            "limit": effective_limit,
            "debug_level": debug_level if allow_debug else 0,
        },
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
def get_run(
    task_id: int, http_request: Request, project_id: int | None = None
) -> dict[str, Any]:
    client = _require_client(http_request)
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
def stop_run(
    task_id: int, http_request: Request, project_id: int | None = None
) -> dict[str, Any]:
    client = _require_client(http_request)
    if project_id is None:
        project_id = client.get_project(None)["id"]
    client.stop_task(project_id, task_id)
    return {"ok": True}


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")
