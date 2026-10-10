const form = document.getElementById("candidate-form");
const candidateId = form.dataset.candidateId;
const message = document.getElementById("form-message");
const submitButton = document.getElementById("submit-button");
const stageForm = document.getElementById("stage-form");
const stageSubmitButton = document.getElementById("stage-submit-button");
const resumeForm = document.getElementById("resume-form");
const resumeSubmitButton = document.getElementById("resume-submit-button");
const screenshotForm = document.getElementById("screenshot-form");
const screenshotSubmitButton = document.getElementById("screenshot-submit-button");
const communicationForm = document.getElementById("communication-form");
const communicationSubmitButton = document.getElementById("communication-submit-button");
const communicationCancelButton = document.getElementById("communication-cancel-button");
let editingCommunicationId = null;
let communicationCache = new Map();
const tagForm = document.getElementById("tag-form");
const tagSubmitButton = document.getElementById("tag-submit-button");
const followupTaskForm = document.getElementById("followup-task-form");
const followupTaskSubmitButton = document.getElementById("followup-task-submit-button");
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
const communicationTypeNames = {
    boss: "BOSS 直聘", wechat: "微信", phone: "电话", other: "其他"
};

function localDateTimeValue(date = new Date()) {
    const pad = value => String(value).padStart(2, "0");
    return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`
        + `T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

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

function showFollowupTaskMessage(text, type) {
    const element = document.getElementById("followup-task-message");
    element.textContent = text;
    element.className = `form-message ${type}`;
    element.hidden = false;
}

async function loadFollowupTasks() {
    const list = document.getElementById("followup-task-list");
    try {
        const response = await fetch(`/api/v1/candidates/${candidateId}/followup-tasks`);
        if (!response.ok) throw new Error("跟进事项加载失败。");
        const tasks = await response.json();
        if (!tasks.length) {
            list.textContent = "暂无独立跟进事项";
            return;
        }
        list.replaceChildren();
        for (const task of tasks) {
            const item = document.createElement("div");
            item.className = "stage-history-item";
            const header = document.createElement("div");
            const title = document.createElement("strong");
            title.textContent = task.title;
            const time = document.createElement("time");
            const statusName = {pending: "待办", completed: "已完成", cancelled: "已取消"}[task.status] || task.status;
            time.textContent = `${task.due_at.replace("T", " ").slice(0, 16)} · ${statusName}`;
            header.append(title, time);
            item.appendChild(header);
            if (task.description) {
                const description = document.createElement("p");
                description.textContent = task.description;
                item.appendChild(description);
            }
            if (task.completion_note) {
                const note = document.createElement("p");
                note.textContent = `完成备注：${task.completion_note}`;
                item.appendChild(note);
            }
            if (task.status === "pending") {
                const actions = document.createElement("div");
                actions.className = "followup-task-actions";
                for (const [action, label, className] of [
                    ["complete", "标记完成", "secondary-button"],
                    ["cancel", "取消事项", "danger-button"]
                ]) {
                    const button = document.createElement("button");
                    button.type = "button";
                    button.className = className;
                    button.dataset.taskAction = action;
                    button.dataset.taskId = task.id;
                    button.textContent = label;
                    actions.appendChild(button);
                }
                item.appendChild(actions);
            }
            list.appendChild(item);
        }
    } catch (error) {
        list.textContent = error.message;
    }
}

function showCommunicationMessage(text, type) {
    const element = document.getElementById("communication-message");
    element.textContent = text;
    element.className = `form-message ${type}`;
    element.hidden = false;
}

function resetCommunicationForm() {
    if (!communicationForm) return;
    editingCommunicationId = null;
    communicationForm.reset();
    document.getElementById("communication-occurred-at").value = localDateTimeValue();
    communicationSubmitButton.textContent = "保存沟通记录";
    communicationCancelButton.hidden = true;
}

function showTagMessage(text, type) {
    const element = document.getElementById("tag-message");
    element.textContent = text;
    element.className = `form-message ${type}`;
    element.hidden = false;
}

async function loadCandidateTags() {
    const response = await fetch(`/api/v1/candidates/${candidateId}/tags`);
    if (!response.ok) throw new Error("候选人标签加载失败。");
    const result = await response.json();
    document.getElementById("candidate-tags").value = result.tags.join("，");
}

async function loadCommunications() {
    const list = document.getElementById("communication-list");
    try {
        const response = await fetch(`/api/v1/candidates/${candidateId}/communications`);
        if (!response.ok) throw new Error("沟通记录加载失败。");
        const communications = await response.json();
        communicationCache = new Map(communications.map(item => [item.id, item]));
        if (!communications.length) {
            list.textContent = "暂无沟通记录";
            return;
        }
        list.replaceChildren();
        for (const communication of communications) {
            const item = document.createElement("div");
            item.className = "stage-history-item communication-item";
            const header = document.createElement("div");
            header.className = "communication-item-header";
            const details = document.createElement("div");
            const channel = document.createElement("strong");
            channel.textContent = communicationTypeNames[communication.communication_type]
                || communication.communication_type;
            const occurredAt = document.createElement("time");
            occurredAt.textContent = communication.occurred_at.replace("T", " ").slice(0, 16);
            details.append(channel, occurredAt);
            const actions = document.createElement("div");
            actions.className = "attachment-actions";
            const editButton = document.createElement("button");
            editButton.className = "secondary-button";
            editButton.type = "button";
            editButton.dataset.editCommunicationId = communication.id;
            editButton.textContent = "编辑";
            const deleteButton = document.createElement("button");
            deleteButton.className = "danger-button";
            deleteButton.type = "button";
            deleteButton.dataset.communicationId = communication.id;
            deleteButton.textContent = "删除";
            actions.append(editButton, deleteButton);
            header.append(details, actions);
            const content = document.createElement("p");
            content.textContent = communication.content;
            item.append(header, content);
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

function showScreenshotMessage(text, type) {
    const element = document.getElementById("screenshot-message");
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
    const screenshotList = document.getElementById("screenshot-list");
    document.getElementById("resume-text-panel").hidden = true;
    document.getElementById("screenshot-preview-panel").hidden = true;
    document.getElementById("screenshot-preview-image").removeAttribute("src");
    try {
        const response = await fetch(`/api/v1/candidates/${candidateId}/attachments`);
        if (!response.ok) throw new Error("附件列表加载失败。");
        const attachments = await response.json();
        list.replaceChildren();
        screenshotList.replaceChildren();
        const resumes = attachments.filter(attachment => attachment.type === "resume");
        const screenshots = attachments.filter(attachment => attachment.type === "screenshot");
        if (!resumes.length) list.textContent = "尚未上传简历";
        if (!screenshots.length) screenshotList.textContent = "尚未上传截图";
        for (const attachment of resumes) {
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
        for (const attachment of screenshots) {
            const item = document.createElement("div");
            item.className = "attachment-item";
            item.innerHTML = `
                <div>
                    <strong>${escapeHtml(attachment.original_name)}</strong>
                    <small>${escapeHtml(attachment.created_at.replace("T", " ").slice(0, 16))}</small>
                </div>
                <div class="attachment-actions">
                    <button class="secondary-button" type="button" data-view-id="${attachment.id}">预览</button>
                    <a class="secondary-button" href="/api/v1/attachments/${attachment.id}/download">下载</a>
                    <button class="danger-button" type="button" data-screenshot-id="${attachment.id}">删除</button>
                </div>
            `;
            screenshotList.appendChild(item);
        }
    } catch (error) {
        list.textContent = error.message;
        screenshotList.textContent = error.message;
    }
}

async function loadInitialData() {
    if (candidateId) {
        submitButton.disabled = true;
        stageSubmitButton.disabled = true;
        resumeSubmitButton.disabled = true;
        screenshotSubmitButton.disabled = true;
        communicationSubmitButton.disabled = true;
        tagSubmitButton.disabled = true;
        followupTaskSubmitButton.disabled = true;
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
        screenshotSubmitButton.disabled = false;
        communicationSubmitButton.disabled = false;
        tagSubmitButton.disabled = false;
        followupTaskSubmitButton.disabled = false;
        try {
            await loadCandidateTags();
        } catch (error) {
            showTagMessage(error.message, "error");
            tagSubmitButton.disabled = true;
        }
        await loadStageHistory();
        await loadFollowupHistory();
        await loadFollowupTasks();
        await loadCommunications();
        await loadAttachments();
    } catch (error) {
        showMessage(error.message, "error");
        submitButton.disabled = true;
        if (stageSubmitButton) stageSubmitButton.disabled = true;
        if (resumeSubmitButton) resumeSubmitButton.disabled = true;
        if (screenshotSubmitButton) screenshotSubmitButton.disabled = true;
        if (communicationSubmitButton) communicationSubmitButton.disabled = true;
        if (tagSubmitButton) tagSubmitButton.disabled = true;
        if (followupTaskSubmitButton) followupTaskSubmitButton.disabled = true;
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

screenshotForm?.addEventListener("submit", async event => {
    event.preventDefault();
    document.getElementById("screenshot-message").hidden = true;
    const file = document.getElementById("screenshot-file").files[0];
    if (!file) return;
    if (file.size > 10 * 1024 * 1024) {
        showScreenshotMessage("截图不能超过 10 MB。", "error");
        return;
    }
    const body = new FormData();
    body.append("file", file);
    screenshotSubmitButton.disabled = true;
    screenshotSubmitButton.textContent = "上传中……";
    try {
        const response = await fetch(`/api/v1/candidates/${candidateId}/attachments/screenshots`, {
            method: "POST", body
        });
        if (!response.ok) {
            const error = await response.json().catch(() => ({}));
            const detail = typeof error.detail === "string"
                ? error.detail : error.detail?.[0]?.msg || "上传失败，请稍后重试。";
            throw new Error(detail);
        }
        screenshotForm.reset();
        showScreenshotMessage("截图已上传。", "success");
        await loadAttachments();
    } catch (error) {
        showScreenshotMessage(error.message, "error");
    } finally {
        screenshotSubmitButton.disabled = false;
        screenshotSubmitButton.textContent = "上传截图";
    }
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

document.getElementById("screenshot-list")?.addEventListener("click", async event => {
    const viewButton = event.target.closest("[data-view-id]");
    if (viewButton) {
        const panel = document.getElementById("screenshot-preview-panel");
        const image = document.getElementById("screenshot-preview-image");
        const name = viewButton.closest(".attachment-item").querySelector("strong").textContent;
        document.getElementById("screenshot-preview-title").textContent = name;
        image.alt = name;
        image.src = `/api/v1/attachments/${viewButton.dataset.viewId}/view`;
        panel.hidden = false;
        return;
    }
    const button = event.target.closest("[data-screenshot-id]");
    if (!button || !window.confirm("确定删除这张截图吗？文件将从本地移除。")) return;
    button.disabled = true;
    try {
        const response = await fetch(`/api/v1/attachments/${button.dataset.screenshotId}`, {
            method: "DELETE"
        });
        if (!response.ok) throw new Error("删除失败，请稍后重试。");
        showScreenshotMessage("截图已删除。", "success");
        await loadAttachments();
    } catch (error) {
        showScreenshotMessage(error.message, "error");
        button.disabled = false;
    }
});

document.getElementById("screenshot-preview-close")?.addEventListener("click", () => {
    document.getElementById("screenshot-preview-panel").hidden = true;
    document.getElementById("screenshot-preview-image").removeAttribute("src");
});

document.getElementById("screenshot-preview-image")?.addEventListener("error", () => {
    document.getElementById("screenshot-preview-panel").hidden = true;
    showScreenshotMessage("截图预览失败，文件可能已被移除。", "error");
});

if (communicationForm) {
    document.getElementById("communication-occurred-at").value = localDateTimeValue();
}

tagForm?.addEventListener("submit", async event => {
    event.preventDefault();
    const tags = getValue("candidate-tags").split(/[,，]/).map(value => value.trim()).filter(Boolean);
    tagSubmitButton.disabled = true;
    try {
        const response = await fetch(`/api/v1/candidates/${candidateId}/tags`, {
            method: "PUT",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify({tags})
        });
        if (!response.ok) {
            const error = await response.json().catch(() => ({}));
            const detail = typeof error.detail === "string"
                ? error.detail : error.detail?.[0]?.msg || "标签保存失败。";
            throw new Error(detail);
        }
        const result = await response.json();
        document.getElementById("candidate-tags").value = result.tags.join("，");
        showTagMessage("标签已保存。", "success");
    } catch (error) {
        showTagMessage(error.message, "error");
    } finally {
        tagSubmitButton.disabled = false;
    }
});

communicationForm?.addEventListener("submit", async event => {
    event.preventDefault();
    const data = {
        communication_type: getValue("communication-type"),
        occurred_at: getValue("communication-occurred-at"),
        content: getValue("communication-content")
    };
    if (!data.content) {
        showCommunicationMessage("请填写沟通内容。", "error");
        return;
    }
    communicationSubmitButton.disabled = true;
    const editingId = editingCommunicationId;
    try {
        const url = `/api/v1/candidates/${candidateId}/communications${editingId ? `/${editingId}` : ""}`;
        const response = await fetch(url, {
            method: editingId ? "PUT" : "POST",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify(data)
        });
        if (!response.ok) {
            const error = await response.json().catch(() => ({}));
            const detail = typeof error.detail === "string"
                ? error.detail : error.detail?.[0]?.msg || "保存失败，请检查填写内容。";
            throw new Error(detail);
        }
        resetCommunicationForm();
        showCommunicationMessage(editingId ? "沟通记录已更新。" : "沟通记录已保存。", "success");
        await loadCommunications();
    } catch (error) {
        showCommunicationMessage(error.message, "error");
    } finally {
        communicationSubmitButton.disabled = false;
    }
});

communicationCancelButton?.addEventListener("click", () => {
    resetCommunicationForm();
    document.getElementById("communication-message").hidden = true;
});

document.getElementById("communication-list")?.addEventListener("click", async event => {
    if (communicationSubmitButton.disabled) return;
    const editButton = event.target.closest("[data-edit-communication-id]");
    if (editButton) {
        const record = communicationCache.get(Number(editButton.dataset.editCommunicationId));
        if (!record) {
            showCommunicationMessage("这条记录已变化，请刷新页面。", "error");
            return;
        }
        editingCommunicationId = record.id;
        document.getElementById("communication-type").value = record.communication_type;
        document.getElementById("communication-occurred-at").value = record.occurred_at.slice(0, 16);
        document.getElementById("communication-content").value = record.content;
        communicationSubmitButton.textContent = "保存修改";
        communicationCancelButton.hidden = false;
        document.getElementById("communication-message").hidden = true;
        communicationForm.scrollIntoView({behavior: "smooth", block: "center"});
        document.getElementById("communication-content").focus();
        return;
    }
    const button = event.target.closest("[data-communication-id]");
    if (!button || !window.confirm("确定删除这条沟通记录吗？删除后无法恢复。")) return;
    button.disabled = true;
    try {
        const response = await fetch(
            `/api/v1/candidates/${candidateId}/communications/${button.dataset.communicationId}`,
            {method: "DELETE"}
        );
        if (!response.ok) throw new Error("删除失败，请稍后重试。");
        if (editingCommunicationId === Number(button.dataset.communicationId)) resetCommunicationForm();
        showCommunicationMessage("沟通记录已删除。", "success");
        await loadCommunications();
    } catch (error) {
        showCommunicationMessage(error.message, "error");
        button.disabled = false;
    }
});

followupTaskForm?.addEventListener("submit", async event => {
    event.preventDefault();
    const data = {
        title: getValue("followup-task-title"),
        due_at: getValue("followup-task-due-at"),
        description: getValue("followup-task-description") || null
    };
    followupTaskSubmitButton.disabled = true;
    try {
        const response = await fetch(`/api/v1/candidates/${candidateId}/followup-tasks`, {
            method: "POST",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify(data)
        });
        if (!response.ok) {
            const error = await response.json().catch(() => ({}));
            const detail = typeof error.detail === "string"
                ? error.detail : error.detail?.[0]?.msg || "添加跟进事项失败。";
            throw new Error(detail);
        }
        followupTaskForm.reset();
        showFollowupTaskMessage("跟进事项已添加。", "success");
        await loadFollowupTasks();
    } catch (error) {
        showFollowupTaskMessage(error.message, "error");
    } finally {
        followupTaskSubmitButton.disabled = false;
    }
});

document.getElementById("followup-task-list")?.addEventListener("click", async event => {
    const button = event.target.closest("[data-task-action]");
    if (!button) return;
    const action = button.dataset.taskAction;
    let body;
    if (action === "complete") {
        const note = window.prompt("完成这项跟进？可填写完成备注；取消则不保存。", "");
        if (note === null) return;
        if (note.length > 1000) {
            showFollowupTaskMessage("完成备注不能超过 1000 字。", "error");
            return;
        }
        body = JSON.stringify({note: note.trim() || null});
    } else if (action === "cancel") {
        if (!window.confirm("确定取消这项跟进吗？记录会保留在候选人详情中。")) return;
    } else return;
    button.disabled = true;
    try {
        const response = await fetch(`/api/v1/followup-tasks/${button.dataset.taskId}/${action}`, {
            method: "POST",
            ...(body ? {headers: {"Content-Type": "application/json"}, body} : {})
        });
        if (!response.ok) {
            const error = await response.json().catch(() => ({}));
            throw new Error(typeof error.detail === "string" ? error.detail : "处理跟进事项失败。");
        }
        showFollowupTaskMessage(action === "complete" ? "跟进事项已完成。" : "跟进事项已取消。", "success");
        await loadFollowupTasks();
    } catch (error) {
        showFollowupTaskMessage(error.message, "error");
        button.disabled = false;
    }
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
