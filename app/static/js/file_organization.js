const scanForm = document.getElementById("organize-scan-form");
const directoryInput = document.getElementById("organize-directory");
const previewBox = document.getElementById("organize-preview");
const historyBox = document.getElementById("organize-history");
const messageBox = document.getElementById("organize-message");
const executeButton = document.getElementById("organize-execute");
let currentPlan = null;

function message(text, kind = "") {
    messageBox.hidden = false;
    messageBox.className = `form-message ${kind}`;
    messageBox.textContent = text;
}

async function request(url, options) {
    const response = await fetch(url, options);
    const body = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(typeof body.detail === "string" ? body.detail : "请求失败");
    return body;
}

function row(label, detail) {
    const container = document.createElement("div");
    container.className = "template-row";
    const info = document.createElement("div");
    const title = document.createElement("strong");
    title.textContent = label;
    const caption = document.createElement("small");
    caption.textContent = detail;
    info.append(title, caption);
    container.append(info);
    return container;
}

async function loadHistory() {
    const batches = await request("/api/v1/file-organization/history");
    historyBox.replaceChildren();
    if (!batches.length) historyBox.textContent = "暂无整理记录";
    for (const batch of batches) {
        const entry = row(`${batch.source_dir} · ${batch.status === "undone" ? "已撤销" : "已整理"}`,
            batch.created_at.replace("T", " ").slice(0, 19));
        if (batch.status === "applied") {
            const button = document.createElement("button");
            button.type = "button";
            button.className = "secondary-button";
            button.textContent = "撤销本批次";
            button.dataset.batchId = batch.id;
            entry.appendChild(button);
        }
        historyBox.appendChild(entry);
    }
}

scanForm.addEventListener("submit", async event => {
    event.preventDefault();
    currentPlan = null;
    executeButton.disabled = true;
    const button = scanForm.querySelector("button");
    button.disabled = true;
    try {
        const result = await request("/api/v1/file-organization/preview", {
            method: "POST", headers: {"Content-Type": "application/json"},
            body: JSON.stringify({directory: directoryInput.value.trim()})
        });
        currentPlan = result;
        previewBox.replaceChildren();
        if (!result.files.length) previewBox.textContent = "该目录没有可整理的顶层文件。";
        for (const file of result.files) {
            previewBox.appendChild(row(file.name, `${file.category} → ${file.target}${file.duplicate_of ? ` · 与 ${file.duplicate_of} 内容重复` : ""}`));
        }
        executeButton.disabled = result.files.length === 0;
        message(`已预览 ${result.files.length} 个文件；跳过大文件 ${result.skipped_large} 个。预览 10 分钟内有效。`);
    } catch (error) {
        message(error.message, "error");
    } finally {
        button.disabled = false;
    }
});

executeButton.addEventListener("click", async () => {
    if (!currentPlan) return;
    if (!window.confirm(`确认将 ${currentPlan.files.length} 个文件移动到该目录下的 LieHead-已整理 文件夹？`)) return;
    executeButton.disabled = true;
    try {
        const result = await request("/api/v1/file-organization/execute", {
            method: "POST", headers: {"Content-Type": "application/json"},
            body: JSON.stringify({plan_id: currentPlan.plan_id})
        });
        currentPlan = null;
        previewBox.textContent = "已执行整理。需要撤销时请在下方操作。";
        message(`已整理 ${result.moved_count} 个文件。`, "success");
        await loadHistory();
    } catch (error) {
        currentPlan = null;
        message(`${error.message} 请重新扫描后再试。`, "error");
    }
});

historyBox.addEventListener("click", async event => {
    const button = event.target.closest("button[data-batch-id]");
    if (!button) return;
    if (!window.confirm("确认撤销这一批整理？只有文件未被修改、原位置空闲时才能撤销。")) return;
    button.disabled = true;
    try {
        const result = await request(`/api/v1/file-organization/${button.dataset.batchId}/undo`, {method: "POST"});
        message(`已恢复 ${result.restored_count} 个文件。`, "success");
        await loadHistory();
    } catch (error) {
        message(error.message, "error");
        button.disabled = false;
    }
});

loadHistory().catch(error => message(error.message, "error"));
