#!/usr/bin/env python3
"""One-shot setup for the local Semaphore UI + web UI demo.

Steps:
  1. create .env (with a random access-key encryption key),
  2. generate a demo SSH key pair,
  3. start Semaphore UI and the SSH target with Docker Compose,
  4. create a virtualenv and install the web UI dependencies,
  5. seed the project/template/inventory/credentials via the Semaphore API.
"""

from __future__ import annotations

import argparse
import base64
import os
import secrets
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENV_FILE = ROOT / ".env"
ENV_EXAMPLE = ROOT / ".env.example"
STATE_DIR = ROOT / ".state"
AUDIT_OUTPUT_DIR = ROOT / "audit-output"
VENV_DIR = ROOT / ".venv"
RUNTIME = os.getenv("CONTAINER_RUNTIME", "docker")


def run(command: list[str], *, capture: bool = False) -> subprocess.CompletedProcess:
    print("+ " + " ".join(command))
    return subprocess.run(
        command,
        cwd=ROOT,
        check=True,
        text=True,
        capture_output=capture,
    )


def compose(*args: str, capture: bool = False) -> subprocess.CompletedProcess:
    return run([RUNTIME, "compose", *args], capture=capture)


def parse_env() -> dict[str, str]:
    values: dict[str, str] = {}
    if not ENV_FILE.exists():
        return values
    for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def env_value(values: dict[str, str], key: str, fallback: str) -> str:
    return os.getenv(key) or values.get(key) or fallback


def ensure_env_file() -> dict[str, str]:
    if not ENV_FILE.exists():
        if not ENV_EXAMPLE.exists():
            raise RuntimeError(f"{ENV_EXAMPLE} is missing.")
        shutil.copyfile(ENV_EXAMPLE, ENV_FILE)
        print(f"Created {ENV_FILE.name} from .env.example")

    values = parse_env()
    if not values.get("SEMAPHORE_ACCESS_KEY_ENCRYPTION"):
        encryption = base64.b64encode(secrets.token_bytes(32)).decode()
        lines = ENV_FILE.read_text(encoding="utf-8").splitlines()
        replaced = False
        for index, line in enumerate(lines):
            if line.strip().startswith("SEMAPHORE_ACCESS_KEY_ENCRYPTION="):
                lines[index] = f"SEMAPHORE_ACCESS_KEY_ENCRYPTION={encryption}"
                replaced = True
                break
        if not replaced:
            lines.append(f"SEMAPHORE_ACCESS_KEY_ENCRYPTION={encryption}")
        ENV_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print("Generated SEMAPHORE_ACCESS_KEY_ENCRYPTION in .env")
        values = parse_env()

    return values


def ensure_ssh_key() -> None:
    if not shutil.which("ssh-keygen"):
        raise RuntimeError(
            "ssh-keygen was not found. Install the OpenSSH client, then re-run setup."
        )

    STATE_DIR.mkdir(parents=True, exist_ok=True)
    private_key = STATE_DIR / "demo_key"
    public_key = STATE_DIR / "demo_key.pub"

    if not private_key.exists():
        run(
            [
                "ssh-keygen",
                "-q",
                "-t",
                "ed25519",
                "-N",
                "",
                "-C",
                "semaphore-webui-demo",
                "-f",
                str(private_key),
            ]
        )
        print(f"Generated demo SSH key at {private_key}")

    if not public_key.exists():
        result = run(["ssh-keygen", "-y", "-f", str(private_key)], capture=True)
        public_key.write_text(result.stdout, encoding="utf-8")


def ensure_docker_running() -> None:
    try:
        run([RUNTIME, "info"], capture=True)
    except (subprocess.CalledProcessError, FileNotFoundError) as exc:
        raise RuntimeError(
            f"{RUNTIME} is not running or not installed. Start Docker Desktop "
            "(or set CONTAINER_RUNTIME=podman) and re-run setup."
        ) from exc


def wait_for_semaphore(url: str, timeout: int = 240) -> None:
    deadline = time.time() + timeout
    print(f"Waiting for Semaphore at {url} ...")
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"{url}/api/ping", timeout=3) as response:
                if response.status == 200:
                    print("Semaphore is up.")
                    return
        except (urllib.error.URLError, ConnectionError, TimeoutError):
            pass
        time.sleep(2)

    compose("logs", "--tail", "80", "semaphore")
    raise RuntimeError(
        "Semaphore did not become ready in time. Check 'docker compose logs semaphore'."
    )


def venv_python() -> Path:
    if os.name == "nt":
        return VENV_DIR / "Scripts" / "python.exe"
    return VENV_DIR / "bin" / "python"


def ensure_python_env() -> Path:
    python = venv_python()
    if not python.exists():
        run([sys.executable, "-m", "venv", str(VENV_DIR)])
        print(f"Created virtualenv at {VENV_DIR}")

    run([str(python), "-m", "pip", "install", "--disable-pip-version-check", "-r", "app/requirements.txt"])
    return python


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--reset",
        action="store_true",
        help="remove the Semaphore volume and demo SSH keys, then rebuild from scratch",
    )
    parser.add_argument(
        "--skip-seed",
        action="store_true",
        help="start the containers and Python env but do not seed demo content",
    )
    args = parser.parse_args()

    ensure_docker_running()

    values = ensure_env_file()
    semaphore_url = env_value(values, "SEMAPHORE_URL", "http://127.0.0.1:13000").rstrip("/")
    semaphore_port = env_value(values, "SEMAPHORE_PORT", "13000")
    ssh_port = env_value(values, "SSH_TARGET_PORT", "2222")
    test_vm_port = env_value(values, "TEST_VM_PORT", "2223")
    admin_user = env_value(values, "SEMAPHORE_USERNAME", "admin")
    admin_password = env_value(values, "SEMAPHORE_ADMIN_PASSWORD", "semaphore")
    ssh_password = env_value(values, "SSH_TARGET_PASSWORD", "semaphore")
    test_vm_password = env_value(values, "TEST_VM_PASSWORD", "semaphore")
    project_name = env_value(values, "SEMAPHORE_PROJECT", "Demo Project")
    sandbox_project = env_value(values, "SEMAPHORE_SANDBOX_PROJECT", "Sandbox Project")

    if args.reset:
        print("Resetting the demo stack and Semaphore database ...")
        compose("down", "-v", "--remove-orphans")
        shutil.rmtree(STATE_DIR, ignore_errors=True)

    ensure_ssh_key()
    AUDIT_OUTPUT_DIR.mkdir(exist_ok=True)

    print("Building and starting containers ...")
    compose("up", "-d", "--build")

    wait_for_semaphore(semaphore_url)

    python = ensure_python_env()

    if not args.skip_seed:
        print("Seeding demo project through the Semaphore API ...")
        run([str(python), "scripts/bootstrap_semaphore.py"])
    else:
        print("Skipping demo seed (--skip-seed).")

    if os.name == "nt":
        ui_command = r".\scripts\run.ps1"
        smoke_command = r".venv\Scripts\python.exe scripts\smoke_test.py"
    else:
        ui_command = "./scripts/run.sh"
        smoke_command = ".venv/bin/python scripts/smoke_test.py"

    print(
        "\n"
        "============================================================\n"
        " Demo environment is ready\n"
        "============================================================\n"
        f" Semaphore UI   : {semaphore_url}\n"
        f" Semaphore login: {admin_user} / {admin_password}\n"
        f" Semaphore port : {semaphore_port} (localhost only)\n"
        f" Demo SSH target: localhost:{ssh_port}  user ansible / {ssh_password}\n"
        f" Test VM        : localhost:{test_vm_port}  user ansible / {test_vm_password}\n"
        f" Demo projects  : {project_name}\n"
        f"                  {sandbox_project} (local template only)\n"
        f" Demo templates : Demo: Connectivity check (SSH)\n"
        f"                  Demo: Local check (no credentials)\n"
        f"                  Test VM: My playbook (edit ansible/my-playbook.yml)\n"
        f" Demo SSH key   : {STATE_DIR / 'demo_key'}\n"
        "\n"
        " Start the Python web UI:\n"
        f"   {ui_command}\n"
        " Then open http://127.0.0.1:8000\n"
        "\n"
        " Optional end-to-end check (with the web UI running):\n"
        f"   {smoke_command}\n"
        "============================================================\n"
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except subprocess.CalledProcessError as exc:
        print(f"\nCommand failed with exit code {exc.returncode}: {exc.cmd}", file=sys.stderr)
        raise SystemExit(exc.returncode)
    except RuntimeError as exc:
        print(f"\nERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
