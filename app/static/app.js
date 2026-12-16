const els = {
    connectionDot: document.getElementById("connection-dot"),
    connectionText: document.getElementById("connection-text"),
    semaphoreLink: document.getElementById("semaphore-link"),
    refreshBtn: document.getElementById("refresh-btn"),
    userChip: document.getElementById("user-chip"),
    logoutBtn: document.getElementById("logout-btn"),
    loginView: document.getElementById("login-view"),
    loginUsername: document.getElementById("login-username"),
    loginPassword: document.getElementById("login-password"),
    loginBtn: document.getElementById("login-btn"),
    loginError: document.getElementById("login-error"),
    appLayout: document.getElementById("app-layout"),
    projectBadge: document.getElementById("project-badge"),
    projectSelect: document.getElementById("project-select"),
    templateSelect: document.getElementById("template-select"),
    templateMeta: document.getElementById("template-meta"),
    planServers: document.getElementById("plan-servers"),
    planLogin: document.getElementById("plan-login"),
    planSudo: document.getElementById("plan-sudo"),
    planLimitRow: document.getElementById("plan-limit-row"),
    planLimit: document.getElementById("plan-limit"),
    planVerbosityRow: document.getElementById("plan-verbosity-row"),
    planVerbosity: document.getElementById("plan-verbosity"),
    planPlaybook: document.getElementById("plan-playbook"),
    runNote: document.getElementById("run-note"),
    customize: document.getElementById("customize"),
    runOptionsDetails: document.getElementById("run-options"),
    limitInput: document.getElementById("limit-input"),
    limitHint: document.getElementById("limit-hint"),
    debugLevelSelect: document.getElementById("debug-level-select"),
    debugHint: document.getElementById("debug-hint"),
    resetInventoryBtn: document.getElementById("reset-inventory-btn"),
    existingInventoryBox: document.getElementById("existing-inventory-box"),
    existingInventorySelect: document.getElementById("existing-inventory-select"),
    templateInventoryBox: document.getElementById("template-inventory-box"),
    templateInventoryName: document.getElementById("template-inventory-name"),
    templateInventoryKey: document.getElementById("template-inventory-key"),
    templateInventorySudo: document.getElementById("template-inventory-sudo"),
    templateInventoryPreview: document.getElementById("template-inventory-preview"),
    customInventoryBox: document.getElementById("custom-inventory-box"),
    inventoryFormat: document.getElementById("inventory-format"),
    inventoryName: document.getElementById("inventory-name"),
    inventoryText: document.getElementById("inventory-text"),
    credentialSelect: document.getElementById("credential-select"),
    keyOptions: document.getElementById("key-options"),
    credentialHint: document.getElementById("credential-hint"),
    newKeyBox: document.getElementById("new-key-box"),
    newKeyName: document.getElementById("new-key-name"),
    newKeyLogin: document.getElementById("new-key-login"),
    newKeyPrivate: document.getElementById("new-key-private"),
    newKeyPassphrase: document.getElementById("new-key-passphrase"),
    newPasswordBox: document.getElementById("new-password-box"),
    newPasswordName: document.getElementById("new-password-name"),
    newPasswordLogin: document.getElementById("new-password-login"),
    newPasswordPassword: document.getElementById("new-password-password"),
    sudoSelect: document.getElementById("sudo-select"),
    sudoKeyOptions: document.getElementById("sudo-key-options"),
    sudoHint: document.getElementById("sudo-hint"),
    newSudoBox: document.getElementById("new-sudo-box"),
    newSudoName: document.getElementById("new-sudo-name"),
    newSudoLogin: document.getElementById("new-sudo-login"),
    newSudoPassword: document.getElementById("new-sudo-password"),
    runBtn: document.getElementById("run-btn"),
    formError: document.getElementById("form-error"),
    runStatus: document.getElementById("run-status"),
    runMeta: document.getElementById("run-meta"),
    output: document.getElementById("output"),
    stopBtn: document.getElementById("stop-btn"),
    autoscroll: document.getElementById("autoscroll"),
    resultBanner: document.getElementById("result-banner"),
    resultTitle: document.getElementById("result-title"),
    resultDetail: document.getElementById("result-detail"),
    resultTips: document.getElementById("result-tips"),
    copyBtn: document.getElementById("copy-btn"),
    downloadBtn: document.getElementById("download-btn"),
};

const state = {
    projects: [],
    project: null,
    projectId: null,
    templates: [],
    inventories: [],
    keys: [],
    repositories: [],
    semaphoreUrl: "",
    permissions: null,
};

const PROJECT_STORAGE_KEY = "semaphoreRunnerProject";

const STATUS_LABELS = {
    idle: "Idle",
    waiting: "Queued",
    starting: "Starting",
    waiting_confirmation: "Awaiting approval",
    confirmed: "Confirmed",
    running: "Running",
    stopping: "Stopping",
    stopped: "Stopped",
    success: "Success",
    error: "Failed",
    rejected: "Rejected",
};

const STATUS_TONES = {
    idle: "idle",
    waiting: "active",
    starting: "active",
    waiting_confirmation: "warn",
    confirmed: "ok",
    running: "active",
    stopping: "warn",
    stopped: "warn",
    success: "ok",
    error: "bad",
    rejected: "bad",
};

const KEY_TYPE_LABELS = {
    ssh: "SSH key",
    login_password: "password",
    none: "none",
    string: "string",
};

let runToken = 0;
let activeTaskId = null;
let taskRunning = false;
let pollTimer = null;
let lastOutput = "";
let runInfo = null;
let loadedOnce = false;
let currentUser = null;

function clearAppState() {
    state.projects = [];
    state.project = null;
    state.projectId = null;
    state.templates = [];
    state.inventories = [];
    state.keys = [];
    state.repositories = [];
    state.semaphoreUrl = "";
    state.permissions = null;
    loadedOnce = false;
}

function canRunTasks() {
    return !state.permissions || state.permissions.can_run_tasks !== false;
}

function showLogin(message = "") {
    cancelPoll();
    runToken += 1;
    activeTaskId = null;
    taskRunning = false;
    runInfo = null;
    currentUser = null;
    els.appLayout.classList.add("hidden");
    els.loginView.classList.remove("hidden");
    els.userChip.classList.add("hidden");
    els.logoutBtn.classList.add("hidden");
    els.refreshBtn.classList.add("hidden");
    els.semaphoreLink.classList.add("hidden");
    els.connectionDot.className = "dot idle";
    els.connectionText.textContent = "Not signed in";
    els.loginError.textContent = message || "";
    els.loginError.classList.toggle("hidden", !message);
    els.loginBtn.disabled = false;
    els.loginUsername.disabled = false;
    els.loginPassword.disabled = false;
    els.loginBtn.textContent = "Sign in";
    els.loginPassword.value = "";
    els.loginUsername.focus();
}

function showApp(user) {
    currentUser = user || currentUser;
    els.loginView.classList.add("hidden");
    els.appLayout.classList.remove("hidden");
    const label = currentUser
        ? `${currentUser.name || currentUser.username || "User"}${currentUser.admin ? " (admin)" : ""}`
        : "Signed in";
    els.userChip.textContent = label;
    els.userChip.classList.remove("hidden");
    els.logoutBtn.classList.remove("hidden");
    els.refreshBtn.classList.remove("hidden");
}

async function initAuth() {
    try {
        const response = await fetch("/api/auth/session", { cache: "no-store" });
        const data = await parseJson(response);
        if (response.ok && data.authenticated) {
            showApp(data.user);
            resetRunView();
            const stored = Number(localStorage.getItem(PROJECT_STORAGE_KEY));
            await loadState(Number.isInteger(stored) && stored > 0 ? stored : null);
            return;
        }
    } catch (error) {
        showLogin("Could not check the session. Make sure the web UI server is running.");
        return;
    }
    showLogin();
}

async function doLogin() {
    const username = els.loginUsername.value.trim();
    const password = els.loginPassword.value;
    if (!username || !password) {
        els.loginError.textContent = "Enter your Semaphore username and password.";
        els.loginError.classList.remove("hidden");
        return;
    }
    els.loginError.classList.add("hidden");
    els.loginBtn.disabled = true;
    els.loginUsername.disabled = true;
    els.loginPassword.disabled = true;
    els.loginBtn.textContent = "Signing in...";
    try {
        const response = await fetch("/api/auth/login", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ username, password }),
        });
        const data = await parseJson(response);
        if (!response.ok) throw new Error(errorMessage(data, response));
        clearAppState();
        showApp(data.user);
        resetRunView();
        els.loginPassword.value = "";
        const stored = Number(localStorage.getItem(PROJECT_STORAGE_KEY));
        await loadState(Number.isInteger(stored) && stored > 0 ? stored : null);
    } catch (error) {
        els.loginError.textContent = error.message || "Sign in failed.";
        els.loginError.classList.remove("hidden");
        els.loginPassword.select();
    } finally {
        els.loginBtn.disabled = false;
        els.loginUsername.disabled = false;
        els.loginPassword.disabled = false;
        els.loginBtn.textContent = "Sign in";
    }
}

async function doLogout() {
    try {
        await fetch("/api/auth/logout", { method: "POST" });
    } catch (error) {
        // Still clear the local UI state if the request failed.
    }
    clearAppState();
    localStorage.removeItem(PROJECT_STORAGE_KEY);
    els.loginUsername.value = "";
    showLogin();
}

function handleSessionExpired(message = "Your session expired. Sign in again.") {
    clearAppState();
    showLogin(message);
}

function selectedTemplate() {
    const id = Number(els.templateSelect.value);
    return state.templates.find((template) => template.id === id) || null;
}

function inventoryById(id) {
    return state.inventories.find((inventory) => inventory.id === id) || null;
}

function keyById(id) {
    return state.keys.find((key) => key.id === id) || null;
}

function repositoryById(id) {
    return state.repositories.find((repository) => repository.id === id) || null;
}

function truncateInventory(text) {
    const lines = String(text || "").replace(/\r\n/g, "\n").split("\n");
    while (lines.length && lines[0] === "") lines.shift();
    while (lines.length && lines[lines.length - 1] === "") lines.pop();
    if (!lines.length) return "(empty inventory)";
    const shown = lines.slice(0, 6);
    if (lines.length > 6) shown.push("...");
    return shown.join("\n");
}

function formatTime(value) {
    if (!value) return "";
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return String(value);
    return date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
}

function prettyHost(url) {
    try {
        return new URL(url).host;
    } catch {
        return url;
    }
}

function addChip(text, tone = "") {
    const chip = document.createElement("span");
    chip.className = `chip ${tone}`.trim();
    chip.textContent = text;
    els.templateMeta.append(chip);
}

function addMeta(label, value) {
    const item = document.createElement("span");
    item.className = "meta-item";
    const key = document.createElement("span");
    key.className = "meta-label";
    key.textContent = label;
    const val = document.createElement("span");
    val.className = "meta-value";
    val.textContent = value;
    item.append(key, val);
    els.runMeta.append(item);
}

function setConnection(online, text) {
    els.connectionDot.className = `dot ${online ? "online" : "offline"}`;
    els.connectionText.textContent = text;
    els.semaphoreLink.classList.toggle("hidden", !online || !state.semaphoreUrl);
    if (online && state.semaphoreUrl) {
        els.semaphoreLink.href = state.semaphoreUrl;
    }
}

function showError(message) {
    els.formError.textContent = message;
    els.formError.classList.remove("hidden");
}

function clearError() {
    els.formError.classList.add("hidden");
    els.formError.textContent = "";
}

function errorMessage(data, response) {
    const detail = data && data.detail;
    if (Array.isArray(detail)) {
        return detail.map((item) => item.msg || JSON.stringify(item)).join("; ");
    }
    if (detail) {
        return String(detail).replace(/^Semaphore API returned HTTP \d+:\s*/i, "");
    }
    return response.statusText || `Request failed (HTTP ${response.status})`;
}

async function parseJson(response) {
    try {
        return await response.json();
    } catch {
        return {};
    }
}

function getInventoryMode() {
    const checked = document.querySelector('input[name="inventory-mode"]:checked');
    return checked ? checked.value : "existing";
}

function selectedExistingInventory() {
    const id = Number(els.existingInventorySelect.value);
    return state.inventories.find((inventory) => inventory.id === id) || null;
}

// The inventory whose saved login/sudo are inherited when the user keeps the
// "use saved ..." options. For custom lists this is still the template's
// inventory; for "existing" mode it is the chosen project inventory.
function activeBaseInventory() {
    if (getInventoryMode() === "existing") return selectedExistingInventory();
    const template = selectedTemplate();
    return template ? inventoryById(template.inventory_id) : null;
}

function sudoKeyLabel(key) {
    if (!key || key.type === "none") return "No sudo password";
    return `${key.name} (password)`;
}

function fillCustomInventory(force = false) {
    const template = selectedTemplate();
    const templateKey = template ? String(template.id) : "";
    const hasEditedText =
        els.inventoryText.value.trim() &&
        els.inventoryText.dataset.templateId === templateKey;

    if (!force && hasEditedText) return;

    const inventory = template ? inventoryById(template.inventory_id) : null;
    els.inventoryText.value = inventory ? inventory.inventory : "";
    els.inventoryFormat.value = inventory && inventory.type === "static-yaml" ? "yaml" : "ini";
    els.inventoryName.value = "";
    els.inventoryText.dataset.templateId = templateKey;
}

function renderTemplateInventory() {
    const mode = getInventoryMode();
    const inventory = activeBaseInventory();
    els.templateInventoryBox.classList.toggle("hidden", mode === "custom");
    els.existingInventoryBox.classList.toggle("hidden", mode !== "existing");

    if (!inventory) {
        els.templateInventoryName.textContent =
            mode === "existing" ? "No inventory selected" : "No inventory attached";
        els.templateInventoryKey.textContent = "No login";
        els.templateInventorySudo.textContent = "No sudo password";
        els.templateInventoryPreview.textContent = "";
        return;
    }

    els.templateInventoryName.textContent = inventory.name;
    els.templateInventoryKey.textContent = credentialPlanLabel(
        keyById(inventory.ssh_key_id)
    );
    els.templateInventorySudo.textContent = sudoKeyLabel(
        keyById(inventory.become_key_id)
    );
    const previewText = inventory.inventory || "";
    els.templateInventoryPreview.textContent = previewText
        ? truncateInventory(previewText)
        : `(${inventory.type || "inventory"} inventory)`;
}

function renderTemplateMeta() {
    els.templateMeta.replaceChildren();
    const template = selectedTemplate();
    if (!template) return;

    addChip(`playbook ${template.playbook || "?"}`);
    const inventory = inventoryById(template.inventory_id);
    addChip(
        inventory ? `inventory ${inventory.name}` : "no inventory",
        inventory ? "" : "bad"
    );
    const repository = repositoryById(template.repository_id);
    if (repository) addChip(`repo ${repository.name}`);
    if (template.last_task) {
        const status = template.last_task.status || "unknown";
        addChip(
            `last run ${STATUS_LABELS[status] || status}`,
            STATUS_TONES[status] || ""
        );
    }
}

function renderSelectedTemplate(forceInventoryFill = false) {
    renderTemplateMeta();
    renderTemplateInventory();

    if (getInventoryMode() === "custom") {
        fillCustomInventory(forceInventoryFill);
    }

    renderCredentialHint();
    renderRunOptions();
    updateSudoUi();
}

function credentialPlanLabel(key) {
    if (!key || key.type === "none") return "No login";
    return `${key.name} (${KEY_TYPE_LABELS[key.type] || key.type})`;
}

function countCustomInventoryEntries() {
    return els.inventoryText.value
        .split(/\r?\n/)
        .map((line) => line.trim())
        .filter(
            (line) =>
                line &&
                !line.startsWith("#") &&
                !line.startsWith(";") &&
                !(line.startsWith("[") && line.endsWith("]"))
        ).length;
}

function templateLimitValues(template) {
    if (!template || !Array.isArray(template.limit)) return [];
    return template.limit.map((item) => String(item).trim()).filter(Boolean);
}

function parseLimitInput() {
    return els.limitInput.value
        .split(/[\s,]+/)
        .map((item) => item.trim())
        .filter(Boolean);
}

function renderRunOptions() {
    const template = selectedTemplate();
    const allowLimit = Boolean(template && template.allow_override_limit);
    const allowDebug = Boolean(template && template.allow_debug);
    const tplLimit = templateLimitValues(template);

    els.limitInput.disabled = !allowLimit;
    els.debugLevelSelect.disabled = !allowDebug;

    if (!allowLimit) {
        els.limitInput.value = "";
        els.limitInput.placeholder = template
            ? "Not allowed by this template"
            : "Choose a template first";
        if (!template) {
            els.limitHint.textContent =
                "Choose a template to see whether the host limit can be overridden.";
        } else if (tplLimit.length) {
            els.limitHint.textContent =
                `This template has a fixed limit (${tplLimit.join(", ")}) and does not allow overriding it. ` +
                "Enable 'Allow override limit' on the template to change it.";
        } else {
            els.limitHint.textContent =
                "This template does not allow overriding the host limit. Enable 'Allow override limit' on the template in Semaphore to use this option.";
        }
    } else {
        els.limitInput.placeholder = tplLimit.length
            ? tplLimit.join(",")
            : "All hosts (or host1,host2 / group_name)";
        els.limitHint.textContent = tplLimit.length
            ? `Leave blank to use the template's limit (${tplLimit.join(", ")}), or enter hosts, groups or patterns separated by commas.`
            : "Optional. Enter hosts, groups or patterns separated by commas (for example web1,web2 or webservers). Leave blank to target all inventory hosts.";
    }

    if (!allowDebug) {
        els.debugLevelSelect.value = "0";
        els.debugHint.textContent = template
            ? "This template does not allow debug output. Enable 'Allow debug' on the template in Semaphore to use this option."
            : "Choose a template to see whether debug output is allowed.";
    } else {
        els.debugHint.textContent =
            "Adds -v arguments to ansible-playbook. Level 4 (-vvvv) is Semaphore's default when debug is enabled; levels 5-6 are very noisy.";
    }
}

function renderRunPlan() {
    const template = selectedTemplate();
    const templateInventory = template ? inventoryById(template.inventory_id) : null;
    const base = activeBaseInventory();
    const inheritedLogin = base ? keyById(base.ssh_key_id) : null;
    const inheritedSudo = base ? keyById(base.become_key_id) : null;
    const selection = credentialSelection();
    const sudoSel = sudoSelection();

    if (!template) {
        els.planServers.textContent = "\u2014";
        els.planLogin.textContent = "\u2014";
        els.planSudo.textContent = "\u2014";
        els.planLimit.textContent = "\u2014";
        els.planVerbosity.textContent = "\u2014";
        els.planPlaybook.textContent = "\u2014";
        els.planServers.classList.remove("warn");
        els.planLogin.classList.remove("warn");
        els.planSudo.classList.remove("warn");
        els.planLimitRow.classList.add("hidden");
        els.planVerbosityRow.classList.add("hidden");
        els.runNote.textContent = "Choose a template to see what will run.";
        return;
    }

    const inventoryMode = getInventoryMode();
    let servers;
    let serversWarning = false;
    if (inventoryMode === "custom") {
        const entries = countCustomInventoryEntries();
        if (entries === 0) {
            servers = "Custom list (no servers yet)";
            serversWarning = true;
        } else {
            servers = `Custom list (${entries} ${entries === 1 ? "entry" : "entries"})`;
        }
    } else if (inventoryMode === "existing") {
        const existing = selectedExistingInventory();
        if (existing) {
            servers = existing.name;
        } else {
            servers = "No inventory selected";
            serversWarning = true;
        }
    } else if (templateInventory) {
        servers = templateInventory.name;
    } else {
        servers = "No server list in template";
        serversWarning = true;
    }

    let login;
    let loginWarning = false;
    if (selection.mode === "inventory") {
        login = credentialPlanLabel(inheritedLogin);
    } else if (selection.mode === "none") {
        login = "No login";
    } else if (selection.mode === "existing") {
        const key = keyById(selection.keyId);
        login = key ? credentialPlanLabel(key) : "Unknown key";
        loginWarning = !key;
    } else if (selection.mode === "new") {
        const name = els.newKeyName.value.trim();
        login = name ? `New key: ${name}` : "New SSH key (unnamed)";
        loginWarning = !name;
    } else if (selection.mode === "new_password") {
        const name = els.newPasswordName.value.trim();
        const username = els.newPasswordLogin.value.trim();
        login = name
            ? `New password credential: ${name}${username ? ` (${username})` : ""}`
            : "New password credential (unnamed)";
        loginWarning = !name || !username;
    } else {
        login = "\u2014";
    }

    let sudo;
    let sudoWarning = false;
    if (sudoSel.mode === "inventory") {
        sudo =
            inheritedSudo && inheritedSudo.type !== "none"
                ? `${inheritedSudo.name} (from inventory)`
                : "No sudo password";
    } else if (sudoSel.mode === "none") {
        sudo = "No sudo password";
    } else if (sudoSel.mode === "existing") {
        const key = keyById(sudoSel.keyId);
        sudo = key ? `${key.name} (password)` : "Unknown sudo key";
        sudoWarning = !key;
    } else if (sudoSel.mode === "new") {
        const name = els.newSudoName.value.trim();
        sudo = name ? `New sudo: ${name}` : "New sudo password (unnamed)";
        sudoWarning = !name;
    } else {
        sudo = "\u2014";
    }

    els.planServers.textContent = servers;
    els.planServers.classList.toggle("warn", serversWarning);
    els.planLogin.textContent = login;
    els.planLogin.classList.toggle("warn", loginWarning);
    els.planSudo.textContent = sudo;
    els.planSudo.classList.toggle("warn", sudoWarning);

    const tplLimit = templateLimitValues(template);
    const userLimit = template.allow_override_limit ? parseLimitInput() : [];
    const effectiveLimit = userLimit.length ? userLimit : tplLimit;
    if (effectiveLimit.length) {
        els.planLimit.textContent = userLimit.length
            ? userLimit.join(", ")
            : `${tplLimit.join(", ")} (template)`;
        els.planLimitRow.classList.remove("hidden");
    } else {
        els.planLimitRow.classList.add("hidden");
    }

    const debugLevel = template.allow_debug
        ? Number(els.debugLevelSelect.value) || 0
        : 0;
    if (debugLevel > 0) {
        els.planVerbosity.textContent = `-${"v".repeat(debugLevel)}`;
        els.planVerbosityRow.classList.remove("hidden");
    } else {
        els.planVerbosityRow.classList.add("hidden");
    }

    els.planPlaybook.textContent = template.playbook || "\u2014";

    if (!canRunTasks()) {
        els.runNote.textContent =
            "Your Semaphore project role allows viewing this project but not running tasks.";
        els.runBtn.disabled = true;
        return;
    }

    const usingCustomSelections =
        inventoryMode === "custom" ||
        selection.mode !== "inventory" ||
        sudoSel.mode !== "inventory" ||
        userLimit.length > 0 ||
        debugLevel > 0;
    if (usingCustomSelections) {
        els.runNote.textContent = "This run uses your custom selections above.";
    } else if (inventoryMode === "existing") {
        els.runNote.textContent =
            "This run reuses the selected inventory's servers, login and sudo settings.";
    } else {
        els.runNote.textContent =
            "This run uses the template's saved servers, login and sudo settings.";
    }
}

function hideResultBanner() {
    els.resultBanner.classList.add("hidden");
    els.resultBanner.className = "result-banner hidden";
    els.resultTitle.textContent = "";
    els.resultDetail.textContent = "";
    els.resultTips.replaceChildren();
}

function failureTips(output) {
    const text = stripAnsi(output).toLowerCase();
    const tips = [];

    if (/permission denied|authentication failed|invalid password|publickey|host key verification/.test(text)) {
        tips.push(
            "The server rejected the login. Check the username and SSH key/password under \u201cChange servers, login or sudo\u201d."
        );
    }
    if (/unreachable|could not resolve hostname|name or service not known|connection refused|no route to host|timed out/.test(text)) {
        tips.push(
            "A server could not be reached. Check its hostname/IP address and make sure it is online."
        );
    }
    if (/missing sudo password|sudo: a password is required|become password/.test(text)) {
        tips.push(
            "The playbook needs sudo, but no usable sudo password was supplied. Choose a sudo credential that can escalate privileges."
        );
    }
    if (/syntax error|error while loading yaml|failed to parse|could not find or access|is not a valid attribute/.test(text)) {
        tips.push(
            "The playbook itself reported an error. Open the template in Semaphore to review the playbook."
        );
    }
    if (!tips.length) {
        tips.push(
            "Open the template in Semaphore to review the playbook and its variables, or adjust the servers, login or sudo settings and try again."
        );
    }
    tips.push(
        "You can change the servers, login or sudo settings above and press \u201cRun now\u201d again."
    );
    return tips.slice(0, 4);
}

function showRunResult(status, outputLines) {
    const output = (outputLines || []).join("\n");

    if (status === "success") {
        els.resultBanner.className = "result-banner success";
        els.resultTitle.textContent = "Run succeeded";
        els.resultDetail.textContent =
            "The playbook completed without errors. The full log is below.";
        els.resultTips.replaceChildren();
    } else if (status === "stopped") {
        els.resultBanner.className = "result-banner warn";
        els.resultTitle.textContent = "Run stopped";
        els.resultDetail.textContent =
            "The task was stopped before it finished. You can run it again when ready.";
        els.resultTips.replaceChildren();
    } else if (status === "rejected") {
        els.resultBanner.className = "result-banner warn";
        els.resultTitle.textContent = "Run rejected";
        els.resultDetail.textContent =
            "The task was rejected before execution. Contact a Semaphore administrator if this was unexpected.";
        els.resultTips.replaceChildren();
    } else {
        els.resultBanner.className = "result-banner error";
        els.resultTitle.textContent = "Run failed";
        els.resultDetail.textContent =
            "The playbook did not finish successfully. Try the suggestions below, then check the full log.";
        els.resultTips.replaceChildren();
        failureTips(output).forEach((tip) => {
            const item = document.createElement("li");
            item.textContent = tip;
            els.resultTips.append(item);
        });
    }

    els.resultBanner.classList.remove("hidden");
}

function updateOutputTools() {
    const ready = Boolean(activeTaskId) && els.output.textContent.trim().length > 0;
    els.copyBtn.disabled = !ready;
    els.downloadBtn.disabled = !ready;
}

async function copyLog() {
    try {
        await navigator.clipboard.writeText(els.output.textContent);
        els.copyBtn.textContent = "Copied!";
        setTimeout(() => {
            els.copyBtn.textContent = "Copy log";
        }, 1500);
    } catch {
        showError("The browser blocked copying. Select the log text and copy it manually.");
    }
}

function downloadLog() {
    const blob = new Blob([els.output.textContent], { type: "text/plain;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    const templateName = runInfo && runInfo.templateName ? runInfo.templateName : "task";
    link.href = url;
    link.download = `semaphore-${templateName.replace(/[^a-z0-9_-]+/gi, "-")}-${activeTaskId || "log"}.log`;
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function populateProjects() {
    const previous = state.projectId;
    els.projectSelect.replaceChildren();

    if (!state.projects.length) {
        els.projectSelect.append(new Option("No projects found", ""));
        els.projectSelect.disabled = true;
        return;
    }

    state.projects.forEach((project) => {
        els.projectSelect.append(new Option(project.name, String(project.id)));
    });

    if (previous && state.projects.some((project) => project.id === previous)) {
        els.projectSelect.value = String(previous);
    } else {
        els.projectSelect.value = String(state.projects[0].id);
    }
    els.projectSelect.disabled = taskRunning;
}

function populateExistingInventories(forceTemplate = false) {
    const previous = els.existingInventorySelect.value;
    els.existingInventorySelect.replaceChildren();

    const sorted = [...state.inventories].sort((a, b) => a.name.localeCompare(b.name));
    if (!sorted.length) {
        els.existingInventorySelect.append(new Option("No inventories in this project", ""));
        els.existingInventorySelect.disabled = true;
        return;
    }

    sorted.forEach((inventory) => {
        const kind = inventory.type || "inventory";
        els.existingInventorySelect.append(
            new Option(`${inventory.name} (${kind})`, String(inventory.id))
        );
    });
    els.existingInventorySelect.disabled = false;

    const template = selectedTemplate();
    const templateInventoryId =
        template && template.inventory_id ? String(template.inventory_id) : null;
    let target;
    if (!forceTemplate && previous && sorted.some((inv) => String(inv.id) === previous)) {
        target = previous;
    } else if (templateInventoryId && sorted.some((inv) => String(inv.id) === templateInventoryId)) {
        target = templateInventoryId;
    } else {
        target = String(sorted[0].id);
    }
    els.existingInventorySelect.value = target;
}

function resetRunView() {
    cancelPoll();
    runToken += 1;
    activeTaskId = null;
    taskRunning = false;
    runInfo = null;
    lastOutput = "";
    setStatus("idle");
    renderRunMeta();
    setInitialOutput("Your Ansible output will appear here. Press \u201cRun now\u201d to start.");
    els.stopBtn.disabled = true;
    els.runBtn.disabled = true;
    els.projectSelect.disabled = false;
    els.templateSelect.disabled = true;
    hideResultBanner();
    updateOutputTools();

    // Credentials and custom inventories are project-scoped: never carry them
    // over when the selected project changes.
    const defaultInventoryMode = document.querySelector(
        'input[name="inventory-mode"][value="existing"]'
    );
    if (defaultInventoryMode) defaultInventoryMode.checked = true;
    els.customInventoryBox.classList.add("hidden");
    els.existingInventoryBox.classList.remove("hidden");
    els.templateInventoryBox.classList.remove("hidden");
    if (els.customize) els.customize.open = false;
    if (els.runOptionsDetails) els.runOptionsDetails.open = false;

    els.limitInput.value = "";
    els.debugLevelSelect.value = "0";
    els.inventoryText.value = "";
    els.inventoryText.dataset.templateId = "";
    els.inventoryName.value = "";
    els.credentialSelect.value = "inventory";
    els.newKeyName.value = "";
    els.newKeyLogin.value = "";
    els.newKeyPrivate.value = "";
    els.newKeyPassphrase.value = "";
    els.newPasswordName.value = "";
    els.newPasswordLogin.value = "";
    els.newPasswordPassword.value = "";
    els.sudoSelect.value = "inventory";
    els.newSudoName.value = "";
    els.newSudoLogin.value = "root";
    els.newSudoPassword.value = "";
    updateCredentialUi();
    updateSudoUi();
}

function populateTemplates() {
    const previous = els.templateSelect.value;
    els.templateSelect.replaceChildren();

    if (!state.templates.length) {
        const option = new Option("No task templates found", "");
        els.templateSelect.append(option);
        els.templateSelect.disabled = true;
        els.runBtn.disabled = true;
        return;
    }

    state.templates.forEach((template) => {
        const option = new Option(template.name, String(template.id));
        els.templateSelect.append(option);
    });

    els.templateSelect.disabled = taskRunning;
    const keep = state.templates.some((template) => String(template.id) === previous);
    els.templateSelect.value = keep
        ? previous
        : String(state.templates[0].id);
    els.runBtn.disabled = taskRunning || !canRunTasks();
}

function populateKeys() {
    const previous = els.credentialSelect.value;
    els.keyOptions.replaceChildren();

    state.keys
        .filter((key) => key.type === "ssh" || key.type === "login_password")
        .forEach((key) => {
            els.keyOptions.append(
                new Option(`${key.name} (${KEY_TYPE_LABELS[key.type] || key.type})`, `key:${key.id}`)
            );
        });

    const options = Array.from(els.credentialSelect.options).map((option) => option.value);
    if (options.includes(previous)) {
        els.credentialSelect.value = previous;
    }
    updateCredentialUi();

    const previousSudo = els.sudoSelect.value;
    els.sudoKeyOptions.replaceChildren();
    state.keys
        .filter((key) => key.type === "login_password")
        .forEach((key) => {
            els.sudoKeyOptions.append(new Option(`${key.name} (password)`, `key:${key.id}`));
        });
    const sudoOptions = Array.from(els.sudoSelect.options).map((option) => option.value);
    if (!sudoOptions.includes(previousSudo)) {
        els.sudoSelect.value = "inventory";
    }
    updateSudoUi();
}

function credentialSelection() {
    const value = els.credentialSelect.value;
    if (value.startsWith("key:")) {
        return { mode: "existing", keyId: Number(value.slice(4)) };
    }
    return { mode: value, keyId: null };
}

function sudoSelection() {
    const value = els.sudoSelect.value;
    if (value.startsWith("key:")) {
        return { mode: "existing", keyId: Number(value.slice(4)) };
    }
    return { mode: value, keyId: null };
}

function renderCredentialHint() {
    const inventory = activeBaseInventory();
    const inherited = inventory ? keyById(inventory.ssh_key_id) : null;
    const selection = credentialSelection();

    if (selection.mode === "inventory") {
        els.credentialHint.textContent = inherited
            ? `Uses the login already saved with this inventory: "${inherited.name}".`
            : "The selected inventory has no saved login. The run will start without one.";
    } else if (selection.mode === "none") {
        els.credentialHint.textContent =
            "No login will be used. Only choose this if the servers do not require an SSH key or password.";
    } else if (selection.mode === "existing") {
        const key = keyById(selection.keyId);
        els.credentialHint.textContent = key
            ? `Uses the saved key "${key.name}" for this run.`
            : "The selected key no longer exists. Choose another login.";
    } else if (selection.mode === "new") {
        els.credentialHint.textContent =
            "Creates a new SSH key in Semaphore and uses it for this run.";
    } else if (selection.mode === "new_password") {
        els.credentialHint.textContent =
            "Creates a login/password credential in Semaphore and uses it as the managed-host login for this run.";
    }
}

function updateCredentialUi() {
    const selection = credentialSelection();
    const isNew = selection.mode === "new";
    const isNewPassword = selection.mode === "new_password";
    els.newKeyBox.classList.toggle("hidden", !isNew);
    els.newPasswordBox.classList.toggle("hidden", !isNewPassword);
    if (isNew && !els.newKeyName.value.trim()) {
        els.newKeyName.value = `ui-key-${new Date().toISOString().slice(0, 19).replace(/[-:T]/g, "")}`;
    }
    if (isNewPassword && !els.newPasswordName.value.trim()) {
        els.newPasswordName.value = `ui-password-${new Date().toISOString().slice(0, 19).replace(/[-:T]/g, "")}`;
    }
    renderCredentialHint();
    renderRunPlan();
}

function renderSudoHint() {
    const inventory = activeBaseInventory();
    const inherited = inventory ? keyById(inventory.become_key_id) : null;
    const selection = sudoSelection();

    if (selection.mode === "inventory") {
        els.sudoHint.textContent =
            inherited && inherited.type !== "none"
                ? `Uses the sudo credential saved on this inventory: "${inherited.name}".`
                : "The selected inventory has no sudo password saved; passwordless sudo will be used.";
    } else if (selection.mode === "none") {
        els.sudoHint.textContent =
            "No sudo password will be attached. Use this when the server allows passwordless sudo (or does not need sudo).";
    } else if (selection.mode === "existing") {
        const key = keyById(selection.keyId);
        els.sudoHint.textContent = key
            ? `Uses the saved password key "${key.name}" as the sudo credential. Its login is the sudo user.`
            : "The selected sudo key no longer exists. Choose another or add a new sudo password.";
    } else if (selection.mode === "new") {
        els.sudoHint.textContent =
            "Creates a login/password key in Semaphore and attaches it as this run's sudo credential.";
    }
}

function updateSudoUi() {
    const selection = sudoSelection();
    const isNew = selection.mode === "new";
    els.newSudoBox.classList.toggle("hidden", !isNew);
    if (isNew && !els.newSudoName.value.trim()) {
        els.newSudoName.value = `ui-sudo-${new Date().toISOString().slice(0, 19).replace(/[-:T]/g, "")}`;
    }
    renderSudoHint();
    renderRunPlan();
}

function syncInventoryModeUi() {
    const mode = getInventoryMode();
    const custom = mode === "custom";
    const existing = mode === "existing";
    els.customInventoryBox.classList.toggle("hidden", !custom);
    els.existingInventoryBox.classList.toggle("hidden", !existing);
    els.templateInventoryBox.classList.toggle("hidden", custom);
    if (custom) fillCustomInventory(false);
    renderRunPlan();
}

function setStatus(status) {
    const key = status || "idle";
    els.runStatus.textContent = STATUS_LABELS[key] || key;
    els.runStatus.className = `pill ${STATUS_TONES[key] || "idle"}`;
}

function renderRunMeta() {
    els.runMeta.replaceChildren();
    if (!runInfo) {
        const span = document.createElement("span");
        span.textContent = "No task started yet.";
        els.runMeta.append(span);
        return;
    }

    addMeta("project", runInfo.projectName || `#${runInfo.projectId}`);
    addMeta("task", `#${runInfo.taskId}`);
    addMeta("template", runInfo.templateName);
    addMeta("servers", runInfo.inventoryName || "template's saved servers");
    addMeta("login", runInfo.credential || "saved login");
    addMeta("sudo", runInfo.sudo || "no sudo password");
    const options = runInfo.options || {};
    if (Array.isArray(options.limit) && options.limit.length) {
        addMeta("limit", options.limit.join(","));
    }
    if (Number(options.debug_level) > 0) {
        addMeta("verbosity", `-${"v".repeat(Number(options.debug_level))}`);
    }
    if (runInfo.task && runInfo.task.start) {
        addMeta("started", formatTime(runInfo.task.start));
    }
}

function outputHeader() {
    if (!runInfo) return "";
    const lines = [
        `Project: ${runInfo.projectName || `#${runInfo.projectId}`}`,
        `Task #${runInfo.taskId}  |  ${runInfo.templateName}`,
        `Servers: ${runInfo.inventoryName || "template's saved servers"}`,
        `Login: ${runInfo.credential || "saved login"}`,
        `Sudo: ${runInfo.sudo || "no sudo password"}`,
    ];
    const options = runInfo.options || {};
    if (Array.isArray(options.limit) && options.limit.length) {
        lines.push(`Limit: ${options.limit.join(", ")}`);
    }
    if (Number(options.debug_level) > 0) {
        lines.push(`Verbosity: -${"v".repeat(Number(options.debug_level))}`);
    }
    return `${lines.join("\n")}\n${"-".repeat(72)}\n`;
}

function stripAnsi(text) {
    return String(text)
        .replace(/\u001b\][^\u0007]*(?:\u0007|\u001b\\)/g, "")
        .replace(/\u001b\[[0-?]*[ -/]*[@-~]/g, "");
}

function renderOutput(lines) {
    const clean = stripAnsi(lines.join("\n"))
        .replace(/\r\n/g, "\n")
        .replace(/\r/g, "\n");
    const text = clean.trim()
        ? `${outputHeader()}${clean}`
        : `${outputHeader()}Waiting for the task to produce output...`;

    if (text === lastOutput) return;
    lastOutput = text;
    els.output.textContent = text;

    if (els.autoscroll.checked) {
        els.output.scrollTop = els.output.scrollHeight;
    }
    updateOutputTools();
}

function setInitialOutput(text) {
    lastOutput = "";
    els.output.textContent = text;
    updateOutputTools();
}

function cancelPoll() {
    if (pollTimer !== null) {
        clearTimeout(pollTimer);
        pollTimer = null;
    }
}

function schedulePoll(token, attempt = 0) {
    cancelPoll();
    pollTimer = setTimeout(() => pollRun(token, attempt), 1500);
}

function markSelectedTemplateRun(status) {
    const template = selectedTemplate();
    if (template && runInfo) {
        template.last_task = { id: runInfo.taskId, status };
        renderTemplateMeta();
    }
}

function finishTask(status, outputLines = []) {
    taskRunning = false;
    cancelPoll();
    els.runBtn.disabled = !canRunTasks() || state.templates.length === 0;
    els.stopBtn.disabled = true;
    els.projectSelect.disabled = false;
    els.templateSelect.disabled = state.templates.length === 0;
    setStatus(status);
    showRunResult(status, outputLines);
    markSelectedTemplateRun(status);
    updateOutputTools();
    if (status === "success") {
        clearError();
    }
}

async function pollRun(token, attempt = 0) {
    if (token !== runToken || !activeTaskId || !runInfo) return;

    const taskId = activeTaskId;
    const projectId = runInfo.projectId;
    try {
        const response = await fetch(
            `/api/runs/${taskId}?project_id=${encodeURIComponent(projectId)}`,
            { cache: "no-store" }
        );
        const data = await parseJson(response);
        if (response.status === 401) {
            handleSessionExpired();
            return;
        }
        if (!response.ok) throw new Error(errorMessage(data, response));
        if (token !== runToken) return;

        runInfo.task = data.task;
        setStatus(data.task.status);
        renderRunMeta();
        renderOutput(data.output || []);

        if (data.finished) {
            finishTask(data.task.status, data.output || []);
            return;
        }

        schedulePoll(token, 0);
    } catch (error) {
        if (token !== runToken) return;
        if (attempt < 5) {
            cancelPoll();
            pollTimer = setTimeout(() => pollRun(token, attempt + 1), 1500 + attempt * 500);
            return;
        }
        taskRunning = false;
        els.runBtn.disabled = !canRunTasks() || state.templates.length === 0;
        els.stopBtn.disabled = true;
        els.projectSelect.disabled = false;
        els.templateSelect.disabled = state.templates.length === 0;
        setStatus("error");
        showError(`Lost connection while polling task output: ${error.message}`);
    }
}

async function startRun() {
    if (!state.projectId) {
        showError("Choose a project first.");
        return;
    }
    if (!canRunTasks()) {
        showError(
            "Your Semaphore project role does not allow starting tasks in this project."
        );
        return;
    }

    const template = selectedTemplate();
    if (!template) {
        showError("Choose a task template first.");
        return;
    }

    const inventoryMode = getInventoryMode();
    if (inventoryMode === "custom" && !els.inventoryText.value.trim()) {
        els.customize.open = true;
        showError("Add at least one server to your custom list, or switch back to the template's servers.");
        els.inventoryText.focus();
        return;
    }

    const selectedInv = inventoryMode === "existing" ? selectedExistingInventory() : null;
    if (inventoryMode === "existing" && !selectedInv) {
        els.customize.open = true;
        showError("Choose an existing inventory, or switch back to the template's servers.");
        els.existingInventorySelect.focus();
        return;
    }

    const credential = credentialSelection();
    const sudoSel = sudoSelection();
    if (
        state.permissions &&
        state.permissions.can_manage_resources === false &&
        (inventoryMode === "custom" ||
            credential.mode !== "inventory" ||
            sudoSel.mode !== "inventory")
    ) {
        els.customize.open = true;
        showError(
            "Your Semaphore project role does not allow creating inventories or access keys. " +
                "Keep the template's saved servers, login and sudo (existing inventories can still be reused), " +
                "or ask a Semaphore project Manager/Owner for more access."
        );
        return;
    }
    const newKey =
        credential.mode === "new"
            ? {
                  name: els.newKeyName.value.trim(),
                  login: els.newKeyLogin.value.trim(),
                  private_key: els.newKeyPrivate.value,
                  passphrase: els.newKeyPassphrase.value,
              }
            : null;

    if (credential.mode === "new" && !newKey.private_key.trim()) {
        els.customize.open = true;
        showError("Paste the private key for the new SSH login, or choose an existing login.");
        els.newKeyPrivate.focus();
        return;
    }

    const newPassword =
        credential.mode === "new_password"
            ? {
                  name: els.newPasswordName.value.trim(),
                  login: els.newPasswordLogin.value.trim(),
                  password: els.newPasswordPassword.value,
              }
            : null;
    if (credential.mode === "new_password" && !newPassword.login) {
        els.customize.open = true;
        showError("Enter the username for the new password credential, or choose an existing login.");
        els.newPasswordLogin.focus();
        return;
    }
    if (credential.mode === "new_password" && !newPassword.password) {
        els.customize.open = true;
        showError("Enter the password for the new password credential, or choose an existing login.");
        els.newPasswordPassword.focus();
        return;
    }

    const newSudo =
        sudoSel.mode === "new"
            ? {
                  name: els.newSudoName.value.trim(),
                  login: els.newSudoLogin.value.trim() || "root",
                  password: els.newSudoPassword.value,
              }
            : null;
    if (sudoSel.mode === "new" && !newSudo.password) {
        els.customize.open = true;
        showError("Enter the sudo password for the new sudo credential, or choose an existing sudo credential.");
        els.newSudoPassword.focus();
        return;
    }

    const needsInventoryOverride =
        inventoryMode === "custom" ||
        (inventoryMode === "existing" && selectedInv && selectedInv.id !== template.inventory_id) ||
        credential.mode !== "inventory" ||
        sudoSel.mode !== "inventory";
    if (needsInventoryOverride && template.allow_override_inventory === false) {
        showError(
            "This template does not allow changing servers, login or sudo at run time. " +
                "Enable \u201cAllow override inventory\u201d on the template in Semaphore, or keep the template's saved defaults."
        );
        return;
    }

    const allowLimit = template.allow_override_limit === true;
    const limitItems = allowLimit ? parseLimitInput() : [];
    const allowDebug = template.allow_debug === true;
    const debugLevel = allowDebug ? Number(els.debugLevelSelect.value) || 0 : 0;

    const projectId = state.projectId;
    const projectName = state.project ? state.project.name : `#${projectId}`;
    const payload = {
        project_id: projectId,
        template_id: template.id,
        inventory: {
            mode: inventoryMode,
            inventory_id: selectedInv ? selectedInv.id : null,
            format: els.inventoryFormat.value,
            text: els.inventoryText.value,
            name: els.inventoryName.value.trim(),
        },
        credentials: {
            mode: credential.mode,
            key_id: credential.keyId,
            new_key: newKey,
            new_password: newPassword,
        },
        sudo: {
            mode: sudoSel.mode,
            key_id: sudoSel.keyId,
            new_key: newSudo,
        },
        options: {
            limit: limitItems,
            debug_level: debugLevel,
        },
    };

    cancelPoll();
    runToken += 1;
    const token = runToken;
    activeTaskId = null;
    taskRunning = true;
    runInfo = null;
    clearError();
    hideResultBanner();
    setStatus("starting");
    ensureRunMetaPlaceholder("Submitting run to Semaphore...");
    setInitialOutput("Submitting run to Semaphore...");
    els.runBtn.disabled = true;
    els.stopBtn.disabled = true;
    els.projectSelect.disabled = true;
    els.templateSelect.disabled = true;

    try {
        const response = await fetch("/api/runs", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload),
        });
        const data = await parseJson(response);
        if (response.status === 401) {
            handleSessionExpired();
            return;
        }
        if (!response.ok) throw new Error(errorMessage(data, response));

        activeTaskId = data.task_id;
        runInfo = {
            taskId: data.task_id,
            projectId: (data.project && data.project.id) || projectId,
            projectName: (data.project && data.project.name) || projectName,
            templateName: (data.template && data.template.name) || template.name,
            inventoryName:
                data.inventory_name ||
                (inventoryMode === "template"
                    ? "template's saved servers"
                    : inventoryMode === "existing"
                      ? (selectedInv && selectedInv.name) || "selected inventory"
                      : "custom server list"),
            credential: data.credential || "saved login",
            sudo: data.sudo || "no sudo password",
            options: data.options || {
                limit: limitItems.length ? limitItems : templateLimitValues(template),
                debug_level: debugLevel,
            },
            task: { status: data.status || "waiting" },
        };
        setStatus(data.status || "waiting");
        renderRunMeta();
        setInitialOutput(`${outputHeader()}Waiting for the task to produce output...`);
        updateOutputTools();
        els.stopBtn.disabled = false;
        schedulePoll(token, 0);
    } catch (error) {
        taskRunning = false;
        runInfo = null;
        els.runBtn.disabled = !canRunTasks() || state.templates.length === 0;
        els.stopBtn.disabled = true;
        els.projectSelect.disabled = false;
        els.templateSelect.disabled = state.templates.length === 0;
        setStatus("idle");
        renderRunMeta();
        setInitialOutput("The run could not be started. See the error above the Run now button.");
        showError(`Could not start the run.\n\n${error.message}`);
    }
}

function ensureRunMetaPlaceholder(text) {
    els.runMeta.replaceChildren();
    const span = document.createElement("span");
    span.textContent = text;
    els.runMeta.append(span);
}

async function stopRun() {
    if (!activeTaskId || !taskRunning || !runInfo) return;
    const projectId = runInfo.projectId;
    els.stopBtn.disabled = true;
    try {
        const response = await fetch(
            `/api/runs/${activeTaskId}/stop?project_id=${encodeURIComponent(projectId)}`,
            { method: "POST" }
        );
        const data = await parseJson(response);
        if (response.status === 401) {
            handleSessionExpired();
            return;
        }
        if (!response.ok) throw new Error(errorMessage(data, response));
        setStatus("stopping");
    } catch (error) {
        els.stopBtn.disabled = false;
        showError(error.message);
    }
}

async function loadState(projectId = state.projectId, allowFallback = true) {
    els.refreshBtn.disabled = true;
    els.projectSelect.disabled = true;
    try {
        const query = projectId ? `?project_id=${encodeURIComponent(projectId)}` : "";
        const response = await fetch(`/api/state${query}`, { cache: "no-store" });
        const data = await parseJson(response);
        if (!response.ok) {
            const error = new Error(errorMessage(data, response));
            error.status = response.status;
            throw error;
        }

        const previousProjectId = state.projectId;
        state.projects = data.projects || [];
        state.project = data.project || null;
        state.projectId = state.project ? state.project.id : null;
        const projectChanged = previousProjectId !== state.projectId;
        state.templates = data.templates || [];
        state.inventories = data.inventories || [];
        state.keys = data.keys || [];
        state.repositories = data.repositories || [];
        state.semaphoreUrl = data.semaphore_url || "";
        state.permissions = data.permissions || null;
        state.templates.sort((a, b) => a.name.localeCompare(b.name));

        els.projectBadge.textContent = state.project ? state.project.name : "project";
        setConnection(
            true,
            `${state.project ? state.project.name : "Semaphore"} - ${prettyHost(state.semaphoreUrl)}`
        );
        els.semaphoreLink.href = state.semaphoreUrl;

        populateProjects();
        populateTemplates();
        populateExistingInventories(projectChanged || !loadedOnce);
        populateKeys();
        renderSelectedTemplate(!loadedOnce);
        loadedOnce = true;
        localStorage.setItem(PROJECT_STORAGE_KEY, String(state.projectId));
        els.runBtn.disabled =
            taskRunning || !state.templates.length || !canRunTasks();

        if (!state.templates.length) {
            showError(
                `No task templates were found in project "${state.project ? state.project.name : state.projectId}". ` +
                    "Create one in Semaphore or choose another project."
            );
        } else {
            clearError();
        }
        renderRunMeta();
    } catch (error) {
        if (error.status === 401) {
            handleSessionExpired();
            return;
        }
        if (projectId && error.status === 404 && allowFallback) {
            // The remembered project was deleted: fall back to the default.
            localStorage.removeItem(PROJECT_STORAGE_KEY);
            return loadState(null, false);
        }
        if (error.status === 403) {
            showError(`Permission denied.\n\n${error.message}`);
            return;
        }

        setConnection(false, "Semaphore unavailable");
        els.projectBadge.textContent = "offline";
        els.templateSelect.disabled = true;
        els.runBtn.disabled = true;
        if (state.projectId) {
            els.projectSelect.value = String(state.projectId);
        }
        showError(
            `${error.message}\n\nStart the stack with "docker compose up -d" and seed it with "python scripts/bootstrap_semaphore.py".`
        );
    } finally {
        els.refreshBtn.disabled = false;
        if (state.projects.length) {
            els.projectSelect.disabled = taskRunning;
        }
    }
}

els.projectSelect.addEventListener("change", async () => {
    if (taskRunning) return;
    const projectId = Number(els.projectSelect.value) || null;
    resetRunView();
    await loadState(projectId);
});

els.templateSelect.addEventListener("change", () => {
    clearError();
    hideResultBanner();
    // Run options are template-specific: start from clean defaults.
    els.limitInput.value = "";
    els.debugLevelSelect.value = "0";
    // Default the existing-inventory picker to the newly selected template's
    // inventory; the user can still pick a different project inventory.
    populateExistingInventories(true);
    renderSelectedTemplate(true);
});

document.querySelectorAll('input[name="inventory-mode"]').forEach((input) => {
    input.addEventListener("change", () => {
        syncInventoryModeUi();
        renderTemplateInventory();
        renderCredentialHint();
        updateSudoUi();
    });
});

els.existingInventorySelect.addEventListener("change", () => {
    renderTemplateInventory();
    renderCredentialHint();
    updateSudoUi();
});
els.credentialSelect.addEventListener("change", updateCredentialUi);
els.sudoSelect.addEventListener("change", updateSudoUi);
els.loginBtn.addEventListener("click", doLogin);
els.loginUsername.addEventListener("keydown", (event) => {
    if (event.key === "Enter") {
        event.preventDefault();
        doLogin();
    }
});
els.loginPassword.addEventListener("keydown", (event) => {
    if (event.key === "Enter") {
        event.preventDefault();
        doLogin();
    }
});
els.logoutBtn.addEventListener("click", doLogout);
els.refreshBtn.addEventListener("click", () => loadState(state.projectId));
els.runBtn.addEventListener("click", startRun);
els.stopBtn.addEventListener("click", stopRun);
els.resetInventoryBtn.addEventListener("click", () => {
    const existingMode = document.querySelector(
        'input[name="inventory-mode"][value="existing"]'
    );
    if (existingMode) existingMode.checked = true;
    populateExistingInventories(true);
    syncInventoryModeUi();
    renderTemplateInventory();
    renderCredentialHint();
    updateSudoUi();
    clearError();
});
els.inventoryText.addEventListener("input", renderRunPlan);
els.inventoryFormat.addEventListener("change", renderRunPlan);
els.newKeyName.addEventListener("input", renderRunPlan);
els.newPasswordName.addEventListener("input", renderRunPlan);
els.newPasswordLogin.addEventListener("input", renderRunPlan);
els.newSudoName.addEventListener("input", renderRunPlan);
els.limitInput.addEventListener("input", renderRunPlan);
els.debugLevelSelect.addEventListener("change", renderRunPlan);
els.copyBtn.addEventListener("click", copyLog);
els.downloadBtn.addEventListener("click", downloadLog);
els.autoscroll.addEventListener("change", () => {
    if (els.autoscroll.checked) {
        els.output.scrollTop = els.output.scrollHeight;
    }
});

document.addEventListener("keydown", (event) => {
    if ((event.ctrlKey || event.metaKey) && event.key === "Enter" && !els.runBtn.disabled) {
        event.preventDefault();
        startRun();
    }
});

initAuth();
