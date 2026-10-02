const form = document.getElementById("candidate-form");
const candidateId = form.dataset.candidateId;
const message = document.getElementById("form-message");
const submitButton = document.getElementById("submit-button");
const stageForm = document.getElementById("stage-form");
const stageSubmitButton = document.getElementById("stage-submit-button");
const resumeForm = document.getElementById("resume-form");
const resumeSubmitButton = document.getElementById("resume-submit-button");
const resumeDuplicateWarning = document.getElementById("resume-duplicate-warning");
let confirmedDuplicateResume = null;
const duplicateWarning = document.getElementById("duplicate-warning");
let confirmedDuplicateContacts = null;
const stageNames = {
    pending_contact: "待沟通", communicating: "沟通中",
    pending_recommendation: "待推荐", recommended: "已推荐",
    client_screening: "甲方筛选", pending_interview: "待面试",
    interviewing: "面试中", pending_feedback: "待反馈",
    offer: "Offer", onboarded: "已入职", paused: "暂缓",
    rejected: "淘汰", candidate_withdrawn: "候选人放弃"
};

function showMessage(text, type) {
    message.textContent = text;
    message.className = `form-message ${type}`;
    message.hidden = false;
}

function getValue(id) {
    return document.getElementById(id).value.trim();
}

function showStageMessage(text, type) {
    const element = document.getElementById("stage-message");
    element.textContent = text;
    element.className = `form-message ${type}`;
    element.hidden = false;
}

function escapeHtml(value) {
    const element = document.createElement("div");
    element.textContent = value == null ? "" : String(value);
    return element.innerHTML;
}

function showDuplicateWarning(matches) {
    const heading = document.createElement("strong");
    heading.textContent = "发现可能重复的候选人，请先核对：";
    const list = document.createElement("ul");
    const fieldNames = {phone: "电话", wechat: "微信", email: "邮箱"};
    for (const match of matches) {
        const item = document.createElement("li");
        const link = document.createElement("a");
        link.href = `/candidates/${match.id}`;
        link.target = "_blank";
        link.rel = "noopener";
        link.textContent = match.name;
        const context = document.createElement("span");
        const position = [match.current_company, match.current_position].filter(Boolean).join(" · ");
        context.textContent = `（匹配${match.matched_fields.map(field => fieldNames[field] || field).join("、")}${position ? `；${position}` : ""}）`;
        item.append(link, context);
        list.appendChild(item);
    }
    const hint = document.createElement("p");
    hint.textContent = "如确认是不同记录，再点击“仍然保存候选人”。";
    duplicateWarning.replaceChildren(heading, list, hint);
    duplicateWarning.hidden = false;
}

async function loadStageHistory() {
    const list = document.getElementById("stage-history-list");
    try {
        const response = await fetch(`/api/v1/candidates/${candidateId}/stages`);
        if (!response.ok) throw new Error("进度历史加载失败。");
        const histories = await response.json();
        if (!histories.length) {
            list.textContent = "暂无进度变更记录";
            return;
        }
        list.replaceChildren();
        for (const history of histories) {
            const item = document.createElement("div");
            item.className = "stage-history-item";
            item.innerHTML = `
                <div>
                    <strong>${escapeHtml(stageNames[history.from_stage] || history.from_stage)}
                    → ${escapeHtml(stageNames[history.to_stage] || history.to_stage)}</strong>
                    <time>${escapeHtml(history.created_at.replace("T", " ").slice(0, 16))}</time>
                </div>
                ${history.note ? `<p>${escapeHtml(history.note)}</p>` : ""}
            `;
            list.appendChild(item);
        }
    } catch (error) {
        list.textContent = error.message;
    }
}

async function loadFollowupHistory() {
    const list = document.getElementById("followup-history-list");
    try {
        const response = await fetch(`/api/v1/candidates/${candidateId}/followups`);
        if (!response.ok) throw new Error("跟进记录加载失败。");
        const histories = await response.json();
        if (!histories.length) {
            list.textContent = "暂无已完成跟进记录";
            return;
        }
        list.replaceChildren();
        for (const history of histories) {
            const item = document.createElement("div");
            item.className = "stage-history-item";
            const heading = document.createElement("div");
            const action = document.createElement("strong");
            action.textContent = history.action;
            const completedAt = document.createElement("time");
            completedAt.textContent = `完成于 ${history.completed_at.replace("T", " ").slice(0, 16)}`;
            heading.append(action, completedAt);
            const dueAt = document.createElement("p");
            dueAt.textContent = `原定时间：${history.due_at.replace("T", " ").slice(0, 16)}`;
            item.append(heading, dueAt);
            if (history.note) {
                const note = document.createElement("p");
                note.textContent = `备注：${history.note}`;
                item.appendChild(note);
            }
            list.appendChild(item);
        }
    } catch (error) {
        list.textContent = error.message;
    }
}

function showResumeMessage(text, type) {
    const element = document.getElementById("resume-message");
    element.textContent = text;
    element.className = `form-message ${type}`;
    element.hidden = false;
}

function showResumeDuplicateWarning(matches) {
    const heading = document.createElement("strong");
    heading.textContent = "发现内容相同的简历，请先核对：";
    const list = document.createElement("ul");
    for (const match of matches) {
        const item = document.createElement("li");
        const link = document.createElement("a");
        link.href = `/candidates/${match.candidate_id}`;
        link.target = "_blank";
        link.rel = "noopener";
        link.textContent = match.candidate_name;
        const filename = document.createElement("span");
        filename.textContent = ` · ${match.original_name}`;
        item.append(link, filename);
        list.appendChild(item);
    }
    const hint = document.createElement("p");
    hint.textContent = "确认仍需保留一份副本时，再点击“仍然上传”。";
    resumeDuplicateWarning.replaceChildren(heading, list, hint);
    resumeDuplicateWarning.hidden = false;
}

async function loadAttachments() {
    const list = document.getElementById("attachment-list");
    document.getElementById("resume-text-panel").hidden = true;
    try {
        const response = await fetch(`/api/v1/candidates/${candidateId}/attachments`);
        if (!response.ok) throw new Error("简历列表加载失败。");
        const attachments = await response.json();
        if (!attachments.length) {
            list.textContent = "尚未上传简历";
            return;
        }
        list.replaceChildren();
        for (const attachment of attachments) {
            const item = document.createElement("div");
            item.className = "attachment-item";
            item.innerHTML = `
                <div>
                    <strong>${escapeHtml(attachment.original_name)}</strong>
                    <small>${escapeHtml(attachment.created_at.replace("T", " ").slice(0, 16))}</small>
                </div>
                <div class="attachment-actions">
                    <button class="secondary-button" type="button" data-preview-id="${attachment.id}">提取文字</button>
                    <a class="secondary-button" href="/api/v1/attachments/${attachment.id}/download">下载</a>
                    <button class="danger-button" type="button" data-attachment-id="${attachment.id}">删除</button>
                </div>
            `;
            list.appendChild(item);
        }
    } catch (error) {
        list.textContent = error.message;
    }
}

async function loadInitialData() {
    if (candidateId) {
        submitButton.disabled = true;
        stageSubmitButton.disabled = true;
        resumeSubmitButton.disabled = true;
    }
    try {
        const jobsResponse = await fetch("/api/v1/jobs");
        if (!jobsResponse.ok) throw new Error("岗位列表加载失败。");
        const jobs = await jobsResponse.json();
        const jobSelect = document.getElementById("job_id");
        for (const job of jobs) {
            const option = document.createElement("option");
            option.value = job.id;
            option.textContent = job.title;
            jobSelect.appendChild(option);
        }
        if (!candidateId) {
            const requestedJobId = new URLSearchParams(window.location.search).get("job_id");
            if (requestedJobId && Array.from(jobSelect.options).some(option => option.value === requestedJobId)) {
                jobSelect.value = requestedJobId;
            }
            return;
        }
        const response = await fetch(`/api/v1/candidates/${candidateId}`);
        if (response.status === 404) throw new Error("该候选人不存在或已被删除。");
        if (!response.ok) throw new Error("候选人资料加载失败。");
        const candidate = await response.json();
        for (const id of [
            "name", "gender", "phone", "wechat", "email", "city",
            "current_company", "current_position", "work_years", "education",
            "current_salary", "expected_salary", "job_id", "next_action", "notes"
        ]) {
            document.getElementById(id).value = candidate[id] ?? "";
        }
        document.getElementById("next_followup_at").value =
            candidate.next_followup_at?.slice(0, 16) || "";
        document.getElementById("current-stage").textContent =
            stageNames[candidate.current_stage] || candidate.current_stage;
        document.getElementById("page-heading").textContent = candidate.name;
        document.getElementById("page-subtitle").textContent = "查看和编辑候选人资料";
        document.getElementById("stage-select").value = candidate.current_stage;
        document.getElementById("stage-next-action").value = candidate.next_action || "";
        document.getElementById("stage-followup-at").value =
            candidate.next_followup_at?.slice(0, 16) || "";
        submitButton.disabled = false;
        stageSubmitButton.disabled = false;
        resumeSubmitButton.disabled = false;
        await loadStageHistory();
        await loadFollowupHistory();
        await loadAttachments();
    } catch (error) {
        showMessage(error.message, "error");
        submitButton.disabled = true;
        if (stageSubmitButton) stageSubmitButton.disabled = true;
        if (resumeSubmitButton) resumeSubmitButton.disabled = true;
    }
}

form.addEventListener("submit", async event => {
    event.preventDefault();
    const data = {
        name: getValue("name"),
        gender: getValue("gender") || null,
        phone: getValue("phone") || null,
        wechat: getValue("wechat") || null,
        email: getValue("email") || null,
        city: getValue("city") || null,
        current_company: getValue("current_company") || null,
        current_position: getValue("current_position") || null,
        work_years: getValue("work_years") === "" ? null : Number(getValue("work_years")),
        education: getValue("education") || null,
        current_salary: getValue("current_salary") || null,
        expected_salary: getValue("expected_salary") || null,
        job_id: getValue("job_id") === "" ? null : Number(getValue("job_id")),
        next_action: getValue("next_action") || null,
        next_followup_at: getValue("next_followup_at") || null,
        notes: getValue("notes") || null
    };
    if (!data.name) {
        showMessage("请填写候选人姓名。", "error");
        return;
    }
    submitButton.disabled = true;
    try {
        if (!candidateId && (data.phone || data.wechat || data.email)) {
            const contacts = JSON.stringify([data.phone, data.wechat, data.email]);
            if (confirmedDuplicateContacts !== contacts) {
                const checkResponse = await fetch("/api/v1/candidates/duplicate-check", {
                    method: "POST",
                    headers: {"Content-Type": "application/json"},
                    body: JSON.stringify({phone: data.phone, wechat: data.wechat, email: data.email})
                });
                if (!checkResponse.ok) throw new Error("重复候选人检查失败，请稍后重试。");
                const matches = await checkResponse.json();
                if (matches.length) {
                    confirmedDuplicateContacts = contacts;
                    showDuplicateWarning(matches);
                    submitButton.textContent = "仍然保存候选人";
                    return;
                }
            }
        }
        const response = await fetch(
            candidateId ? `/api/v1/candidates/${candidateId}` : "/api/v1/candidates",
            {
                method: candidateId ? "PUT" : "POST",
                headers: {"Content-Type": "application/json"},
                body: JSON.stringify(data)
            }
        );
        if (!response.ok) {
            const error = await response.json();
            const detail = typeof error.detail === "string"
                ? error.detail : error.detail?.[0]?.msg || "保存失败，请检查填写内容。";
            throw new Error(detail);
        }
        const candidate = await response.json();
        if (!candidateId) {
            window.location.href = `/candidates/${candidate.id}`;
            return;
        }
        document.getElementById("page-heading").textContent = candidate.name;
        showMessage("保存成功。", "success");
    } catch (error) {
        showMessage(error.message, "error");
    } finally {
        submitButton.disabled = false;
    }
});

for (const id of ["phone", "wechat", "email"]) {
    document.getElementById(id).addEventListener("input", () => {
        if (!duplicateWarning) return;
        confirmedDuplicateContacts = null;
        duplicateWarning.hidden = true;
        submitButton.textContent = "保存候选人";
    });
}

resumeForm?.addEventListener("submit", async event => {
    event.preventDefault();
    document.getElementById("resume-message").hidden = true;
    const file = document.getElementById("resume-file").files[0];
    if (!file) return;
    if (file.size > 20 * 1024 * 1024) {
        showResumeMessage("文件不能超过 20 MB。", "error");
        return;
    }
    const body = new FormData();
    body.append("file", file);
    if (confirmedDuplicateResume === file) body.append("allow_duplicate", "true");
    resumeSubmitButton.disabled = true;
    resumeSubmitButton.textContent = "上传中……";
    try {
        const response = await fetch(`/api/v1/candidates/${candidateId}/attachments`, {
            method: "POST", body
        });
        if (!response.ok) {
            const error = await response.json().catch(() => ({}));
            if (response.status === 409 && Array.isArray(error.detail?.matches)) {
                confirmedDuplicateResume = file;
                showResumeDuplicateWarning(error.detail.matches);
                return;
            }
            const detail = typeof error.detail === "string"
                ? error.detail : error.detail?.[0]?.msg || "上传失败，请稍后重试。";
            throw new Error(detail);
        }
        resumeForm.reset();
        confirmedDuplicateResume = null;
        resumeDuplicateWarning.hidden = true;
        showResumeMessage("简历已上传。", "success");
        await loadAttachments();
    } catch (error) {
        showResumeMessage(error.message, "error");
    } finally {
        resumeSubmitButton.disabled = false;
        resumeSubmitButton.textContent = confirmedDuplicateResume === file ? "仍然上传" : "上传简历";
    }
});

document.getElementById("resume-file")?.addEventListener("change", () => {
    confirmedDuplicateResume = null;
    resumeDuplicateWarning.hidden = true;
    resumeSubmitButton.textContent = "上传简历";
});

document.getElementById("attachment-list")?.addEventListener("click", async event => {
    const previewButton = event.target.closest("[data-preview-id]");
    if (previewButton) {
        previewButton.disabled = true;
        const panel = document.getElementById("resume-text-panel");
        const content = document.getElementById("resume-text-content");
        const meta = document.getElementById("resume-text-meta");
        panel.hidden = false;
        content.textContent = "正在提取文字……";
        meta.textContent = "";
        try {
            const response = await fetch(`/api/v1/attachments/${previewButton.dataset.previewId}/text`);
            const result = await response.json();
            if (!response.ok) throw new Error(typeof result.detail === "string" ? result.detail : "文字提取失败。");
            content.textContent = result.text;
            meta.textContent = `已提取 ${result.char_count} 字${result.page_count == null ? "" : ` · ${result.page_count} 页`}${result.truncated ? " · 只显示前 30000 字" : ""}。仅在本地处理，未进行 AI 分析。`;
        } catch (error) {
            content.textContent = error.message;
        } finally {
            previewButton.disabled = false;
        }
        return;
    }
    const button = event.target.closest("[data-attachment-id]");
    if (!button || !window.confirm("确定删除这份简历吗？文件将从本地移除。")) return;
    button.disabled = true;
    try {
        const response = await fetch(`/api/v1/attachments/${button.dataset.attachmentId}`, {
            method: "DELETE"
        });
        if (!response.ok) throw new Error("删除失败，请稍后重试。");
        showResumeMessage("简历已删除。", "success");
        await loadAttachments();
    } catch (error) {
        showResumeMessage(error.message, "error");
        button.disabled = false;
    }
});

document.getElementById("resume-text-close")?.addEventListener("click", () => {
    document.getElementById("resume-text-panel").hidden = true;
});

stageForm?.addEventListener("submit", async event => {
    event.preventDefault();
    const data = {
        stage: getValue("stage-select"),
        next_action: getValue("stage-next-action") || null,
        followup_at: getValue("stage-followup-at") || null,
        note: getValue("stage-note") || null
    };
    stageSubmitButton.disabled = true;
    try {
        const response = await fetch(`/api/v1/candidates/${candidateId}/stage`, {
            method: "POST",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify(data)
        });
        if (!response.ok) {
            const error = await response.json();
            const detail = typeof error.detail === "string"
                ? error.detail : error.detail?.[0]?.msg || "进度保存失败。";
            throw new Error(detail);
        }
        const candidate = await response.json();
        document.getElementById("current-stage").textContent =
            stageNames[candidate.current_stage] || candidate.current_stage;
        document.getElementById("next_action").value = candidate.next_action || "";
        document.getElementById("next_followup_at").value =
            candidate.next_followup_at?.slice(0, 16) || "";
        document.getElementById("stage-note").value = "";
        showStageMessage("进度已保存。", "success");
        await loadStageHistory();
    } catch (error) {
        showStageMessage(error.message, "error");
    } finally {
        stageSubmitButton.disabled = false;
    }
});

document.getElementById("delete-button")?.addEventListener("click", async event => {
    if (!window.confirm("确定删除这位候选人吗？删除后列表中将不再显示。")) return;
    event.currentTarget.disabled = true;
    try {
        const response = await fetch(`/api/v1/candidates/${candidateId}`, {method: "DELETE"});
        if (!response.ok) throw new Error("删除失败，请稍后重试。");
        window.location.href = "/candidates";
    } catch (error) {
        showMessage(error.message, "error");
        event.currentTarget.disabled = false;
    }
});

loadInitialData();
