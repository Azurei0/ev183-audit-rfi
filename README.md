# Semaphore Runner

A small Python web UI for **Semaphore UI** that shows how to drive Semaphore over its REST API.

It covers the full workflow requested:

- switch between **Semaphore projects** and list their task templates in a **dropdown**,
- reuse an **existing inventory** from the project (the template's inventory is preselected) or enter a **custom inventory** (INI or YAML),
- optionally use **custom managed-host credentials** — inherit the inventory key, use no credentials, pick an existing key, or create a new SSH key from the browser,
- optionally choose a **sudo (become) credential** — inherit the inventory's sudo credential, use no sudo password, pick an existing password key, or create a new sudo password,
- optionally create an **Ansible Vault** and **vault credential** — choose or create a login/password key, attach a vault ID to the selected template, and use it with the next inventory run,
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

The browser never talks to Semaphore directly and never sees the admin password or saved private keys. The FastAPI backend logs in to Semaphore, creates temporary Semaphore resources for a run, starts the task and relays the output.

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

Then open **http://127.0.0.1:8000**.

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
| Python web UI | http://127.0.0.1:8000 | — |
| Semaphore UI | http://127.0.0.1:13000 | `admin` / `semaphore` |
| Demo SSH target | `localhost:2222` | `ansible` / `semaphore`, or key `.state/demo_key` |
| Test VM (Ubuntu 24.04) | `localhost:2223` | `ansible` / `semaphore`, or key `.state/demo_key` |

The demo seeds two Semaphore projects, so the project picker is immediately useful:

- `Demo Project` — SSH template against `ssh-target`, a local template, and the `Test VM: My playbook` template (which includes a demo Ansible Vault).
- `Sandbox Project` — local template only.

The **test VM** is a small Ubuntu 24.04 systemd container. It behaves like a lightweight VM for Ansible (SSH, Python, apt, services, passwordless sudo), but it is not a hypervisor VM.

The `Test VM: My playbook` template is seeded with a demo vault: vault ID **`demo`**, credential **`demo-vault`**, password **`vault-demo-pass`**. The encrypted `ansible/host_vars/test-vm.yml` file holds the per-host sudo password and a demo marker that the playbook prints.

These are demo-only credentials. The ports are bound to `127.0.0.1` and can be changed in `.env`. The default Semaphore port is `13000` instead of `3000` to avoid common local conflicts.

## Using an RPM/DEB/binary Semaphore installation

The Python web UI is independent of how Semaphore was installed. An RPM install
runs the same server and REST API as the Docker image, so only the connection
settings change.

Set these in `.env` on the machine running the Python UI:

```dotenv
SEMAPHORE_URL=https://semaphore.example.com
SEMAPHORE_USERNAME=admin
SEMAPHORE_ADMIN_PASSWORD=your-password
SEMAPHORE_PROJECT=Demo Project
# Set to 0 only for a self-signed HTTPS certificate
SEMAPHORE_VERIFY_SSL=1
```

Or use an API token instead of password login:

```dotenv
SEMAPHORE_API_TOKEN=your-token
```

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
| Template vaults (`vaults` on the template API) | **v2.13.0+** |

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

The starting playbook shows facts, creates `/tmp/semaphore-playbook-test.txt`, checks sudo, reports the systemd state, and prints a marker decrypted from the demo vault.

### Demo Ansible Vault

The seeded **Test VM: My playbook** template includes a demo vault:

| Item | Value |
|---|---|
| Vault ID | `demo` |
| Vault credential | `demo-vault` (`login_password` key) |
| Vault password | `vault-demo-pass` (demo only) |
| Encrypted file | `ansible/host_vars/test-vm.yml` |
| Decrypted variables | `ansible_become_password: semaphore`, `vault_demo_message` |

When the template runs, Semaphore adds `--vault-id=demo@prompt` and answers the prompt from the `demo-vault` key. Ansible decrypts the encrypted host vars for `test-vm`, uses `ansible_become_password` for that host, and prints:

```text
Ansible Vault demo decrypted per-host sudo credentials for test-vm.
```

This is the per-host sudo pattern: keep encrypted `host_vars/<host>.yml` files in the playbook repository, attach the matching vault password to the template, and leave the inventory sudo credential as no password. To view the encrypted file with the demo password:

```powershell
docker compose exec semaphore ansible-vault view --vault-id demo@prompt /repos/ansible/host_vars/test-vm.yml
```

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
- **“What will run”** shows the servers, login, sudo, any vaults, limit/verbosity and the playbook before anything starts.
- Server, login and sudo overrides are hidden behind a collapsed **“Change servers, login or sudo”** section. Vault management lives in **“Ansible Vault”** and limit/debug controls live in **“Run options”**. Most users never need them.
- Technical terms are explained in a short **“New to Ansible?”** glossary: template, playbook, inventory, credentials, sudo credential, Ansible Vault.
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

1. **Project** — the dropdown lists every project visible to the Semaphore user (admin sees all). The initial project is `SEMAPHORE_PROJECT` from `.env`; the last selection is remembered in the browser. Switching projects reloads templates, inventories, keys and repositories for that project.
2. **Task template** — fetch the selected project's templates and choose one. `Demo Project` seeds `Demo: Connectivity check` (Ansible over SSH to `ssh-target`), `Demo: Local check` (runs inside the Semaphore container, no managed-host credentials), and `Test VM: My playbook` (your editable playbook against the Ubuntu test VM). The chips show the playbook, inventory, repository and last run status.
3. **Check “What will run”** — confirms the server list, login, sudo credential, any vaults, limit/verbosity and the playbook. For the demo, the defaults are already correct, so you can press **Run now** immediately.
4. **Optional overrides** — open **Change servers, login or sudo** only when needed:
   - *Servers*: choose **Existing inventory** (defaults to the template's inventory; you can reuse any inventory in the project) or **Custom list** (paste INI/YAML). An existing inventory is reused directly with no copy unless you also change login/sudo. A custom list is saved as a new inventory for the run and is pre-filled from the template.
   - *Login*: keep the saved inventory login (recommended), choose another existing key, use no login, or paste a new SSH private key. The backend creates the key in Semaphore and attaches it to the run's inventory.
   - *Sudo credential*: keep the inventory's sudo credential (recommended), use no sudo password (for passwordless sudo), choose an existing password key, or add a new sudo password (name, sudo user such as `root`, password). This maps to Semaphore's inventory `become_key_id`.
5. **Ansible Vault (optional)** — open **Ansible Vault** when a playbook uses encrypted variables or files:
   - *Vaults for this task* lists the vaults saved on the selected template. Every vault is ticked by default; untick any you do not want this task to use. Semaphore has no task-level vault field, so **Run now** syncs the ticked vaults (plus any vault being created in the form) onto the template with a full template `PUT` before starting the task. Future runs of that template see the same vault set. The seeded **Test VM: My playbook** template already has the demo `demo` vault attached; select it to see how it looks.
   - To **create a vault**, click the **+ New vault** button (or choose **Create a new vault credential…** in the credential dropdown), enter a credential name and vault password, optionally enter a vault ID (leave blank for the default vault ID), then press **Create vault in Semaphore** or simply **Run now**. The backend creates a Semaphore `login_password` key and attaches the vault to the template; a newly created vault is automatically ticked for the task. Clicking **Create vault in Semaphore** while no credential is selected automatically opens the new-vault form.
   - You can also reuse an existing password key, or choose a vault ID that already exists on the template to replace its credential. Vaults are saved on the selected template and apply to future runs too; the password is submitted to Semaphore and never returned to the browser.
   - The vaults are sent to Ansible as `--vault-id=<id>@prompt` and work with the selected existing inventory, a custom inventory, login/sudo overrides, limits and debug verbosity.
6. **Run options (optional)** — open **Run options** to control Ansible execution:
   - *Host limit*: hosts, groups or patterns separated by commas (passed as `--limit`). Enabled only when the template has **Allow override limit**; leave blank to use the template's default limit or all inventory hosts.
   - *Debug verbosity*: **Off** or levels 1–6, mapping to `-v`, `-vv`, … `-vvvvvv`. Level 4 is Semaphore's default when debug is enabled. Enabled only when the template has **Allow debug**.
   - Both appear in **“What will run”** when set and in the run output header.
7. **Run now** — a Semaphore task is created, the status pill follows `waiting → running → success/error`, and the Ansible output appears in the terminal panel. **Stop task** asks Semaphore to stop the run.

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

The test creates a **custom inventory** and a **new SSH credential**, starts a real Semaphore task against `ssh-target`, waits for completion, and checks that the playbook output contains the demo marker.

## How the Semaphore API integration works

The app uses these Semaphore v2 endpoints:

| Method | Endpoint | Used for |
|---|---|---|
| `POST` | `/api/auth/login` | create a session cookie (or use `SEMAPHORE_API_TOKEN`) |
| `GET` | `/api/projects` | project dropdown + resolve `SEMAPHORE_PROJECT` |
| `GET` | `/api/project/{id}/templates` | template dropdown |
| `GET` | `/api/project/{id}/templates/{template_id}` | full template details, including its `vaults` |
| `PUT` | `/api/project/{id}/templates/{template_id}` | save template vaults while preserving all other template fields |
| `GET` | `/api/project/{id}/inventory` | template/existing inventory and credential info |
| `POST` | `/api/project/{id}/inventory` | create a custom inventory or an override copy |
| `GET` | `/api/project/{id}/keys` | list existing login and password keys |
| `POST` | `/api/project/{id}/keys` | create a new SSH key or login/password key (including sudo and vault credentials) |
| `DELETE` | `/api/project/{id}/keys/{key_id}` | roll back a new vault credential if saving the template fails |
| `GET` | `/api/project/{id}/repositories` | template metadata |
| `POST` | `/api/project/{id}/tasks` | start a task, optionally with `inventory_id` |
| `GET` | `/api/project/{id}/tasks/{task_id}` | task status |
| `GET` | `/api/project/{id}/tasks/{task_id}/output` | task output lines |
| `POST` | `/api/project/{id}/tasks/{task_id}/stop` | stop a task |

### How inventory, login and sudo overrides work

1. Semaphore only honours a task-level `inventory_id` when the template has `task_params.allow_override_inventory: true`. The bootstrap script and helper enable that, together with `allow_override_limit` and `allow_debug`, on templates they create. The backend checks all flags and returns clear errors if the template does not allow an override.
2. Semaphore requires every Ansible template to keep an inventory attached, even when overrides are allowed. That template inventory is the default selection in the UI's **Existing inventory** picker; the web UI no longer shows a separate "template servers" mode. API callers can still send `inventory.mode = "template"` to use the template inventory without specifying an id.
3. **Reusing an existing inventory** is zero-copy: when the user selects a project inventory and keeps its own login/sudo credentials, the task is started with that existing inventory's `inventory_id` (or with the template default when it is the template's inventory). Nothing new is created.
4. Managed-host login credentials live on the inventory's **`ssh_key_id`**; sudo credentials live on **`become_key_id`**. Semaphore accepts a `login_password` key (or the none key) for sudo.
5. When the login or sudo credential is overridden, or a custom server list is entered, the backend first creates a new static Semaphore inventory with the desired text and `ssh_key_id`/`become_key_id`, then starts the task with that new inventory's id. Non-static inventories can be reused directly but cannot be copied for overrides.
6. Sudo credentials:
   - `inventory` — inherit the selected inventory's `become_key_id`
   - `none` — omit `become_key_id` (passwordless sudo)
   - `existing` — attach an existing `login_password` key (`key_id`)
   - `new` — create a `login_password` key and attach it
7. **Run options** are sent in the task's `params`:
   - `options.limit` becomes `params.limit` (array of host patterns). It overrides the template's default limit only when `allow_override_limit` is enabled. An empty list leaves the template default/all hosts untouched.
   - `options.debug_level` (0–6) becomes `params.debug: true` and `params.debug_level: N` when `N > 0`; Semaphore passes the corresponding `-v`…`-vvvvvv` flag to `ansible-playbook`. It requires `allow_debug`.
   - The backend validates the level (0–6) and the template flags before creating the task.
8. **Ansible Vault** uses Semaphore's template `vaults`:
   - Each vault entry has a vault ID (`name: null` means `default`), `type: "password"`, and a `vault_key_id` pointing to a project `login_password` key. Semaphore adds `--vault-id=<id>@prompt` for each vault and answers the prompt through its task input handling, so the password is not written to a file and is never returned by the API.
   - Because vaults belong to a template, the backend reads the full template with `GET /api/project/{id}/templates/{template_id}`, updates its `vaults` array, and writes it back with `PUT` while preserving every other template field. Existing vault IDs are updated in place; new IDs are appended. Vaults stay attached to the template for future runs.
   - `POST /api/vaults` creates an optional new vault credential (`new_credential`) and attaches/replaces the vault. `POST /api/runs` accepts the same optional `vault` object and applies it before starting the task; when omitted, any vaults already on the template are used automatically.
   - `POST /api/runs` also accepts `selected_vaults`, an optional array of vault IDs (`"default"` for the default vault) to activate for the task. When supplied, the backend filters the template's vaults to that selection (preserving order) plus any new/updated `vault` from the same request, writes the template first, then starts the task. Unknown vault IDs return a clear `400`. Omitting `selected_vaults` keeps all template vaults. Because Semaphore has no per-task vault field, the selection is stored on the template and affects subsequent runs too.
   - Vault credentials must be `login_password` keys; the backend rejects SSH or other key types with a clear 400 error. Template `vaults` are loaded for each template in `/api/state` because Semaphore's template collection endpoint does not include them.
   - Ansible Vault is available for Ansible templates only. Script-based vaults created in Semaphore itself are shown and used automatically.

Everything is project-scoped: the UI passes the selected project's id to `/api/state` and `/api/runs`, and task polling is scoped to the project that owns the task.

### Web UI API

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/state?project_id=2` | projects, selected project, templates (with vault metadata), inventories, keys, repositories |
| `POST` | `/api/vaults` | create an optional vault credential and attach/update a template vault |
| `POST` | `/api/runs` | reuse/create inventory and keys as needed, apply optional vault and limit/debug options, start a task (`project_id` in body) |
| `GET` | `/api/runs/{task_id}?project_id=2` | status + output |
| `POST` | `/api/runs/{task_id}/stop?project_id=2` | stop the task |
| `GET` | `/api/health` | Semaphore connectivity |

Omit `project_id` to use the initial project from `SEMAPHORE_PROJECT`.

Example run with a custom inventory, inheriting the template's credential:

```bash
curl -s "http://127.0.0.1:8000/api/state?project_id=1"

curl -s -X POST http://127.0.0.1:8000/api/runs \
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

To reuse an existing inventory and attach a new sudo password:

```bash
curl -s -X POST http://127.0.0.1:8000/api/runs \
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

To create a vault credential and attach a vault (or replace the credential of an existing vault ID) on a template:

```bash
curl -s -X POST http://127.0.0.1:8000/api/vaults \
  -H "Content-Type: application/json" \
  -d '{
    "project_id": 1,
    "template_id": 4,
    "vault": {
      "name": "prod",
      "new_credential": { "name": "prod-vault", "password": "the-vault-password" }
    }
  }'
```

Use `"name": ""` for the default vault ID. To reuse an existing password key instead of creating one, send `{"name": "prod", "key_id": 12}`. The same `vault` object can be included in a `POST /api/runs` body to create/attach the vault and start the task in one request; omit it to run with the template's existing vaults. Add `selected_vaults` to a run to choose which existing template vaults the task should use, for example:

```json
{
  "project_id": 1,
  "template_id": 4,
  "selected_vaults": ["default", "prod"]
}
```

This updates the template's vault set before starting the task (Semaphore has no task-level vault field). Vault secrets are write-only through this UI: the API returns only vault ID, type and credential name metadata.

## Project layout

```text
.
├── app/
│   ├── main.py                  # FastAPI routes, inventory/key/vault orchestration
│   ├── semaphore_client.py      # Semaphore REST client (login, tasks, output)
│   ├── requirements.txt
│   └── static/                  # single-page UI (HTML/CSS/JS)
├── ansible/demo.yml             # SSH playbook mounted into Semaphore at /repos/ansible
├── ansible/host_vars/test-vm.yml # Ansible-Vault-encrypted per-host sudo demo (vault ID demo)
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
- **Login fails** — the admin password from `.env` is applied when the Semaphore database is first created. If you changed it later, either use the old password in the UI or reset with `--reset`.
- **No templates in the dropdown** — run `python scripts/bootstrap_semaphore.py` (with `.venv` Python) or re-run setup. Also check that the selected project has templates; empty projects legitimately show none.
- **Port already in use** — change `SEMAPHORE_PORT` (and `SEMAPHORE_URL`), `SSH_TARGET_PORT`, or `APP_PORT` in `.env`. The run scripts read `APP_HOST` / `APP_PORT` from `.env`.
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
- The FastAPI app keeps an admin session in memory. Put it behind authentication/reverse proxy before exposing it.
- Custom inventories created by UI runs are kept in their project so task history remains reproducible. Delete old `UI:` inventories from Semaphore if they accumulate.
