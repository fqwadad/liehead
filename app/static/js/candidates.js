const stageNames = {
    pending_contact: "待沟通", communicating: "沟通中",
    pending_recommendation: "待推荐", recommended: "已推荐",
    client_screening: "甲方筛选", pending_interview: "待面试",
    interviewing: "面试中", pending_feedback: "待反馈",
    offer: "Offer", onboarded: "已入职", paused: "暂缓",
    rejected: "淘汰", candidate_withdrawn: "候选人放弃"
};

const filters = document.getElementById("candidate-filters");
const message = document.getElementById("candidates-message");
const tableWrap = document.getElementById("candidates-table-wrap");
const list = document.getElementById("candidates-list");
const jobFilter = document.getElementById("job_id");
const exportLink = document.getElementById("export-candidates");
const importForm = document.getElementById("candidate-import-form");
const importFile = document.getElementById("candidate-import-file");
const importPreviewButton = document.getElementById("candidate-import-preview-button");
const importConfirmButton = document.getElementById("candidate-import-confirm-button");
const importMessage = document.getElementById("candidate-import-message");
const importPreviewPanel = document.getElementById("candidate-import-preview");
let previewedImport = null;
let previewedFile = null;
let jobNames = new Map();

function escapeHtml(value) {
    const element = document.createElement("div");
    element.textContent = value == null ? "" : String(value);
    return element.innerHTML;
}

async function loadJobs() {
    const response = await fetch("/api/v1/jobs");
    if (!response.ok) throw new Error("岗位列表加载失败");
    const jobs = await response.json();
    jobNames = new Map(jobs.map(job => [job.id, job.title]));
    for (const job of jobs) {
        const option = document.createElement("option");
        option.value = job.id;
        option.textContent = job.title;
        jobFilter.appendChild(option);
    }
}

async function loadTags() {
    const response = await fetch("/api/v1/tags");
    if (!response.ok) throw new Error("标签列表加载失败");
    const tags = await response.json();
    const select = document.getElementById("tag");
    for (const tag of tags) {
        const option = document.createElement("option");
        option.value = tag;
        option.textContent = tag;
        select.appendChild(option);
    }
}

function currentFilterParams() {
    const params = new URLSearchParams();
    for (const id of ["keyword", "stage", "job_id", "city", "tag"]) {
        const value = document.getElementById(id).value.trim();
        if (value) params.set(id, value);
    }
    return params;
}

function applyUrlFilters() {
    const params = new URLSearchParams(window.location.search);
    for (const id of ["keyword", "stage", "job_id", "city", "tag"]) {
        const value = params.get(id);
        if (value === null) continue;
        const input = document.getElementById(id);
        input.value = value;
        if (input.tagName === "SELECT" && input.value !== value) input.value = "";
    }
}

async function loadCandidates() {
    message.hidden = false;
    message.textContent = "正在加载候选人……";
    tableWrap.hidden = true;

    try {
        const response = await fetch(`/api/v1/candidates?${currentFilterParams()}`);
        if (!response.ok) throw new Error("候选人加载失败，请稍后重试。");
        const candidates = await response.json();
        list.replaceChildren();
        if (!candidates.length) {
            message.textContent = "暂无符合条件的候选人";
            return;
        }
        for (const candidate of candidates) {
            const row = document.createElement("tr");
            row.innerHTML = `
                <td><a href="/candidates/${candidate.id}">${escapeHtml(candidate.name)}</a>${candidate.tags?.length ? `<br>${candidate.tags.map(tag => `<span class="candidate-tag">${escapeHtml(tag)}</span>`).join("")}` : ""}</td>
                <td>${escapeHtml(candidate.current_position || "—")}<br><small>${escapeHtml(candidate.current_company || "—")}</small></td>
                <td>${escapeHtml(jobNames.get(candidate.job_id) || "未关联")}</td>
                <td>${escapeHtml(stageNames[candidate.current_stage] || candidate.current_stage)}</td>
                <td>${escapeHtml(candidate.next_action || "—")}</td>
                <td>${escapeHtml(candidate.next_followup_at ? candidate.next_followup_at.replace("T", " ").slice(0, 16) : "—")}</td>
                <td><a class="secondary-button" href="/candidates/${candidate.id}">查看 / 编辑</a></td>
            `;
            list.appendChild(row);
        }
        message.hidden = true;
        tableWrap.hidden = false;
    } catch (error) {
        message.textContent = error.message;
    }
}

filters.addEventListener("submit", event => {
    event.preventDefault();
    const params = currentFilterParams().toString();
    window.history.replaceState(null, "", `/candidates${params ? `?${params}` : ""}`);
    loadCandidates();
});

exportLink.addEventListener("click", () => {
    const params = currentFilterParams().toString();
    exportLink.href = `/api/v1/candidates/export.csv${params ? `?${params}` : ""}`;
});

function showImportMessage(text, type) {
    importMessage.textContent = text;
    importMessage.className = `form-message ${type}`;
    importMessage.hidden = false;
}

function appendPreviewList(title, items) {
    if (!items.length) return;
    const heading = document.createElement("h3");
    heading.textContent = title;
    const listElement = document.createElement("ul");
    for (const item of items.slice(0, 30)) {
        const li = document.createElement("li");
        li.textContent = item;
        listElement.appendChild(li);
    }
    if (items.length > 30) {
        const li = document.createElement("li");
        li.textContent = `另有 ${items.length - 30} 条未展开`;
        listElement.appendChild(li);
    }
    importPreviewPanel.append(heading, listElement);
}

function renderImportPreview(data) {
    importPreviewPanel.replaceChildren();
    const summary = document.createElement("p");
    summary.textContent = `读取 ${data.total_rows} 条数据，其中 ${data.valid_rows} 条通过校验；${data.errors.length} 个错误，${data.warnings.length} 个提醒。`;
    importPreviewPanel.appendChild(summary);
    appendPreviewList("需要修正的错误", data.errors);
    appendPreviewList("请核对的提醒", data.warnings);
    appendPreviewList("前 20 条预览", data.sample.map(item =>
        `第 ${item.row} 条：${item.name} · ${item.current_position || "职位未填"} · ${item.job_title || "岗位未关联"} · ${stageNames[item.stage] || item.stage}${item.tags?.length ? ` · 标签：${item.tags.join("、")}` : ""}`
    ));
    importPreviewPanel.hidden = false;
}

importFile.addEventListener("change", () => {
    previewedImport = null;
    previewedFile = null;
    importConfirmButton.disabled = true;
    importPreviewPanel.hidden = true;
    importMessage.hidden = true;
});

importForm.addEventListener("submit", async event => {
    event.preventDefault();
    const file = importFile.files[0];
    if (!file) return;
    previewedImport = null;
    previewedFile = null;
    importConfirmButton.disabled = true;
    importPreviewButton.disabled = true;
    importFile.disabled = true;
    importPreviewPanel.hidden = true;
    try {
        const body = new FormData();
        body.append("file", file);
        const response = await fetch("/api/v1/candidates/import/preview", {method: "POST", body});
        if (!response.ok) {
            const error = await response.json().catch(() => ({}));
            throw new Error(typeof error.detail === "string" ? error.detail : "CSV 预览失败。");
        }
        const data = await response.json();
        if (importFile.files[0] !== file) return;
        previewedImport = data;
        previewedFile = file;
        renderImportPreview(data);
        importConfirmButton.disabled = !!data.errors.length || !data.valid_rows;
        showImportMessage(data.errors.length ? "请修正错误后重新选择文件并预览。" : "预览完成，确认无误后可以导入。", data.errors.length ? "error" : "success");
    } catch (error) {
        showImportMessage(error.message, "error");
    } finally {
        importPreviewButton.disabled = false;
        importFile.disabled = false;
    }
});

importConfirmButton.addEventListener("click", async () => {
    const file = importFile.files[0];
    if (!previewedImport || !file || file !== previewedFile || previewedImport.errors.length) return;
    if (previewedImport.warnings.length && !window.confirm(`预览有 ${previewedImport.warnings.length} 条提醒，仍要新增全部 ${previewedImport.valid_rows} 位候选人吗？`)) return;
    importConfirmButton.disabled = true;
    importPreviewButton.disabled = true;
    importFile.disabled = true;
    try {
        const body = new FormData();
        body.append("file", file);
        body.append("expected_hash", previewedImport.file_hash);
        const response = await fetch("/api/v1/candidates/import", {method: "POST", body});
        if (!response.ok) {
            const error = await response.json().catch(() => ({}));
            const detail = Array.isArray(error.detail) ? error.detail[0] : error.detail;
            throw new Error(typeof detail === "string" ? detail : "导入失败，请重新预览。" );
        }
        const result = await response.json();
        importForm.reset();
        previewedImport = null;
        previewedFile = null;
        importPreviewPanel.hidden = true;
        showImportMessage(`已新增 ${result.created_count} 位候选人。`, "success");
        await loadCandidates();
    } catch (error) {
        showImportMessage(error.message, "error");
        previewedImport = null;
        previewedFile = null;
        importPreviewPanel.hidden = true;
    } finally {
        importConfirmButton.disabled = true;
        importPreviewButton.disabled = false;
        importFile.disabled = false;
    }
});

Promise.all([loadJobs(), loadTags().catch(() => {
    const tagFilter = document.getElementById("tag");
    tagFilter.disabled = true;
    tagFilter.title = "标签列表加载失败，请刷新页面";
})]).then(() => {
    applyUrlFilters();
    loadCandidates();
}).catch(error => {
    message.textContent = error.message;
});
