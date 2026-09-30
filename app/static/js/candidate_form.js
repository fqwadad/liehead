const form = document.getElementById("candidate-form");
const candidateId = form.dataset.candidateId;
const message = document.getElementById("form-message");
const submitButton = document.getElementById("submit-button");
const stageForm = document.getElementById("stage-form");
const stageSubmitButton = document.getElementById("stage-submit-button");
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

async function loadInitialData() {
    if (candidateId) {
        submitButton.disabled = true;
        stageSubmitButton.disabled = true;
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
        if (!candidateId) return;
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
        await loadStageHistory();
    } catch (error) {
        showMessage(error.message, "error");
        submitButton.disabled = true;
        if (stageSubmitButton) stageSubmitButton.disabled = true;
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
