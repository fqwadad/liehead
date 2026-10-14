const aiForm = document.getElementById("ai-draft-form");
const aiButton = document.getElementById("ai-draft-submit");
const aiMessage = document.getElementById("ai-draft-message");
const previewDialog = document.getElementById("ai-send-preview");
const candidateSelect = document.getElementById("ai-candidate-select");
const jobSelect = document.getElementById("ai-job-select");
const candidateInput = document.getElementById("ai-candidate-text");
const jobInput = document.getElementById("ai-job-text");
const useRecommendation = document.getElementById("ai-use-recommendation");
const historyBox = document.getElementById("ai-draft-history");
const resultInput = document.getElementById("ai-draft-result");
let currentDraftId = null;

async function localJson(url) {
    const response = await fetch(url);
    const body = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(typeof body.detail === "string" ? body.detail : "本地资料读取失败");
    return body;
}

async function loadChoices() {
    const [candidates, jobs] = await Promise.all([
        localJson("/api/v1/candidates"), localJson("/api/v1/jobs")
    ]);
    for (const candidate of candidates) {
        const option = document.createElement("option");
        option.value = candidate.id;
        option.textContent = `${candidate.name} #${candidate.id}`;
        candidateSelect.appendChild(option);
    }
    for (const job of jobs) {
        const option = document.createElement("option");
        option.value = job.id;
        option.textContent = job.title;
        jobSelect.appendChild(option);
    }
    const requested = new URLSearchParams(location.search).get("candidate_id");
    if (requested && candidates.some(candidate => String(candidate.id) === requested)) {
        candidateSelect.value = requested;
        if (candidates.find(candidate => String(candidate.id) === requested)?.job_id) {
            jobSelect.value = String(candidates.find(candidate => String(candidate.id) === requested).job_id);
        }
    }
    await loadDrafts();
}

async function loadDrafts() {
    const filter = candidateSelect.value ? `?candidate_id=${encodeURIComponent(candidateSelect.value)}` : "";
    const drafts = await localJson(`/api/v1/ai/drafts${filter}`);
    historyBox.replaceChildren();
    if (!drafts.length) {
        historyBox.textContent = "暂无本地草稿";
        return;
    }
    const taskNames = {summary: "候选人摘要", match: "岗位匹配", recommendation: "推荐理由"};
    for (const draft of drafts) {
        const row = document.createElement("div");
        row.className = "template-row";
        const info = document.createElement("div");
        const title = document.createElement("strong");
        title.textContent = `${taskNames[draft.task] || draft.task} · ${draft.updated_at.replace("T", " ").slice(0, 16)}`;
        const summary = document.createElement("small");
        summary.textContent = draft.content.slice(0, 100).replace(/\s+/g, " ");
        info.append(title, summary);
        const actions = document.createElement("div");
        actions.className = "template-actions";
        const open = document.createElement("button");
        open.type = "button";
        open.className = "secondary-button";
        open.textContent = "继续编辑";
        open.addEventListener("click", () => {
            currentDraftId = draft.id;
            document.getElementById("ai-task").value = draft.task;
            candidateSelect.value = draft.candidate_id == null ? "" : String(draft.candidate_id);
            jobSelect.value = draft.job_id == null ? "" : String(draft.job_id);
            resultInput.value = draft.content;
            useRecommendation.hidden = draft.task !== "recommendation";
            resultInput.focus();
            showMessage("已载入本地草稿。修改后点击“保存本地草稿”。", "success");
        });
        const remove = document.createElement("button");
        remove.type = "button";
        remove.className = "danger-button";
        remove.textContent = "移除";
        remove.addEventListener("click", async () => {
            if (!window.confirm("移除这条本地草稿？此操作不会删除候选人或生成文件。")) return;
            remove.disabled = true;
            try {
                const response = await fetch(`/api/v1/ai/drafts/${draft.id}`, {method: "DELETE"});
                if (!response.ok) throw new Error("移除失败");
                if (currentDraftId === draft.id) currentDraftId = null;
                await loadDrafts();
                showMessage("草稿已移除。", "success");
            } catch (error) {
                remove.disabled = false;
                showMessage(error.message, "error");
            }
        });
        actions.append(open, remove);
        row.append(info, actions);
        historyBox.appendChild(row);
    }
}

candidateSelect.addEventListener("change", () => {
    loadDrafts().catch(error => showMessage(error.message, "error"));
});

document.getElementById("ai-load-candidate").addEventListener("click", async () => {
    if (!candidateSelect.value) return showMessage("请先选择候选人。", "error");
    try {
        const id = encodeURIComponent(candidateSelect.value);
        const [candidate, attachments] = await Promise.all([
            localJson(`/api/v1/candidates/${id}`),
            localJson(`/api/v1/candidates/${id}/attachments`)
        ]);
        const lines = [
            `姓名：${candidate.name}`,
            candidate.city && `城市：${candidate.city}`,
            candidate.current_company && `当前公司：${candidate.current_company}`,
            candidate.current_position && `当前职位：${candidate.current_position}`,
            candidate.work_years != null && `工作年限：${candidate.work_years}`,
            candidate.education && `学历：${candidate.education}`,
            candidate.notes && `备注：${candidate.notes}`,
        ].filter(Boolean);
        let resumeHint = "未找到可提取文字的简历";
        const resume = attachments.find(item => item.type === "resume");
        if (resume) {
            try {
                const extracted = await localJson(`/api/v1/attachments/${resume.id}/text`);
                lines.push(`最新简历（${resume.original_name}）：\n${extracted.text}`);
                resumeHint = extracted.truncated ? "简历文字已截断" : "已载入最新简历文字";
            } catch (error) {
                resumeHint = `简历文字未载入：${error.message}`;
            }
        }
        candidateInput.value = lines.join("\n").slice(0, candidateInput.maxLength);
        if (candidate.job_id) jobSelect.value = String(candidate.job_id);
        showMessage(`候选人资料已载入本地编辑框；${resumeHint}。发送前请检查内容。`, "success");
    } catch (error) {
        showMessage(error.message, "error");
    }
});

document.getElementById("ai-load-job").addEventListener("click", async () => {
    if (!jobSelect.value) return showMessage("请先选择岗位。", "error");
    try {
        const job = await localJson(`/api/v1/jobs/${encodeURIComponent(jobSelect.value)}`);
        jobInput.value = [
            `岗位：${job.title}`,
            job.description,
            job.location && `地点：${job.location}`,
            job.salary_range && `薪资：${job.salary_range}`,
            job.experience_requirement && `经验要求：${job.experience_requirement}`,
            job.education_requirement && `学历要求：${job.education_requirement}`,
            job.keywords && `关键词：${job.keywords}`,
        ].filter(Boolean).join("\n").slice(0, jobInput.maxLength);
        showMessage("岗位要求已载入本地编辑框。", "success");
    } catch (error) {
        showMessage(error.message, "error");
    }
});

loadChoices().catch(error => showMessage(error.message, "error"));

function confirmPreview(text) {
    document.getElementById("ai-send-preview-text").textContent = text;
    previewDialog.showModal();
    return new Promise(resolve => {
        const cancel = document.getElementById("ai-send-cancel");
        const confirm = document.getElementById("ai-send-confirm");
        function finish(approved) {
            cancel.removeEventListener("click", onCancel);
            confirm.removeEventListener("click", onConfirm);
            previewDialog.removeEventListener("cancel", onCancel);
            previewDialog.close();
            resolve(approved);
        }
        function onCancel(event) { event.preventDefault(); finish(false); }
        function onConfirm() { finish(true); }
        cancel.addEventListener("click", onCancel);
        confirm.addEventListener("click", onConfirm);
        previewDialog.addEventListener("cancel", onCancel);
    });
}

function showMessage(text, kind = "") {
    aiMessage.hidden = false;
    aiMessage.className = `form-message ${kind}`;
    aiMessage.textContent = text;
}

aiForm.addEventListener("submit", async event => {
    event.preventDefault();
    const task = document.getElementById("ai-task").value;
    const candidateText = document.getElementById("ai-candidate-text").value.trim();
    const jobText = document.getElementById("ai-job-text").value.trim();
    if (task !== "summary" && !jobText) {
        showMessage("请先填写岗位要求。", "error");
        return;
    }
    const description = task === "summary" ? "候选人摘要" : task === "match" ? "岗位匹配要点" : "推荐理由草稿";
    const textToSend = `任务：${description}\n\n候选人材料：\n${candidateText}\n\n岗位要求：\n${jobText || "未提供"}`;
    if (!await confirmPreview(textToSend)) return;
    aiButton.disabled = true;
    showMessage("正在等待模型回复……");
    try {
        const response = await fetch("/api/v1/ai/draft", {
            method: "POST",
            headers: {"Content-Type": "application/json", "X-LieHead-Request": "ai-draft"},
            body: JSON.stringify({task, candidate_text: candidateText, job_text: jobText || null, consent: true})
        });
        const result = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(typeof result.detail === "string" ? result.detail : "生成失败");
        document.getElementById("ai-draft-result").value = result.draft;
        currentDraftId = null;
        useRecommendation.hidden = task !== "recommendation";
        showMessage("草稿已生成。请核对事实并自行修改后再使用。", "success");
    } catch (error) {
        showMessage(error.message, "error");
    } finally {
        aiButton.disabled = false;
    }
});

async function saveDraft(forceNew = false) {
    const content = resultInput.value.trim();
    if (!content) return showMessage("请先生成或填写草稿内容。", "error");
    if (content.length > 20000) return showMessage("草稿最多 20000 字，请先精简。", "error");
    const button = document.getElementById("ai-save-draft");
    button.disabled = true;
    try {
        const id = forceNew ? null : currentDraftId;
        const response = await fetch(id ? `/api/v1/ai/drafts/${id}` : "/api/v1/ai/drafts", {
            method: id ? "PUT" : "POST", headers: {"Content-Type": "application/json"},
            body: JSON.stringify({
                candidate_id: candidateSelect.value ? Number(candidateSelect.value) : null,
                job_id: jobSelect.value ? Number(jobSelect.value) : null,
                task: document.getElementById("ai-task").value, content
            })
        });
        const saved = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(typeof saved.detail === "string" ? saved.detail : "保存失败");
        currentDraftId = saved.id;
        await loadDrafts();
        showMessage("草稿已保存在本机。", "success");
    } catch (error) {
        showMessage(error.message, "error");
    } finally {
        button.disabled = false;
    }
}

document.getElementById("ai-save-draft").addEventListener("click", () => saveDraft());
document.getElementById("ai-new-draft").addEventListener("click", () => saveDraft(true));

useRecommendation.addEventListener("click", () => {
    const reason = document.getElementById("ai-draft-result").value.trim();
    if (!reason) return showMessage("请先生成并核对推荐理由。", "error");
    if (reason.length > 5000) return showMessage("推荐理由最多 5000 字，请先精简。", "error");
    sessionStorage.setItem("liehead-recommendation-draft", JSON.stringify({
        candidate_id: candidateSelect.value, job_id: jobSelect.value, reason
    }));
    const params = new URLSearchParams();
    if (candidateSelect.value) params.set("candidate_id", candidateSelect.value);
    location.href = `/recommendations${params.size ? `?${params}` : ""}`;
});
