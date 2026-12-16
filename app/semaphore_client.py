"""Small typed wrapper around the Semaphore UI REST API."""

from __future__ import annotations

import threading
from typing import Any

import httpx


class SemaphoreError(RuntimeError):
    """An error returned by, or while contacting, Semaphore."""

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class SemaphoreClient:
    def __init__(
        self,
        base_url: str,
        username: str,
        password: str,
        api_token: str = "",
        project_name: str = "Demo Project",
        verify_ssl: bool = True,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.username = username
        self.password = password
        self.api_token = api_token
        self.project_name = project_name

        headers = {"Accept": "application/json"}
        if api_token:
            headers["Authorization"] = f"Bearer {api_token}"

        self._http = httpx.Client(
            base_url=self.base_url,
            headers=headers,
            timeout=httpx.Timeout(60.0, connect=10.0),
            follow_redirects=True,
            verify=verify_ssl,
        )
        self._login_lock = threading.Lock()
        self._logged_in = bool(api_token)

    def close(self) -> None:
        self._http.close()

    # ------------------------------------------------------------------ auth

    def login(self, force: bool = False) -> None:
        if self.api_token:
            return
        with self._login_lock:
            if self._logged_in and not force:
                return
            try:
                response = self._http.post(
                    "/api/auth/login",
                    json={"auth": self.username, "password": self.password},
                )
            except httpx.RequestError as exc:
                raise SemaphoreError(
                    f"Cannot reach Semaphore at {self.base_url}. "
                    f"Is the Docker stack running? ({exc})"
                ) from exc

            if response.status_code not in (200, 204):
                raise SemaphoreError(
                    "Semaphore login failed. Check SEMAPHORE_USERNAME and "
                    f"SEMAPHORE_ADMIN_PASSWORD (HTTP {response.status_code}).",
                    response.status_code,
                )
            self._logged_in = True

    # --------------------------------------------------------------- request

    def _send(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        try:
            return self._http.request(method, path, **kwargs)
        except httpx.RequestError as exc:
            raise SemaphoreError(
                f"Cannot reach Semaphore at {self.base_url}. "
                f"Is the Docker stack running? ({exc})"
            ) from exc

    @staticmethod
    def _error_message(response: httpx.Response) -> str:
        try:
            data = response.json()
        except ValueError:
            return response.text.strip() or response.reason_phrase
        if isinstance(data, dict):
            return str(data.get("error") or data.get("message") or data)
        return str(data)

    def request(self, method: str, path: str, **kwargs: Any) -> Any:
        self.login()

        response = self._send(method, path, **kwargs)

        # Sessions expire; log in again once and replay the request.
        if response.status_code == 401 and not self.api_token:
            self.login(force=True)
            response = self._send(method, path, **kwargs)

        if response.status_code >= 400:
            raise SemaphoreError(
                f"Semaphore API returned HTTP {response.status_code}: "
                f"{self._error_message(response)}",
                response.status_code,
            )

        if response.status_code == 204 or not response.content:
            return None

        try:
            return response.json()
        except ValueError:
            return response.text

    def get(self, path: str, **kwargs: Any) -> Any:
        return self.request("GET", path, **kwargs)

    def post(self, path: str, payload: dict[str, Any] | None = None) -> Any:
        return self.request("POST", path, json=payload or {})

    def put(self, path: str, payload: dict[str, Any]) -> Any:
        return self.request("PUT", path, json=payload)

    def delete(self, path: str) -> Any:
        return self.request("DELETE", path)

    # --------------------------------------------------------------- project

    def list_projects(self) -> list[dict[str, Any]]:
        return self.get("/api/projects") or []

    def get_project(self, project_id: int | None = None) -> dict[str, Any]:
        projects = self.list_projects()

        if project_id is not None:
            project = next(
                (item for item in projects if item.get("id") == project_id),
                None,
            )
            if project is None:
                raise SemaphoreError(
                    f"Semaphore project #{project_id} was not found.", 404
                )
            return project

        if self.project_name.isdigit():
            project = next(
                (item for item in projects if item.get("id") == int(self.project_name)),
                None,
            )
        else:
            project = next(
                (item for item in projects if item.get("name") == self.project_name),
                None,
            )

        if project is None:
            if not projects:
                raise SemaphoreError(
                    "No Semaphore projects were found. "
                    "Run scripts/bootstrap_semaphore.py to create the demo content."
                )
            # The configured default project was deleted or renamed. The UI has
            # a project picker, so start on the first project instead of failing.
            project = projects[0]

        return project

    @staticmethod
    def project_path(project_id: int, suffix: str = "") -> str:
        return f"/api/project/{project_id}{suffix}"

    # ------------------------------------------------------------- resources

    def list_templates(self, project_id: int) -> list[dict[str, Any]]:
        return self.get(self.project_path(project_id, "/templates")) or []

    def get_template(self, project_id: int, template_id: int) -> dict[str, Any]:
        return self.get(
            self.project_path(project_id, f"/templates/{template_id}")
        )

    def update_template(
        self, project_id: int, template_id: int, payload: dict[str, Any]
    ) -> Any:
        return self.put(
            self.project_path(project_id, f"/templates/{template_id}"), payload
        )

    def list_inventories(self, project_id: int) -> list[dict[str, Any]]:
        return self.get(self.project_path(project_id, "/inventory")) or []

    def get_inventory(self, project_id: int, inventory_id: int) -> dict[str, Any]:
        return self.get(self.project_path(project_id, f"/inventory/{inventory_id}"))

    def create_inventory(
        self, project_id: int, payload: dict[str, Any]
    ) -> dict[str, Any]:
        return self.post(self.project_path(project_id, "/inventory"), payload)

    def list_keys(self, project_id: int) -> list[dict[str, Any]]:
        return self.get(self.project_path(project_id, "/keys")) or []

    def create_key(self, project_id: int, payload: dict[str, Any]) -> dict[str, Any]:
        return self.post(self.project_path(project_id, "/keys"), payload)

    def delete_key(self, project_id: int, key_id: int) -> Any:
        return self.delete(self.project_path(project_id, f"/keys/{key_id}"))

    def list_repositories(self, project_id: int) -> list[dict[str, Any]]:
        return self.get(self.project_path(project_id, "/repositories")) or []

    # ----------------------------------------------------------------- tasks

    def create_task(self, project_id: int, payload: dict[str, Any]) -> dict[str, Any]:
        return self.post(self.project_path(project_id, "/tasks"), payload)

    def get_task(self, project_id: int, task_id: int) -> dict[str, Any]:
        return self.get(self.project_path(project_id, f"/tasks/{task_id}"))

    def get_task_output(self, project_id: int, task_id: int) -> list[dict[str, Any]]:
        return self.get(self.project_path(project_id, f"/tasks/{task_id}/output")) or []

    def stop_task(self, project_id: int, task_id: int) -> Any:
        return self.post(self.project_path(project_id, f"/tasks/{task_id}/stop"))
