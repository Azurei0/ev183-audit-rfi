const els = {
    connectionDot: document.getElementById("connection-dot"),
    connectionText: document.getElementById("connection-text"),
    semaphoreLink: document.getElementById("semaphore-link"),
    refreshBtn: document.getElementById("refresh-btn"),
    projectBadge: document.getElementById("project-badge"),
    projectSelect: document.getElementById("project-select"),
    templateSelect: document.getElementById("template-select"),
    templateMeta: document.getElementById("template-meta"),
    planServers: document.getElementById("plan-servers"),
    planLogin: document.getElementById("plan-login"),
    planSudo: document.getElementById("plan-sudo"),
    planVaultRow: document.getElementById("plan-vault-row"),
    planVault: document.getElementById("plan-vault"),
    planLimitRow: document.getElementById("plan-limit-row"),
    planLimit: document.getElementById("plan-limit"),
    planVerbosityRow: document.getElementById("plan-verbosity-row"),
    planVerbosity: document.getElementById("plan-verbosity"),
    planPlaybook: document.getElementById("plan-playbook"),
    runNote: document.getElementById("run-note"),
    customize: document.getElementById("customize"),
    vaultDetails: document.getElementById("vault-options"),
    vaultOptIn: document.getElementById("vault-opt-in"),
    vaultName: document.getElementById("vault-name"),
    vaultCredentialSelect: document.getElementById("vault-credential-select"),
    vaultKeyOptions: document.getElementById("vault-key-options"),
    newVaultKeyBox: document.getElementById("new-vault-key-box"),
    newVaultName: document.getElementById("new-vault-name"),
    newVaultPassword: document.getElementById("new-vault-password"),
    newVaultBtn: document.getElementById("new-vault-btn"),
    saveVaultBtn: document.getElementById("save-vault-btn"),
    vaultHint: document.getElementById("vault-hint"),
    vaultStatus: document.getElementById("vault-status"),
    vaultFileSelect: document.getElementById("vault-file-select"),
    vaultFileId: document.getElementById("vault-file-id"),
    vaultFilePath: document.getElementById("vault-file-path"),
    vaultFilePassword: document.getElementById("vault-file-password"),
    loadVaultFileBtn: document.getElementById("load-vault-file-btn"),
    saveVaultFileBtn: document.getElementById("save-vault-file-btn"),
    newVaultFileBtn: document.getElementById("new-vault-file-btn"),
    vaultFileContent: document.getElementById("vault-file-content"),
    vaultFileHint: document.getElementById("vault-file-hint"),
    vaultFileStatus: document.getElementById("vault-file-status"),
    templateVaultList: document.getElementById("template-vault-list"),
    templateVaultEmpty: document.getElementById("template-vault-empty"),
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
    vaultFiles: [],
    semaphoreUrl: "",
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
let vaultOptInEnabled = false;
let selectedVaultTemplateId = null;
let selectedVaultNames = new Set();
let vaultFileEditing = { mode: "new", loadedPath: null };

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

function vaultLabel(vault) {
    if (!vault) return "";
    const name = vault.name || "default";
    if (vault.type === "script") {
        return `${name} (script ${vault.script || "?"})`;
    }
    const credential =
        vault.credential ||
        (vault.vault_key_id ? `key #${vault.vault_key_id}` : "missing credential");
    return `${name} (${credential})`;
}

function vaultIdLabel(value) {
    const cleaned = String(value || "").trim().toLowerCase();
    return cleaned && cleaned !== "default" ? cleaned : "default";
}

function ensureVaultSelection(template) {
    const labels = new Set(
        (template && Array.isArray(template.vaults) ? template.vaults : []).map(
            (vault) => vaultIdLabel(vault.name || "default")
        )
    );
    if (!template) {
        selectedVaultTemplateId = null;
        selectedVaultNames = new Set();
        return selectedVaultNames;
    }
    if (selectedVaultTemplateId !== template.id) {
        selectedVaultTemplateId = template.id;
        selectedVaultNames = new Set();
    } else {
        for (const label of Array.from(selectedVaultNames)) {
            if (!labels.has(label)) selectedVaultNames.delete(label);
        }
    }
    return selectedVaultNames;
}

function enableVaultOptIn(selectAll = false) {
    const template = selectedTemplate();
    vaultOptInEnabled = true;
    if (els.vaultOptIn) els.vaultOptIn.checked = true;
    if (selectAll) {
        selectedVaultNames = new Set(
            (template && Array.isArray(template.vaults) ? template.vaults : []).map(
                (vault) => vaultIdLabel(vault.name || "default")
            )
        );
    }
}

function resetVaultSelection() {
    vaultOptInEnabled = false;
    if (els.vaultOptIn) els.vaultOptIn.checked = false;
    selectedVaultTemplateId = null;
    selectedVaultNames = new Set();
}

function vaultSelection() {
    const value = els.vaultCredentialSelect.value;
    if (value.startsWith("key:")) {
        return { mode: "existing", keyId: Number(value.slice(4)) };
    }
    if (value === "new") {
        return { mode: "new", keyId: null };
    }
    return { mode: "none", keyId: null };
}

function vaultDraft() {
    const selection = vaultSelection();
    if (selection.mode === "none") return { vault: null };
    if (selection.mode === "existing") {
        const key = keyById(selection.keyId);
        if (!key || key.type !== "login_password") {
            return {
                error:
                    "The selected vault credential is missing or not a password key. Choose another or create a new one.",
                focus: els.vaultCredentialSelect,
            };
        }
        return {
            vault: {
                name: els.vaultName.value.trim(),
                key_id: key.id,
                new_credential: null,
            },
        };
    }
    if (!els.newVaultPassword.value) {
        return {
            error:
                "Enter a password for the new vault credential, or choose an existing one.",
            focus: els.newVaultPassword,
        };
    }
    return {
        vault: {
            name: els.vaultName.value.trim(),
            key_id: null,
            new_credential: {
                name: els.newVaultName.value.trim(),
                password: els.newVaultPassword.value,
            },
        },
    };
}

function vaultDraftLabel() {
    const selection = vaultSelection();
    if (selection.mode === "none") return "";
    const vaultId = els.vaultName.value.trim().toLowerCase() || "default";
    if (selection.mode === "existing") {
        const key = keyById(selection.keyId);
        return `${vaultId} (${key ? key.name : "unknown credential"})`;
    }
    const name = els.newVaultName.value.trim();
    return `${vaultId} (${name ? `new credential: ${name}` : "new credential"})`;
}

function setVaultStatus(message) {
    els.vaultStatus.textContent = message || "";
    els.vaultStatus.classList.toggle("hidden", !message);
}

function renderTemplateVaults() {
    const template = selectedTemplate();
    const vaults = template && Array.isArray(template.vaults) ? template.vaults : [];
    const selection = ensureVaultSelection(template);
    const isAnsible = Boolean(template && (template.app || "ansible") === "ansible");
    els.templateVaultList.replaceChildren();
    els.templateVaultEmpty.classList.toggle("hidden", vaults.length > 0);
    vaults.forEach((vault) => {
        const labelName = vaultIdLabel(vault.name || "default");
        const row = document.createElement("div");
        row.className = "info-row";
        const label = document.createElement("label");
        label.className = "vault-check";
        const checkbox = document.createElement("input");
        checkbox.type = "checkbox";
        checkbox.checked = vaultOptInEnabled && selection.has(labelName);
        checkbox.disabled = !isAnsible || taskRunning;
        checkbox.dataset.vaultName = labelName;
        checkbox.addEventListener("change", () => {
            if (checkbox.checked) {
                if (!vaultOptInEnabled) {
                    vaultOptInEnabled = true;
                    if (els.vaultOptIn) els.vaultOptIn.checked = true;
                    selectedVaultNames = new Set();
                }
                selectedVaultNames.add(labelName);
            } else {
                selectedVaultNames.delete(labelName);
            }
            setVaultStatus("");
            renderVaultHint();
            renderRunPlan();
        });
        const name = document.createElement("span");
        name.textContent = labelName;
        label.append(checkbox, name);
        const value = document.createElement("span");
        value.textContent =
            vault.type === "script"
                ? `client script: ${vault.script || "?"}`
                : vault.credential ||
                  (vault.vault_key_id
                      ? `key #${vault.vault_key_id}`
                      : "missing credential");
        row.append(label, value);
        els.templateVaultList.append(row);
    });
}

function renderVaultHint() {
    const template = selectedTemplate();
    const selection = vaultSelection();
    if (!template) {
        els.vaultHint.textContent = "Choose a task template first.";
        return;
    }
    if ((template.app || "ansible") !== "ansible") {
        els.vaultHint.textContent = "Ansible Vault is available for Ansible templates only.";
        return;
    }
    if (!vaultOptInEnabled) {
        els.vaultHint.textContent =
            "Ansible Vault is off for this task (opt-in). Tick “Use Ansible Vault for this task” or click + New vault to opt in.";
        return;
    }
    const templateVaults = Array.isArray(template.vaults) ? template.vaults : [];
    const selectedLabels = ensureVaultSelection(template);
    const selectedCount = templateVaults.filter((vault) =>
        selectedLabels.has(vaultIdLabel(vault.name || "default"))
    ).length;
    if (selection.mode === "none") {
        if (!templateVaults.length) {
            els.vaultHint.textContent =
                "No vaults yet. Click + New vault (or Create vault in Semaphore) to add one; it will be selected for this task.";
        } else if (selectedCount === templateVaults.length) {
            els.vaultHint.textContent =
                `All ${templateVaults.length} template vault(s) are selected for this task. ` +
                "Untick any you do not want, or create another vault below.";
        } else {
            els.vaultHint.textContent =
                `${selectedCount} of ${templateVaults.length} template vault(s) selected. ` +
                "Run now updates this template to use only the selected vaults before starting the task.";
        }
    } else if (selection.mode === "existing") {
        const key = keyById(selection.keyId);
        els.vaultHint.textContent = key
            ? `Adds or updates vault "${vaultIdLabel(els.vaultName.value)}" using password key "${key.name}". ` +
              "It is included in this task's vault selection; use Run now or Create vault in Semaphore."
            : "The selected vault credential no longer exists. Choose another or create a new one.";
    } else {
        els.vaultHint.textContent =
            "Creates a new login/password key and adds or updates the vault. " +
            "It is included in this task's vault selection; use Run now or Create vault in Semaphore.";
    }
}

function updateVaultUi() {
    const template = selectedTemplate();
    const isAnsible = Boolean(template && (template.app || "ansible") === "ansible");
    const selection = vaultSelection();
    const isNew = selection.mode === "new";
    const active = selection.mode !== "none";
    const locked = taskRunning;
    els.vaultOptIn.checked = vaultOptInEnabled;
    els.vaultOptIn.disabled = !isAnsible || locked;
    els.vaultCredentialSelect.disabled = !isAnsible || locked;
    els.vaultName.disabled = !isAnsible || !active || locked;
    els.newVaultKeyBox.classList.toggle("hidden", !isNew);
    if (isNew && !els.newVaultName.value.trim()) {
        els.newVaultName.value = `ui-vault-${new Date().toISOString().slice(0, 19).replace(/[-:T]/g, "")}`;
    }
    els.newVaultBtn.disabled = !isAnsible || locked;
    els.saveVaultBtn.disabled = !isAnsible || locked;
    renderVaultHint();
    renderTemplateVaults();
    renderRunPlan();
    updateVaultFileUi();
}

function setVaultFileStatus(message) {
    els.vaultFileStatus.textContent = message || "";
    els.vaultFileStatus.classList.toggle("hidden", !message);
}

function populateVaultFiles() {
    const previous = els.vaultFileSelect.value || "__new__";
    els.vaultFileSelect.replaceChildren();
    els.vaultFileSelect.append(new Option("+ New vault file", "__new__"));
    (state.vaultFiles || []).forEach((file) => {
        const vaultId = file.vault_id || "default";
        els.vaultFileSelect.append(
            new Option(`${file.path} (vault ID: ${vaultId})`, file.path)
        );
    });
    const options = Array.from(els.vaultFileSelect.options).map(
        (option) => option.value
    );
    if (options.includes(previous)) {
        els.vaultFileSelect.value = previous;
    } else {
        els.vaultFileSelect.value = "__new__";
        if (vaultFileEditing.mode !== "new") {
            vaultFileEditing = { mode: "new", loadedPath: null };
        }
    }
}

function updateVaultFileUi() {
    const locked = taskRunning;
    const isExisting = vaultFileEditing.mode !== "new";
    const hasSelectedExisting =
        isExisting &&
        els.vaultFileSelect.value &&
        els.vaultFileSelect.value !== "__new__";
    els.vaultFileSelect.disabled = locked;
    els.vaultFileId.disabled = locked;
    els.vaultFilePath.disabled = locked || isExisting;
    els.vaultFilePath.readOnly = isExisting;
    els.vaultFilePassword.disabled = locked;
    els.vaultFileContent.disabled = locked;
    els.loadVaultFileBtn.disabled = locked || !hasSelectedExisting;
    els.saveVaultFileBtn.disabled =
        locked || vaultFileEditing.mode === "existing-unloaded";
    els.newVaultFileBtn.disabled = locked;
    if (vaultFileEditing.mode === "new") {
        els.vaultFileHint.textContent =
            "Enter a new path (relative to the repository), vault ID, password and YAML content, then click Save encrypted file. The plaintext is encrypted before it is written.";
    } else if (vaultFileEditing.mode === "existing-unloaded") {
        els.vaultFileHint.textContent =
            "Enter the vault password and click Load / Decrypt to view and edit this file's content.";
    } else {
        els.vaultFileHint.textContent =
            "File decrypted in the editor. Change the YAML or vault ID, then click Save encrypted file to re-encrypt and overwrite it.";
    }
}

function startNewVaultFile() {
    els.vaultFileSelect.value = "__new__";
    els.vaultFilePath.value = "";
    els.vaultFileId.value = "";
    els.vaultFileContent.value = "";
    vaultFileEditing = { mode: "new", loadedPath: null };
    setVaultFileStatus("");
    clearError();
    updateVaultFileUi();
    els.vaultFilePath.focus();
}

async function loadVaultFile() {
    if (taskRunning) return;
    const path = els.vaultFileSelect.value;
    if (!path || path === "__new__") {
        showError("Select an existing vault file first, or use + New file.");
        return;
    }
    const password = els.vaultFilePassword.value;
    if (!password) {
        showError("Enter the vault password to decrypt the file.");
        els.vaultFilePassword.focus();
        return;
    }
    clearError();
    setVaultFileStatus("");
    els.loadVaultFileBtn.disabled = true;
    try {
        const response = await fetch("/api/vault-files/read", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ path, password }),
        });
        const data = await parseJson(response);
        if (!response.ok) throw new Error(errorMessage(data, response));
        els.vaultFilePath.value = data.path;
        els.vaultFileId.value =
            data.vault_id && data.vault_id !== "default" ? data.vault_id : "";
        els.vaultFileContent.value = data.content;
        vaultFileEditing = { mode: "existing-loaded", loadedPath: data.path };
        setVaultFileStatus(
            `Loaded and decrypted ${data.path}. Edit the content, then click Save encrypted file.`
        );
    } catch (error) {
        els.vaultDetails.open = true;
        showError(`Could not open the vault file.\n\n${error.message}`);
    } finally {
        updateVaultFileUi();
    }
}

async function saveVaultFile() {
    if (taskRunning) return;
    const path = els.vaultFilePath.value.trim();
    if (!path) {
        showError(
            "Enter a vault file path relative to the repository (for example vault-demo-secrets.yml)."
        );
        els.vaultFilePath.focus();
        return;
    }
    const password = els.vaultFilePassword.value;
    if (!password) {
        showError("Enter the vault password to encrypt the file.");
        els.vaultFilePassword.focus();
        return;
    }
    const content = els.vaultFileContent.value;
    if (!content.trim()) {
        showError("Enter the YAML content to encrypt.");
        els.vaultFileContent.focus();
        return;
    }
    const overwrite =
        vaultFileEditing.mode === "existing-loaded" &&
        vaultFileEditing.loadedPath === path;
    clearError();
    setVaultFileStatus("");
    els.saveVaultFileBtn.disabled = true;
    els.saveVaultFileBtn.textContent = "Encrypting...";
    try {
        const response = await fetch("/api/vault-files/write", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                path,
                vault_id: els.vaultFileId.value.trim(),
                password,
                content,
                overwrite,
            }),
        });
        const data = await parseJson(response);
        if (!response.ok) throw new Error(errorMessage(data, response));
        state.vaultFiles = data.files || [];
        populateVaultFiles();
        els.vaultFileSelect.value = data.path;
        els.vaultFilePath.value = data.path;
        els.vaultFileId.value =
            data.vault_id && data.vault_id !== "default" ? data.vault_id : "";
        vaultFileEditing = { mode: "existing-loaded", loadedPath: data.path };
        setVaultFileStatus(
            `Saved encrypted vault file ${data.path} (vault ID: ${data.vault_id}).`
        );
    } catch (error) {
        els.vaultDetails.open = true;
        showError(`Could not save the vault file.\n\n${error.message}`);
    } finally {
        els.saveVaultFileBtn.textContent = "Save encrypted file";
        updateVaultFileUi();
    }
}

function startNewVault() {
    if (taskRunning) return;
    const template = selectedTemplate();
    if (!template || (template.app || "ansible") !== "ansible") {
        showError("Choose an Ansible template first.");
        return;
    }
    els.vaultDetails.open = true;
    if (!vaultOptInEnabled) enableVaultOptIn(true);
    els.vaultCredentialSelect.value = "new";
    clearError();
    setVaultStatus("");
    updateVaultUi();
    els.vaultName.value = "";
    els.newVaultPassword.focus();
    renderRunPlan();
}

function resetVaultForm() {
    els.vaultCredentialSelect.value = "none";
    els.vaultName.value = "";
    els.newVaultName.value = "";
    els.newVaultPassword.value = "";
    setVaultStatus("");
    updateVaultUi();
}

function populateVaultKeyOptions() {
    const previous = els.vaultCredentialSelect.value;
    els.vaultKeyOptions.replaceChildren();
    state.keys
        .filter((key) => key.type === "login_password")
        .forEach((key) => {
            els.vaultKeyOptions.append(
                new Option(`${key.name} (password)`, `key:${key.id}`)
            );
        });
    const options = Array.from(els.vaultCredentialSelect.options).map(
        (option) => option.value
    );
    if (!options.includes(previous)) {
        els.vaultCredentialSelect.value = "none";
    }
}

function registerVaultCredential(created) {
    if (!created || !created.id) return;
    if (!state.keys.some((key) => key.id === created.id)) {
        state.keys.push(created);
    }
    populateVaultKeyOptions();
}

function applyVaultResult(data, template, attachLabel = null) {
    const selection = ensureVaultSelection(template);
    if (template && Array.isArray(data.vaults)) {
        template.vaults = data.vaults;
    }
    const labels = new Set(
        (template && Array.isArray(template.vaults) ? template.vaults : []).map(
            (vault) => vaultIdLabel(vault.name || "default")
        )
    );
    for (const label of Array.from(selection)) {
        if (!labels.has(label)) selection.delete(label);
    }
    if (attachLabel != null) {
        const label = vaultIdLabel(attachLabel);
        if (labels.has(label)) selection.add(label);
    }
    registerVaultCredential(data.created_vault_credential);
    renderTemplateMeta();
    renderTemplateVaults();
}

async function saveVault() {
    if (taskRunning) return;
    const template = selectedTemplate();
    if (!template) {
        showError("Choose a task template first.");
        return;
    }
    const draft = vaultDraft();
    if (draft.error) {
        els.vaultDetails.open = true;
        showError(draft.error);
        if (draft.focus) draft.focus.focus();
        return;
    }
    if (!draft.vault) {
        els.vaultDetails.open = true;
        els.vaultCredentialSelect.value = "new";
        updateVaultUi();
        showError(
            "Enter a vault password to create a new vault, or choose an existing password credential."
        );
        els.newVaultPassword.focus();
        return;
    }

    clearError();
    setVaultStatus("");
    els.saveVaultBtn.disabled = true;
    els.saveVaultBtn.textContent = "Creating...";
    try {
        const response = await fetch("/api/vaults", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                project_id: state.projectId,
                template_id: template.id,
                vault: draft.vault,
            }),
        });
        const data = await parseJson(response);
        if (!response.ok) throw new Error(errorMessage(data, response));
        if (!vaultOptInEnabled) {
            vaultOptInEnabled = true;
            els.vaultOptIn.checked = true;
            selectedVaultNames = new Set();
        }
        applyVaultResult(data, template, draft.vault.name);
        resetVaultForm();
        setVaultStatus(
            "Vault created in Semaphore and selected for this task. It is saved on the template for future runs too."
        );
    } catch (error) {
        els.vaultDetails.open = true;
        showError(`Could not create the vault.\n\n${error.message}`);
    } finally {
        els.saveVaultBtn.textContent = "Create vault in Semaphore";
        updateVaultUi();
    }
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
    const vaults = Array.isArray(template.vaults) ? template.vaults : [];
    if (vaults.length) {
        addChip(
            `vault ${vaults.map((vault) => vault.name || "default").join(", ")}`
        );
    }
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
    updateVaultUi();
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
        els.planVault.textContent = "\u2014";
        els.planLimit.textContent = "\u2014";
        els.planVerbosity.textContent = "\u2014";
        els.planPlaybook.textContent = "\u2014";
        els.planServers.classList.remove("warn");
        els.planLogin.classList.remove("warn");
        els.planSudo.classList.remove("warn");
        els.planVaultRow.classList.add("hidden");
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

    const templateVaults = Array.isArray(template.vaults) ? template.vaults : [];
    const selectedVaultLabels = ensureVaultSelection(template);
    const selectedTemplateVaults = vaultOptInEnabled
        ? templateVaults.filter((vault) =>
              selectedVaultLabels.has(vaultIdLabel(vault.name || "default"))
          )
        : [];
    const vaultParts = selectedTemplateVaults.map(vaultLabel);
    const pendingVault = vaultOptInEnabled ? vaultDraftLabel() : "";
    if (pendingVault) {
        const pendingId = vaultIdLabel(els.vaultName.value);
        const existingIndex = selectedTemplateVaults.findIndex(
            (vault) => vaultIdLabel(vault.name || "default") === pendingId
        );
        if (existingIndex >= 0) {
            vaultParts[existingIndex] = pendingVault;
        } else {
            vaultParts.push(pendingVault);
        }
    }
    if (vaultParts.length) {
        els.planVault.textContent = vaultParts.join(", ");
        els.planVaultRow.classList.remove("hidden");
    } else {
        els.planVaultRow.classList.add("hidden");
    }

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

    const usingCustomSelections =
        inventoryMode === "custom" ||
        selection.mode !== "inventory" ||
        sudoSel.mode !== "inventory" ||
        vaultSelection().mode !== "none" ||
        (vaultOptInEnabled &&
            selectedTemplateVaults.length !== templateVaults.length) ||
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
    if (/vault|decrypt/i.test(text)) {
        tips.push(
            "The playbook may need an Ansible Vault password. Open \u201cAnsible Vault\u201d, add the matching vault ID and password credential, then run again."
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
    if (els.vaultDetails) els.vaultDetails.open = false;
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
    els.sudoSelect.value = "inventory";
    els.newSudoName.value = "";
    els.newSudoLogin.value = "root";
    els.newSudoPassword.value = "";
    updateCredentialUi();
    updateSudoUi();
    resetVaultSelection();
    resetVaultForm();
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
    els.runBtn.disabled = taskRunning;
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

    populateVaultKeyOptions();
    updateVaultUi();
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
    }
}

function updateCredentialUi() {
    const selection = credentialSelection();
    const isNew = selection.mode === "new";
    els.newKeyBox.classList.toggle("hidden", !isNew);
    if (isNew && !els.newKeyName.value.trim()) {
        els.newKeyName.value = `ui-key-${new Date().toISOString().slice(0, 19).replace(/[-:T]/g, "")}`;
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
    if (Array.isArray(runInfo.vaults) && runInfo.vaults.length) {
        addMeta("vault", runInfo.vaults.map(vaultLabel).join(", "));
    }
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
    if (Array.isArray(runInfo.vaults) && runInfo.vaults.length) {
        lines.push(`Vault: ${runInfo.vaults.map(vaultLabel).join(", ")}`);
    }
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
    els.runBtn.disabled = false;
    els.stopBtn.disabled = true;
    els.projectSelect.disabled = false;
    els.templateSelect.disabled = state.templates.length === 0;
    setStatus(status);
    showRunResult(status, outputLines);
    markSelectedTemplateRun(status);
    updateVaultUi();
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
        els.runBtn.disabled = false;
        els.stopBtn.disabled = true;
        els.projectSelect.disabled = false;
        els.templateSelect.disabled = state.templates.length === 0;
        setStatus("error");
        updateVaultUi();
        showError(`Lost connection while polling task output: ${error.message}`);
    }
}

async function startRun() {
    if (!state.projectId) {
        showError("Choose a project first.");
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

    const sudoSel = sudoSelection();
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

    const vaultResult = vaultOptInEnabled ? vaultDraft() : { vault: null };
    if (vaultResult.error) {
        els.vaultDetails.open = true;
        showError(vaultResult.error);
        if (vaultResult.focus) vaultResult.focus.focus();
        return;
    }
    const vault = vaultOptInEnabled ? vaultResult.vault : null;
    if (vault && (template.app || "ansible") !== "ansible") {
        els.vaultDetails.open = true;
        showError("Ansible Vault can only be used with Ansible templates.");
        return;
    }
    const templateVaults = Array.isArray(template.vaults) ? template.vaults : [];
    const selectedVaultLabels = ensureVaultSelection(template);
    const selectedTemplateVaultNames = vaultOptInEnabled
        ? templateVaults
              .map((item) => vaultIdLabel(item.name || "default"))
              .filter((label) => selectedVaultLabels.has(label))
        : [];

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
        },
        sudo: {
            mode: sudoSel.mode,
            key_id: sudoSel.keyId,
            new_key: newSudo,
        },
        vault,
        selected_vaults: selectedTemplateVaultNames,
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
    updateVaultUi();

    try {
        const response = await fetch("/api/runs", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload),
        });
        const data = await parseJson(response);
        if (!response.ok) throw new Error(errorMessage(data, response));

        if (Array.isArray(data.template_vaults)) {
            template.vaults = data.template_vaults;
        } else if (Array.isArray(data.vaults)) {
            template.vaults = data.vaults;
        }
        selectedVaultTemplateId = template.id;
        selectedVaultNames = vaultOptInEnabled
            ? new Set(
                  (data.vaults || []).map((vaultItem) =>
                      vaultIdLabel(vaultItem.name || "default")
                  )
              )
            : new Set();
        registerVaultCredential(data.created_vault_credential);
        resetVaultForm();
        renderTemplateMeta();
        renderTemplateVaults();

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
            vaults: Array.isArray(data.vaults) ? data.vaults : [],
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
        els.runBtn.disabled = false;
        els.stopBtn.disabled = true;
        els.projectSelect.disabled = false;
        els.templateSelect.disabled = state.templates.length === 0;
        setStatus("idle");
        updateVaultUi();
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
        state.vaultFiles = data.vault_files || [];
        state.semaphoreUrl = data.semaphore_url || "";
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
        populateVaultFiles();
        updateVaultFileUi();
        renderSelectedTemplate(!loadedOnce);
        loadedOnce = true;
        localStorage.setItem(PROJECT_STORAGE_KEY, String(state.projectId));
        els.runBtn.disabled = taskRunning || !state.templates.length;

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
        if (projectId && error.status === 404 && allowFallback) {
            // The remembered project was deleted: fall back to the default.
            localStorage.removeItem(PROJECT_STORAGE_KEY);
            return loadState(null, false);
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
    // Vault edits are template-specific: reset the add-vault form and start
    // with all of the newly selected template's vaults ticked for the task.
    resetVaultSelection();
    resetVaultForm();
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
els.vaultCredentialSelect.addEventListener("change", () => {
    if (vaultSelection().mode !== "none" && !vaultOptInEnabled) {
        enableVaultOptIn(true);
    }
    updateVaultUi();
});
els.vaultOptIn.addEventListener("change", () => {
    if (els.vaultOptIn.checked) {
        enableVaultOptIn(true);
    } else {
        vaultOptInEnabled = false;
        selectedVaultNames = new Set();
        els.vaultCredentialSelect.value = "none";
        els.vaultName.value = "";
        setVaultStatus("");
    }
    clearError();
    updateVaultUi();
});
els.newVaultBtn.addEventListener("click", startNewVault);
els.vaultFileSelect.addEventListener("change", () => {
    const value = els.vaultFileSelect.value;
    clearError();
    setVaultFileStatus("");
    if (!value || value === "__new__") {
        startNewVaultFile();
        return;
    }
    const file = (state.vaultFiles || []).find((item) => item.path === value);
    els.vaultFilePath.value = value;
    els.vaultFileId.value =
        file && file.vault_id && file.vault_id !== "default" ? file.vault_id : "";
    els.vaultFileContent.value = "";
    vaultFileEditing = { mode: "existing-unloaded", loadedPath: null };
    updateVaultFileUi();
    els.vaultFilePassword.focus();
});
els.newVaultFileBtn.addEventListener("click", startNewVaultFile);
els.loadVaultFileBtn.addEventListener("click", loadVaultFile);
els.saveVaultFileBtn.addEventListener("click", saveVaultFile);
els.vaultFilePath.addEventListener("input", () => {
    if (vaultFileEditing.mode !== "new") {
        vaultFileEditing = { mode: "new", loadedPath: null };
        updateVaultFileUi();
    }
    setVaultFileStatus("");
});
els.vaultFileId.addEventListener("input", () => setVaultFileStatus(""));
els.vaultFilePassword.addEventListener("input", () => setVaultFileStatus(""));
els.vaultFileContent.addEventListener("input", () => setVaultFileStatus(""));
els.vaultName.addEventListener("input", () => {
    setVaultStatus("");
    renderRunPlan();
});
els.newVaultName.addEventListener("input", () => {
    setVaultStatus("");
    renderRunPlan();
});
els.newVaultPassword.addEventListener("input", () => setVaultStatus(""));
els.saveVaultBtn.addEventListener("click", saveVault);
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

const storedProject = Number(localStorage.getItem(PROJECT_STORAGE_KEY));
loadState(Number.isInteger(storedProject) && storedProject > 0 ? storedProject : null);
