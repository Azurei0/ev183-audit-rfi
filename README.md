# Semaphore Runner

A small Python web UI for **Semaphore UI** that shows how to drive Semaphore over its REST API.

It covers the full workflow requested:

- **sign in with a Semaphore account** and see/run only what that account's Semaphore project roles allow (no shared admin session),
- switch between **Semaphore projects** and list their task templates in a **dropdown**,
- reuse an **existing inventory** from the project (the template's inventory is preselected) or enter a **custom inventory** (INI or YAML),
- optionally use **custom managed-host credentials** — inherit the inventory key, use no credentials, pick an existing key, create a new SSH key, or create a new login/password credential from the browser,
- optionally choose a **sudo (become) credential** — inherit the inventory's sudo credential, use no sudo password, pick an existing password key, or create a new sudo password,
- optionally set an Ansible **host limit** and choose **debug verbosity** (`-v` to `-vvvvvv`) when the template allows those overrides,
- start a task and **poll its output** until it finishes,
- comes with a disposable **Docker Compose test environment**: Semaphore UI, two demo projects, demo Ansible templates (SSH and local/no-credentials), a small SSH target host, and an **Ubuntu 24.04 test VM** for your own playbooks.

| | |
|---|---|
| Web UI | Python 3, FastAPI, `httpx`, vanilla HTML/CSS/JS |
| Automation server | Semaphore UI `v2.20.23` |
| Demo target | Debian slim + OpenSSH + Python (Ansible over SSH) |
| Test VM | Ubuntu 24.04 + systemd + OpenSSH + sudo (Ansible over SSH) |
| Database | SQLite inside the Semaphore container |

## Architecture

```text
┌──────────────────────┐        REST API         ┌──────────────────────────┐
│  Browser             │  ─────────────────────► │  FastAPI app (host)      │
│  http://127.0.0.1:8000│                        │  app/main.py             │
│  templates/inventory │  ◄───────────────────── │  session held server-side│
│  credentials/output  │        JSON             └────────────┬─────────────┘
└──────────────────────┘                                      │ Semaphore REST API
                                                              │ (login cookie)
                                                   ┌──────────▼─────────────┐
                                                   │ Semaphore UI           │
                                                   │ http://127.0.0.1:13000 │
                                                   └──────────┬─────────────┘
                                                              │ Ansible over SSH
                                                   ┌──────────▼─────────────┐
                                                   │ ssh-target container   │
                                                   │ ansible@ssh-target:22  │
                                                   └────────────────────────┘
```

The browser never talks to Semaphore directly and never sees saved private keys. Each user signs in to the FastAPI app with their own Semaphore username/password. The app verifies the login with Semaphore, stores that user's Semaphore client/session server-side under an opaque HttpOnly session cookie, and uses that same user's permissions for state reads, resource creation, task starts and output polling. Semaphore project roles enforce what each user can see and do; there is no shared admin session in the web app.

## Quick start

Requirements:

- Docker Desktop / Docker Engine with Compose v2,
- Python 3.10+ (tested with 3.12),
- `ssh-keygen` on `PATH` (ships with Git for Windows).

Windows PowerShell:

```powershell
python .\scripts\setup.py
.\scripts\run.ps1
```

macOS / Linux:

```bash
python3 scripts/setup.py
./scripts/run.sh
```

Then open **http://127.0.0.1:8000** and sign in with a Semaphore account. For the local demo, use `admin` / `semaphore` (the demo admin seeded by Semaphore). Other users should be created in Semaphore and granted project roles there.

`setup.py` performs these steps:

1. creates `.env` from `.env.example` and generates a random `SEMAPHORE_ACCESS_KEY_ENCRYPTION` key,
2. generates a disposable SSH key pair in `.state/` (used by both the target and Semaphore),
3. starts `semaphore`, `ssh-target` and `test-vm` with `docker compose up -d --build`,
4. creates `.venv` and installs `app/requirements.txt`,
5. seeds the Semaphore projects via the API with `scripts/bootstrap_semaphore.py`.

The seed is idempotent: projects, credentials, repositories, inventories and templates are looked up by name before they are created.

### Demo addresses and logins

| Service | Address | Login |
|---|---|---|
| Python web UI | http://127.0.0.1:8000 | your Semaphore account (demo: `admin` / `semaphore`) |
| Semaphore UI | http://127.0.0.1:13000 | `admin` / `semaphore` |
| Demo SSH target | `localhost:2222` | `ansible` / `semaphore`, or key `.state/demo_key` |
| Test VM (Ubuntu 24.04) | `localhost:2223` | `ansible` / `semaphore`, or key `.state/demo_key` |

The demo seeds two Semaphore projects, so the project picker is immediately useful:

- `Demo Project` — SSH template against `ssh-target`, a local template, and the `Test VM: My playbook` template.
- `Sandbox Project` — local template only.

The **test VM** is a small Ubuntu 24.04 systemd container. It behaves like a lightweight VM for Ansible (SSH, Python, apt, services, passwordless sudo), but it is not a hypervisor VM.

These are demo-only credentials. The ports are bound to `127.0.0.1` and can be changed in `.env`. The default Semaphore port is `13000` instead of `3000` to avoid common local conflicts.

## Using an RPM/DEB/binary Semaphore installation

The Python web UI is independent of how Semaphore was installed. An RPM install
runs the same server and REST API as the Docker image, so only the connection
settings change.

Set these in `.env` on the machine running the Python UI:

```dotenv
SEMAPHORE_URL=https://semaphore.example.com
SEMAPHORE_PROJECT=Demo Project
# Set to 0 only for a self-signed HTTPS certificate
SEMAPHORE_VERIFY_SSL=1
# Optional web UI session settings
UI_SESSION_TTL_SECONDS=43200
UI_COOKIE_SECURE=0
```

Users sign in with their own Semaphore accounts; the web UI does not need a
shared admin password. `SEMAPHORE_USERNAME` and `SEMAPHORE_ADMIN_PASSWORD` in
`.env` are used only by the demo seeding/helper scripts (and by Semaphore's
initial admin setup), not by the web UI login.

To give someone different access, create a Semaphore user and assign project
roles in Semaphore (for example **Guest** for read-only project visibility or
**Task Runner** to run tasks). The web UI enforces no extra role layer: the
Semaphore API enforces the user's actual permissions, and actions the user is
not allowed to perform return a clear permission error. Browser sessions are
held in memory, so restarting the web UI signs everyone out.

Then start the UI normally with `scripts/run.ps1` or `scripts/run.sh`. It can run
on the Semaphore server or another machine that can reach the API.

For an existing installation, skip the Docker demo bootstrap. Create your
projects, repositories, inventories, keys and templates in Semaphore as usual;
the project and template dropdowns will read them through the API. The test-VM
and demo-project scripts are only for this repository's Docker sandbox.

### Minimum Semaphore version

The full workflow — including **custom inventories and custom managed-host
credentials** — requires task-level inventory override support:

| Semaphore feature | Version |
|---|---|
| Template `task_params` | v2.11+ |
| `allow_override_inventory` + task `inventory_id` override | **v2.13.0+** |

**Minimum supported version: Semaphore UI v2.13.0.**

The demo has been validated against **v2.20.23**. Use a current v2.20.x or newer
release for the best compatibility.

On versions before v2.13.0, basic template listing and runs using the
template's own inventory may work, but the UI's custom inventory/credential
features will not. Upgrade if you need those.

### Reverse proxy note

Expose Semaphore at the **root** of its hostname:

```text
https://semaphore.example.com/
```

A path prefix such as `https://example.com/semaphore/` is not supported by the
current client because it calls `/api/...` from the host root. Use a dedicated
hostname or a root-level reverse proxy.

## Test your own playbook on the test VM

The `test-vm` container is a disposable Ubuntu 24.04 machine with:

- SSH as user `ansible` (key `.state/demo_key` or password `semaphore`),
- passwordless `sudo`,
- Python 3 (required by Ansible),
- systemd, `apt`, `curl`, and common tools.

A seeded inventory called **Test VM** and a template called **Test VM: My playbook** are ready to use.

### Option 1: replace the sample playbook

1. Replace the contents of `ansible/my-playbook.yml` with your playbook. Keep `hosts: all` so the selected inventory controls the target.
2. In the web UI: **Demo Project** → **Test VM: My playbook** → **Run now**.
3. Edit the file and run again. Semaphore reads the local mount fresh on every run; no restart is needed.

The starting playbook shows facts, creates `/tmp/semaphore-playbook-test.txt`, checks sudo, and reports the systemd state.

### Option 2: create a separate playbook and template

Use this when you want to keep several playbooks. Create a file under `ansible/`, for example `ansible/my-web.yml`:

```yaml
---
- name: My web playbook
  hosts: all
  become: true
  tasks:
    - name: Install nginx
      ansible.builtin.apt:
        name: nginx
        state: present
```

Register it as a Semaphore template with the helper:

```powershell
.\.venv\Scripts\python.exe .\scripts\register_playbook.py ansible/my-web.yml --name "My web playbook"
```

Optional arguments:

```powershell
# choose another inventory or repository
.\.venv\Scripts\python.exe .\scripts\register_playbook.py ansible/my-web.yml `
  --name "My web playbook" --inventory "Test VM" --repository "Ansible demo repo"
```

Then open the web UI, press **Refresh** if it is already open, choose **Demo Project** → **My web playbook** → **Run now**.

The helper only creates the template; it is safe to re-run. If a template with that name already exists, it leaves it unchanged.

### Included EV183 audit example

The working tree includes:

- `ansible/ev183-audit-rfi.yml` — corrected and completed playbook.
- A registered template **EV183 audit RFI** in `Demo Project` (Test VM inventory).
- The script package is kept at `ansible/files/secng-1.56.zip` locally, but it is
  **excluded from Git** because it appears to be proprietary. Copy it there
  manually after cloning.

It transfers the zip, extracts it, runs `secng-1.56/secng.sh` as root from the
package directory, saves stdout/stderr, and fetches the generated audit tarball
to `audit-output/<hostname>/` on Windows. The Semaphore container mounts
`./audit-output` at `/audit-output` for this purpose.

> The script is an old RedHat-oriented audit tool. On Ubuntu some optional
> checks (`rpm`, `showmount`, NIS tools, etc.) are missing and are recorded in
> the `.errors` file inside the output tarball. The playbook still completes.

If you reset the Semaphore database (`--reset`), templates created by the helper
are lost. Re-register the EV183 template with:

```powershell
.\.venv\Scripts\python.exe .\scripts\register_playbook.py ansible/ev183-audit-rfi.yml --name "EV183 audit RFI"
```

### Manual template creation

You can also do it entirely in Semaphore UI:

1. Open http://127.0.0.1:13000 → **Demo Project** → **Templates** → **New Template**.
2. Choose **Ansible**, set the playbook path (e.g. `my-web.yml`), repository **Ansible demo repo**, inventory **Test VM**.
3. Save. The template appears in the Python UI's template dropdown after **Refresh**.

This demo uses a local repository mounted from `ansible/`, so no `git commit` is needed. In a real Semaphore setup, put the playbook in the Git repository configured under **Repositories**, commit/push it, then create the template with the same playbook path. Semaphore checks out the repository before each run.

Direct SSH access from Windows:

```bash
ssh -i .state/demo_key -p 2223 -o StrictHostKeyChecking=no ansible@localhost
```

The VM also accepts password authentication (`ansible` / `semaphore`). It is a privileged Docker container so systemd can run; treat it as disposable demo infrastructure.

If your playbook uses collections/roles, add a `requirements.yml` to the mounted `ansible/` folder or install them on Semaphore as usual.

## Adding a playbook to your own Semaphore project

Semaphore resources are **project-scoped**. To run a playbook in a new project you need four things:

1. **Repository** — points at the folder (local path) or Git repository containing the playbook.
2. **Access key** — the SSH credential for the managed hosts.
3. **Inventory** — the list of servers, linked to that access key.
4. **Template** — combines the repository, playbook path, inventory and app type.

You cannot reuse the `demo-ssh` key or the `Test VM` inventory from `Demo Project` in another project — create them inside the target project.

For this local demo, the playbook folder is mounted into Semaphore at:

```text
/repos/ansible
```

So a new local repository must use `/repos/ansible`, not a Windows path and not `/ansible`.

### Worked example: the `audit-rfi` project

The `audit-rfi` project is now configured and tested. Here is exactly how it was done:

1. Open http://127.0.0.1:13000 and select the **audit-rfi** project.
2. **Repositories** → edit `local repository`:
   - Git URL: `/repos/ansible`
   - Branch: `main`
   - SSH key: `None` (a local path needs no Git credential)
3. **Keys** → **New Key**:
   - Name: `test-vm-ssh`
   - Type: `SSH`
   - Login: `ansible`
   - Private key: contents of `.state/demo_key`
4. **Inventory** → **New Inventory**:
   - Name: `Test VM`
   - Type: `Static`
   - Content: `test-vm ansible_host=test-vm ansible_user=ansible`
   - SSH key: `test-vm-ssh`
5. **Templates** → **New Template**:
   - Name: `EV183 audit RFI`
   - App: `Ansible`
   - Playbook: `ev183-audit-rfi.yml`
   - Repository: `local repository`
   - Inventory: `Test VM`
   - Save.
6. In the Python UI, press **Refresh**, select **audit-rfi**, choose **EV183 audit RFI**, then **Run now**.

The same template can also be created with the helper after steps 2–4:

```powershell
.\.venv\Scripts\python.exe .\scripts\register_playbook.py ansible/ev183-audit-rfi.yml `
  --name "EV183 audit RFI" `
  --project audit-rfi `
  --repository "local repository" `
  --inventory "Test VM"
```

The run writes its fetched output to `audit-output/<hostname>/`, because the Semaphore container mounts:

```yaml
./audit-output:/audit-output:rw
```

If you use a real Git repository later, set the repository URL to the Git URL, choose a Git access key, commit/push the playbook, and point the template at the playbook path inside that repository.

## Beginner-friendly by default

The UI is designed so someone who has never used Ansible can safely run a template:

- A **three-step guide** says exactly what to do: pick a project, pick a template, press **Run now**.
- **“What will run”** shows the servers, login, sudo, any limit/verbosity and the playbook before anything starts.
- Server, login and sudo overrides are hidden behind a collapsed **“Change servers, login or sudo”** section. Limit and debug verbosity live in a separate collapsed **“Run options”** section. Most users never need either.
- Technical terms are explained in a short **“New to Ansible?”** glossary: template, playbook, inventory, credentials, sudo credential.
- The run button validates common mistakes first (no servers, no private key, no sudo password, missing inventory) and points at the field to fix.
- **Run result banners** replace bare exit codes with plain-language outcomes and suggestions:
  - login rejected → check the username/key,
  - unreachable server → check the address/network,
  - playbook/syntax error → open the template in Semaphore,
  - stopped/rejected runs are explained too.
- **Copy log** and **Download** buttons make it easy to share the output.
- Project and template pickers are locked while a task is running, and the “last run” chip updates immediately.
- Changing projects resets any custom servers/login/sudo so settings cannot leak across projects.

## Using the UI

0. **Sign in / Sign out** — enter your Semaphore username and password. The header shows your name and an `(admin)` marker for Semaphore admins. **Sign out** ends the server-side session and clears the remembered project. Session expiry returns you to the login screen.
1. **Project** — the dropdown lists projects visible to your Semaphore account, sorted by name. The initial project is `SEMAPHORE_PROJECT` from `.env` when available (or the first accessible project); the last selection is remembered in the browser. Switching projects reloads templates, inventories, keys and repositories for that project within your permissions.
2. **Task template** — fetch the selected project's templates and choose one. `Demo Project` seeds `Demo: Connectivity check` (Ansible over SSH to `ssh-target`), `Demo: Local check` (runs inside the Semaphore container, no managed-host credentials), and `Test VM: My playbook` (your editable playbook against the Ubuntu test VM). The chips show the playbook, inventory, repository and last run status.
3. **Check “What will run”** — confirms the server list, login, sudo credential, any limit/verbosity and the playbook. For the demo, the defaults are already correct, so you can press **Run now** immediately.
4. **Optional overrides** — open **Change servers, login or sudo** only when needed:
   - *Servers*: choose **Existing inventory** (defaults to the template's inventory; you can reuse any inventory in the project) or **Custom list** (paste INI/YAML). An existing inventory is reused directly with no copy unless you also change login/sudo. A custom list is saved as a new inventory for the run and is pre-filled from the template.
   - *Login*: keep the saved inventory login (recommended), choose another existing key, use no login, paste a new SSH private key, or create a new password credential (credential name, username, password). The backend creates the key in Semaphore (`ssh` or `login_password`) and attaches it to the run's inventory.
   - *Sudo credential*: keep the inventory's sudo credential (recommended), use no sudo password (for passwordless sudo), choose an existing password key, or add a new sudo password (name, sudo user such as `root`, password). This maps to Semaphore's inventory `become_key_id`.
5. **Run options (optional)** — open **Run options** to control Ansible execution:
   - *Host limit*: hosts, groups or patterns separated by commas (passed as `--limit`). Enabled only when the template has **Allow override limit**; leave blank to use the template's default limit or all inventory hosts.
   - *Debug verbosity*: **Off** or levels 1–6, mapping to `-v`, `-vv`, … `-vvvvvv`. Level 4 is Semaphore's default when debug is enabled. Enabled only when the template has **Allow debug**.
   - Both appear in **“What will run”** when set and in the run output header.
6. **Run now** — a Semaphore task is created, the status pill follows `waiting → running → success/error`, and the Ansible output appears in the terminal panel. **Stop task** asks Semaphore to stop the run.

Templates, inventories and access keys are always scoped to the selected project.

### End-to-end test

With the web UI running, in another terminal:

```powershell
# Windows
.\.venv\Scripts\python.exe .\scripts\smoke_test.py
```

```bash
# macOS / Linux
.venv/bin/python scripts/smoke_test.py
```

The test signs in to the web UI with `WEBUI_USERNAME`/`WEBUI_PASSWORD` (falling back to `SEMAPHORE_USERNAME`/`SEMAPHORE_ADMIN_PASSWORD` from `.env`), creates a **custom inventory** and a **new SSH credential**, starts a real Semaphore task against `ssh-target`, waits for completion, and checks that the playbook output contains the demo marker.

## How the Semaphore API integration works

The app uses these Semaphore v2 endpoints:

| Method | Endpoint | Used for |
|---|---|---|
| `POST` | `/api/auth/login` | verify the signed-in user's Semaphore credentials and keep that user's Semaphore session |
| `GET` | `/api/user` | current Semaphore user details (username, name, admin flag) |
| `GET` | `/api/projects` | project dropdown visible to the signed-in user + resolve `SEMAPHORE_PROJECT` |
| `GET` | `/api/project/{id}/templates` | template dropdown |
| `GET` | `/api/project/{id}/inventory` | template/existing inventory and credential info |
| `POST` | `/api/project/{id}/inventory` | create a custom inventory or an override copy |
| `GET` | `/api/project/{id}/keys` | list existing login and password keys |
| `POST` | `/api/project/{id}/keys` | create a new SSH key or login/password key (including sudo) |
| `GET` | `/api/project/{id}/repositories` | template metadata |
| `POST` | `/api/project/{id}/tasks` | start a task, optionally with `inventory_id` |
| `GET` | `/api/project/{id}/tasks/{task_id}` | task status |
| `GET` | `/api/project/{id}/tasks/{task_id}/output` | task output lines |
| `POST` | `/api/project/{id}/tasks/{task_id}/stop` | stop a task |

### How inventory, login and sudo overrides work

1. Semaphore only honours a task-level `inventory_id` when the template has `task_params.allow_override_inventory: true`. The bootstrap script and helper enable that, together with `allow_override_limit` and `allow_debug`, on templates they create. The backend checks all flags and returns clear errors if the template does not allow an override.
2. Semaphore requires every Ansible template to keep an inventory attached, even when overrides are allowed. That template inventory is the default selection in the UI's **Existing inventory** picker; the web UI no longer shows a separate "template servers" mode. API callers can still send `inventory.mode = "template"` to use the template inventory without specifying an id.
3. **Reusing an existing inventory** is zero-copy: when the user selects a project inventory and keeps its own login/sudo credentials, the task is started with that existing inventory's `inventory_id` (or with the template default when it is the template's inventory). Nothing new is created.
4. Managed-host login credentials live on the inventory's **`ssh_key_id`**; sudo credentials live on **`become_key_id`**. Both support `ssh` / `login_password` appropriately: Semaphore accepts a `login_password` key for managed-host password logins (passing `--user` and `--ask-pass`) and for sudo.
5. When the login or sudo credential is overridden, or a custom server list is entered, the backend first creates a new static Semaphore inventory with the desired text and `ssh_key_id`/`become_key_id`, then starts the task with that new inventory's id. Non-static inventories can be reused directly but cannot be copied for overrides.
6. Managed-host login credential modes:
   - `inventory` — inherit the selected inventory's `ssh_key_id`
   - `none` — no login (`ssh_key_id` omitted)
   - `existing` — use an existing `ssh`, `login_password`, or `none` key (`key_id`)
   - `new` — create a new `ssh` key (`new_key` with login/private_key/passphrase)
   - `new_password` — create a new `login_password` key and use it as the run's login (`new_password` with name/login/password)
7. Sudo credentials:
   - `inventory` — inherit the selected inventory's `become_key_id`
   - `none` — omit `become_key_id` (passwordless sudo)
   - `existing` — attach an existing `login_password` key (`key_id`)
   - `new` — create a `login_password` key and attach it
8. **Run options** are sent in the task's `params`:
   - `options.limit` becomes `params.limit` (array of host patterns). It overrides the template's default limit only when `allow_override_limit` is enabled. An empty list leaves the template default/all hosts untouched.
   - `options.debug_level` (0–6) becomes `params.debug: true` and `params.debug_level: N` when `N > 0`; Semaphore passes the corresponding `-v`…`-vvvvvv` flag to `ansible-playbook`. It requires `allow_debug`.
   - The backend validates the level (0–6) and the template flags before creating the task.

Everything is project-scoped: the UI passes the selected project's id to `/api/state` and `/api/runs`, and task polling is scoped to the project that owns the task.

### Web UI API

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/auth/login` | sign in with Semaphore `username` / `password`; sets an HttpOnly session cookie |
| `GET` | `/api/auth/session` | check whether the browser session is signed in and return the user |
| `POST` | `/api/auth/logout` | destroy the server-side session and clear the cookie |
| `GET` | `/api/state?project_id=2` | projects, selected project, templates, inventories, keys, repositories |
| `POST` | `/api/runs` | reuse/create inventory and keys as needed, apply limit/debug options, start a task (`project_id` in body) |
| `GET` | `/api/runs/{task_id}?project_id=2` | status + output |
| `POST` | `/api/runs/{task_id}/stop?project_id=2` | stop the task |
| `GET` | `/api/health` | public web app health / Semaphore URL |

All endpoints except `/api/health` and `/api/auth/*` require the session cookie and return `401` without it. Omit `project_id` to use the initial project from `SEMAPHORE_PROJECT` (falling back to the first project the signed-in user can access).

Example run with a custom inventory, inheriting the template's credential:

```bash
# Sign in and keep the HttpOnly session cookie in cookies.txt
curl -s -c cookies.txt -X POST http://127.0.0.1:8000/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username": "admin", "password": "semaphore"}'

curl -s -b cookies.txt "http://127.0.0.1:8000/api/state?project_id=1"

curl -s -b cookies.txt -X POST http://127.0.0.1:8000/api/runs \
  -H "Content-Type: application/json" \
  -d '{
    "project_id": 1,
    "template_id": 1,
    "inventory": {
      "mode": "custom",
      "format": "ini",
      "text": "[demo]\nssh-target ansible_host=ssh-target ansible_user=ansible\n"
    },
    "credentials": { "mode": "inventory" }
  }'
```

To use a brand-new SSH key instead:

```json
"credentials": {
  "mode": "new",
  "new_key": {
    "name": "my-key",
    "login": "ansible",
    "private_key": "-----BEGIN OPENSSH PRIVATE KEY-----\n...\n-----END OPENSSH PRIVATE KEY-----",
    "passphrase": ""
  }
}
```

To create a new password credential for the managed-host login:

```json
"credentials": {
  "mode": "new_password",
  "new_password": {
    "name": "web-password",
    "login": "ansible",
    "password": "the-login-password"
  }
}
```

To reuse an existing inventory and attach a new sudo password:

```bash
curl -s -b cookies.txt -X POST http://127.0.0.1:8000/api/runs \
  -H "Content-Type: application/json" \
  -d '{
    "project_id": 1,
    "template_id": 4,
    "inventory": { "mode": "existing", "inventory_id": 7 },
    "credentials": { "mode": "inventory" },
    "sudo": {
      "mode": "new",
      "new_key": { "name": "sudo-root", "login": "root", "password": "the-sudo-password" }
    }
  }'
```

To keep the inventory's own sudo credential, omit `sudo` or use `{"mode": "inventory"}`. To force passwordless sudo, use `{"mode": "none"}`. To pick an existing password key, use `{"mode": "existing", "key_id": 8}`.

To limit hosts and enable debug verbosity, add `options` to the run body:

```json
"options": {
  "limit": ["test-vm", "web1"],
  "debug_level": 4
}
```

`debug_level: 0` means off; 1–6 map to `-v` … `-vvvvvv`. The template must have `allow_override_limit` / `allow_debug` enabled for those options; otherwise the API returns a clear 400 error.

## Project layout

```text
.
├── app/
│   ├── main.py                  # FastAPI routes, inventory/key orchestration
│   ├── semaphore_client.py      # Semaphore REST client (login, tasks, output)
│   ├── requirements.txt
│   └── static/                  # single-page UI (HTML/CSS/JS)
├── ansible/demo.yml             # SSH playbook mounted into Semaphore at /repos/ansible
├── ansible/local.yml            # local/no-credentials playbook
├── ansible/my-playbook.yml      # edit this to test your own playbook on the test VM
├── ansible/ev183-audit-rfi.yml  # completed EV183 audit RFI playbook
├── ansible/files/               # playbook support files (zip excluded from Git)
├── audit-output/                # fetched playbook results (generated, git-ignored)
├── docker/ssh-target/           # disposable managed host
├── docker/test-vm/              # Ubuntu 24.04 + systemd test VM
├── scripts/
│   ├── setup.py                 # one-shot environment setup
│   ├── bootstrap_semaphore.py   # idempotent demo content via the API
│   ├── register_playbook.py     # create a template for a new ansible/ playbook
│   ├── smoke_test.py            # end-to-end test through the web UI API
│   ├── run.ps1 / run.sh
│   └── setup.ps1 / setup.sh
├── docker-compose.yml           # Semaphore + SSH target + test VM
├── .env.example
└── README.md
```

## Useful commands

```powershell
docker compose ps
docker compose logs -f semaphore
docker compose logs -f ssh-target
docker compose logs -f test-vm
docker compose down
```

Start over (deletes the Semaphore database volume and demo SSH keys):

```powershell
.\scripts\setup.ps1 -Reset
```

On macOS/Linux use `python3 scripts/setup.py --reset` (or `./scripts/setup.sh --reset`).

Test the target manually:

```bash
ssh -i .state/demo_key -p 2222 -o StrictHostKeyChecking=no ansible@localhost
```

Run Semaphore directly with [Podman](https://podman.io/) if you have `podman compose`:

```bash
CONTAINER_RUNTIME=podman python3 scripts/setup.py
```

## Troubleshooting

- **`Semaphore unavailable` in the UI** — check `docker compose ps`; wait for the health check; open http://127.0.0.1:13000. The app reads `.env`, so restart `run.ps1` after changing it.
- **Login fails** — the web UI login uses your Semaphore username/password. The admin password from `.env` is applied by Semaphore only when its database is first created; if you changed it later, use the current Semaphore password or reset the demo with `--reset`. If a user cannot see a project, grant the appropriate project role in Semaphore.
- **No templates in the dropdown** — run `python scripts/bootstrap_semaphore.py` (with `.venv` Python) or re-run setup. Also check that the selected project has templates; empty projects legitimately show none.
- **Port already in use** — change `SEMAPHORE_PORT` (and `SEMAPHORE_URL`), `SSH_TARGET_PORT`, or `APP_PORT` in `.env`. The run scripts read `APP_HOST` / `APP_PORT` from `.env`.
- **Task Runner gets a permission error when starting a run** — Semaphore's **Task Runner** role can start tasks using the template's saved servers/login/sudo (and an existing inventory without credential overrides), but it cannot create inventories or access keys. A **Custom list**, changed login/sudo credential, or new credential requires **Manager** or **Owner** project access. The UI now detects this role and explains it before submitting; using template defaults works with Task Runner.
- **Task fails with an SSH error** — read the red result banner first; it suggests whether the login or the server address is likely wrong. Then verify `docker compose ps` shows `ssh-target` as running and test the SSH command above.
- **A run is reported as “No login” but still connects** — Semaphore may reuse SSH material installed for earlier tasks in the same container. Choose a different login or reset the demo if you need a strict no-credential test.
- **Test VM tasks fail** — check `docker compose ps`; wait for `semaphore-demo-test-vm` to become healthy, then test SSH on port `2223` with the command above. Inspect `docker compose logs test-vm` if it restarts.
- **Key encryption errors after experimentation** — `SEMAPHORE_ACCESS_KEY_ENCRYPTION` must stay stable. If you delete `.env` while keeping the database volume, saved secrets can no longer be decrypted; reset both with `--reset` or restore the old key.
- **Docker not running** — start Docker Desktop first; `setup.py` reports a clear error otherwise.

## Security notes

This is a demo, not a production deployment:

- Semaphore, the SSH target, the test VM and the UI listen on `127.0.0.1` only.
- The test VM runs as a privileged container so systemd can manage services. Treat it as disposable demo infrastructure.
- The Semaphore admin password and the demo SSH key are demo values; rotate them for anything real.
- Private keys and sudo passwords pasted into the UI are sent to the local FastAPI backend and then to Semaphore, where they are stored as access keys encrypted with `SEMAPHORE_ACCESS_KEY_ENCRYPTION`. Use HTTPS if you move the app off localhost.
- The FastAPI app keeps per-user Semaphore sessions in memory and issues an opaque HttpOnly session cookie. There is no shared admin session, but server restarts sign users out. Set `UI_COOKIE_SECURE=1` when serving over HTTPS and put the app behind TLS if exposing it beyond localhost. Session lifetime defaults to 12 hours (`UI_SESSION_TTL_SECONDS`).
- Semaphore enforces project roles for the signed-in user. A read-only **Guest** cannot start tasks, and a **Task Runner** cannot create inventories/keys or manage project resources; the UI shows the resulting permission error.
- Custom inventories created by UI runs are kept in their project so task history remains reproducible. Delete old `UI:` inventories from Semaphore if they accumulate.
