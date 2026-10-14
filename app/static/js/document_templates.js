const templateList = document.getElementById("template-list");
const templateMessage = document.getElementById("template-message");
const documentMessage = document.getElementById("document-message");
const documentList = document.getElementById("document-list");
const candidateSelect = document.getElementById("document-candidate");
const jobSelect = document.getElementById("document-job");
const templateSelect = document.getElementById("document-template");
const summarySelect = document.getElementById("document-summary");
const summaryPreview = document.getElementById("document-summary-preview");
const generateButton = document.getElementById("document-submit");
let candidates = [];
let summaries = new Map();

function showMessage(target, text, type = "") {
    target.hidden = false;
    target.className = `form-message ${type}`;
    target.textContent = text;
}

async function apiJson(url, options = {}) {
    const response = await fetch(url, options);
    const result = await response.json().catch(() => ({}));
    if (!response.ok) {
        const detail = typeof result.detail === "string" ? result.detail : result.detail?.[0]?.msg;
        throw new Error(detail || "请求失败，请稍后重试。");
    }
    return result;
}

function option(select, value, label) {
    const element = document.createElement("option");
    element.value = value;
    element.textContent = label;
    select.appendChild(element);
}

function actionButton(label, action, templateId) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "secondary-button";
    button.textContent = label;
    button.dataset.action = action;
    button.dataset.templateId = templateId;
    return button;
}

async function loadTemplates() {
    const templates = await apiJson("/api/v1/document-templates");
    const selected = templateSelect.value;
    templateList.replaceChildren();
    templateSelect.length = 1;
    for (const template of templates) {
        const row = document.createElement("div");
        row.className = "template-row";
        const info = document.createElement("div");
        const name = document.createElement("strong");
        name.textContent = template.name;
        const caption = document.createElement("small");
        caption.textContent = `${template.is_builtin ? "内置" : "自定义"} · ${template.is_active ? "已启用" : "已停用"}`;
        info.append(name, caption);
        const actions = document.createElement("div");
        actions.className = "template-actions";
        const download = document.createElement("a");
        download.className = "secondary-button";
        download.href = `/api/v1/document-templates/${template.id}/download`;
        download.textContent = "下载";
        actions.append(download, actionButton("字段", "fields", template.id));
        if (!template.is_builtin) {
            actions.append(
                actionButton("改名", "rename", template.id),
                actionButton(template.is_active ? "停用" : "启用", "toggle", template.id),
                actionButton("移除", "delete", template.id)
            );
        }
        row.append(info, actions);
        templateList.appendChild(row);
        if (template.is_active) option(templateSelect, template.id, template.name);
    }
    if (templates.some(template => template.is_active && String(template.id) === selected)) {
        templateSelect.value = selected;
    } else if (templateSelect.options.length > 1) {
        templateSelect.selectedIndex = 1;
    }
}

async function loadChoices() {
    const [candidateRows, jobs] = await Promise.all([
        apiJson("/api/v1/candidates"), apiJson("/api/v1/jobs")
    ]);
    candidates = candidateRows;
    for (const candidate of candidates) option(candidateSelect, candidate.id, `${candidate.name} #${candidate.id}`);
    for (const job of jobs) option(jobSelect, job.id, job.title);
    const requestedId = new URLSearchParams(location.search).get("candidate_id");
    if (requestedId && candidates.some(candidate => String(candidate.id) === requestedId)) {
        candidateSelect.value = requestedId;
        chooseCandidateJob();
    }
    const transferred = sessionStorage.getItem("liehead-recommendation-draft");
    if (transferred) {
        sessionStorage.removeItem("liehead-recommendation-draft");
        try {
            const draft = JSON.parse(transferred);
            if (draft.candidate_id && candidates.some(item => String(item.id) === draft.candidate_id)) {
                candidateSelect.value = draft.candidate_id;
                chooseCandidateJob();
            }
            if (draft.job_id && jobs.some(item => String(item.id) === draft.job_id)) jobSelect.value = draft.job_id;
            document.getElementById("document-reason").value = String(draft.reason || "").slice(0, 5000);
            showMessage(documentMessage, "AI 草稿已带入推荐理由，请核对并修改后再生成文件。", "success");
        } catch {
            showMessage(documentMessage, "草稿传递失败，请手动复制推荐理由。", "error");
        }
    }
}

function chooseCandidateJob() {
    const candidate = candidates.find(item => String(item.id) === candidateSelect.value);
    if (candidate?.job_id) jobSelect.value = String(candidate.job_id);
    loadSummaries().catch(error => showMessage(documentMessage, error.message, "error"));
    loadDocuments().catch(error => showMessage(documentMessage, error.message, "error"));
}

async function loadSummaries() {
    const candidateId = candidateSelect.value;
    summarySelect.length = 1;
    summarySelect.value = "";
    summaryPreview.value = "";
    summaries = new Map();
    if (!candidateId) return;
    const drafts = await apiJson(`/api/v1/ai/drafts?candidate_id=${encodeURIComponent(candidateId)}`);
    if (candidateSelect.value !== candidateId) return;
    for (const draft of drafts.filter(item => item.task === "summary")) {
        summaries.set(String(draft.id), draft);
        option(summarySelect, draft.id, `#${draft.id} · ${draft.updated_at.replace("T", " ").slice(0, 16)} · ${draft.content.slice(0, 30).replace(/\s+/g, " ")}`);
    }
}

summarySelect.addEventListener("change", () => {
    summaryPreview.value = summaries.get(summarySelect.value)?.content || "";
});

async function loadDocuments() {
    const params = candidateSelect.value ? `?candidate_id=${encodeURIComponent(candidateSelect.value)}` : "";
    const [records, recommendations] = await Promise.all([
        apiJson(`/api/v1/generated-documents${params}`),
        apiJson(`/api/v1/recommendations${params}`)
    ]);
    const sentByDocument = new Map(recommendations.map(item => [item.document_id, item]));
    documentList.replaceChildren();
    if (!records.length) {
        documentList.textContent = "暂无生成记录";
        return;
    }
    for (const record of records) {
        const row = document.createElement("div");
        row.className = "template-row";
        const info = document.createElement("div");
        const name = document.createElement("strong");
        name.textContent = record.filename;
        const caption = document.createElement("small");
        const sent = sentByDocument.get(record.id);
        caption.textContent = sent
            ? `已发送 · ${sent.channel} · ${sent.sent_at.replace("T", " ").slice(0, 19)}`
            : `仅生成，未确认发送 · ${record.created_at.replace("T", " ").slice(0, 19)}`;
        info.append(name, caption);
        const download = document.createElement("a");
        download.className = "secondary-button";
        download.href = `/api/v1/generated-documents/${record.id}/download`;
        download.textContent = "下载 DOCX";
        const actions = document.createElement("div");
        actions.className = "template-actions";
        actions.append(download);
        if (!sent) {
            const confirm = document.createElement("button");
            confirm.type = "button";
            confirm.className = "secondary-button";
            confirm.textContent = "确认已发送";
            confirm.dataset.documentId = record.id;
            actions.appendChild(confirm);
        }
        row.append(info, actions);
        documentList.appendChild(row);
    }
}

documentList.addEventListener("click", async event => {
    const button = event.target.closest("button[data-document-id]");
    if (!button) return;
    const channel = window.prompt("你实际通过什么方式发送了这份推荐资料？例如微信、邮件：");
    if (channel === null) return;
    if (!channel.trim()) {
        showMessage(documentMessage, "请填写实际发送方式。", "error");
        return;
    }
    if (!window.confirm("确认你已经将这份文件发送给甲方？此操作只登记记录，不会代发。")) return;
    const updateStage = window.confirm("是否同时将候选人进度更新为“已推荐”？取消则只保存发送记录。");
    button.disabled = true;
    try {
        await apiJson("/api/v1/recommendations", {
            method: "POST", headers: {"Content-Type": "application/json"},
            body: JSON.stringify({
                document_id: Number(button.dataset.documentId), channel: channel.trim(), update_stage: updateStage
            })
        });
        await loadDocuments();
        showMessage(documentMessage, "推荐发送记录已保存。", "success");
    } catch (error) {
        showMessage(documentMessage, error.message, "error");
    } finally {
        button.disabled = false;
    }
});

templateList.addEventListener("click", async event => {
    const button = event.target.closest("button[data-action]");
    if (!button) return;
    const id = button.dataset.templateId;
    const action = button.dataset.action;
    button.disabled = true;
    try {
        if (action === "fields") {
            const result = await apiJson(`/api/v1/document-templates/${id}/fields`);
            showMessage(templateMessage, `模板字段：${result.fields.join("、") || "无"}`);
        } else if (action === "rename") {
            const name = window.prompt("新的模板名称：");
            if (name === null) return;
            await apiJson(`/api/v1/document-templates/${id}`, {
                method: "PATCH", headers: {"Content-Type": "application/json"},
                body: JSON.stringify({name: name.trim()})
            });
            await loadTemplates();
        } else if (action === "toggle") {
            await apiJson(`/api/v1/document-templates/${id}`, {
                method: "PATCH", headers: {"Content-Type": "application/json"},
                body: JSON.stringify({is_active: button.textContent === "启用"})
            });
            await loadTemplates();
        } else if (action === "delete") {
            if (!window.confirm("确定移除这个模板吗？已生成的文件会保留。")) return;
            const response = await fetch(`/api/v1/document-templates/${id}`, {method: "DELETE"});
            if (!response.ok) throw new Error("移除模板失败。");
            await loadTemplates();
        }
    } catch (error) {
        showMessage(templateMessage, error.message, "error");
    } finally {
        button.disabled = false;
    }
});

document.getElementById("template-upload-form").addEventListener("submit", async event => {
    event.preventDefault();
    const form = event.currentTarget;
    const button = form.querySelector("button[type=submit]");
    button.disabled = true;
    try {
        const result = await apiJson("/api/v1/document-templates", {method: "POST", body: new FormData(form)});
        form.reset();
        await loadTemplates();
        templateSelect.value = String(result.id);
        showMessage(templateMessage, "模板已导入。", "success");
    } catch (error) {
        showMessage(templateMessage, error.message, "error");
    } finally {
        button.disabled = false;
    }
});

candidateSelect.addEventListener("change", chooseCandidateJob);
document.getElementById("document-form").addEventListener("submit", async event => {
    event.preventDefault();
    const body = {
        template_id: Number(templateSelect.value), candidate_id: Number(candidateSelect.value),
        job_id: Number(jobSelect.value), recommendation_reason: document.getElementById("document-reason").value.trim() || null,
        ai_summary_draft_id: summarySelect.value ? Number(summarySelect.value) : null
    };
    generateButton.disabled = true;
    try {
        const preview = await apiJson("/api/v1/generated-documents/preview", {
            method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)
        });
        if (preview.missing_fields.length) {
            const confirmed = window.confirm(`以下字段没有资料：${preview.missing_fields.join("、")}。确定留空生成吗？`);
            if (!confirmed) return;
            body.allow_blank_fields = true;
        }
        const result = await apiJson("/api/v1/generated-documents", {
            method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)
        });
        await loadDocuments();
        showMessage(documentMessage, `已生成 ${result.filename}。请在下方下载并人工核对后发送。`, "success");
    } catch (error) {
        showMessage(documentMessage, error.message, "error");
    } finally {
        generateButton.disabled = false;
    }
});

Promise.all([loadTemplates(), loadChoices()])
    .then(loadDocuments)
    .catch(error => showMessage(documentMessage, error.message, "error"));
