const jobId = window.location.pathname.split("/").pop();

const loadingElement = document.getElementById("job-loading");
const form = document.getElementById("job-form");
const messageElement = document.getElementById("form-message");
const submitButton = document.getElementById("submit-button");
const deleteButton = document.getElementById("delete-button");
const jobCandidatesPanel = document.getElementById("job-candidates-panel");
const jobCandidatesList = document.getElementById("job-candidates-list");
const stageNames = {
    pending_contact: "待沟通", communicating: "沟通中",
    pending_recommendation: "待推荐", recommended: "已推荐",
    client_screening: "甲方筛选", pending_interview: "待面试",
    interviewing: "面试中", pending_feedback: "待反馈",
    offer: "Offer", onboarded: "已入职", paused: "暂缓",
    rejected: "淘汰", candidate_withdrawn: "候选人放弃"
};


async function loadJobCandidates() {
    try {
        const response = await fetch(`/api/v1/candidates?job_id=${encodeURIComponent(jobId)}`);
        if (!response.ok) throw new Error("关联候选人加载失败，请刷新重试。");
        const candidates = await response.json();
        document.getElementById("job-candidates-count").textContent = `（${candidates.length}）`;
        jobCandidatesList.replaceChildren();
        if (!candidates.length) {
            jobCandidatesList.textContent = "这个岗位暂未关联候选人";
            return;
        }
        for (const candidate of candidates.slice(0, 10)) {
            const item = document.createElement("div");
            item.className = "job-candidate-item";
            const details = document.createElement("div");
            const link = document.createElement("a");
            link.href = `/candidates/${candidate.id}`;
            link.textContent = candidate.name;
            const position = document.createElement("small");
            position.textContent = candidate.current_position || "当前职位未填写";
            details.append(link, position);
            const progress = document.createElement("div");
            progress.className = "job-candidate-progress";
            const stage = document.createElement("strong");
            stage.textContent = stageNames[candidate.current_stage] || candidate.current_stage;
            const nextAction = document.createElement("small");
            nextAction.textContent = candidate.next_action || "暂无下一步动作";
            progress.append(stage, nextAction);
            item.append(details, progress);
            jobCandidatesList.appendChild(item);
        }
    } catch (error) {
        jobCandidatesList.textContent = error.message;
    }
}


async function loadJob() {

    try {

        const response = await fetch(`/api/v1/jobs/${jobId}`);

        if (response.status === 404) {
            throw new Error("该岗位不存在或已被删除。");
        }

        if (!response.ok) {
            throw new Error("岗位数据加载失败，请稍后重试。");
        }

        const job = await response.json();

        fillForm(job);

        document.getElementById("job-title").textContent = job.title;
        document.getElementById("job-subtitle").textContent = "查看和编辑岗位信息";

        loadingElement.style.display = "none";
        form.style.display = "block";
        jobCandidatesPanel.hidden = false;
        loadJobCandidates();

    } catch (error) {

        loadingElement.textContent = error.message;
    }
}


function fillForm(job) {

    const fields = [
        "title",
        "location",
        "salary_range",
        "experience_requirement",
        "education_requirement",
        "keywords",
        "description",
        "status",
        "notes"
    ];

    for (const field of fields) {
        document.getElementById(field).value = job[field] || "";
    }
}


form.addEventListener("submit", async function (event) {

    event.preventDefault();

    const jobData = {
        title: getValue("title"),
        location: getValue("location") || null,
        salary_range: getValue("salary_range") || null,
        experience_requirement: getValue("experience_requirement") || null,
        education_requirement: getValue("education_requirement") || null,
        keywords: getValue("keywords") || null,
        description: getValue("description") || null,
        status: getValue("status"),
        notes: getValue("notes") || null
    };

    if (!jobData.title) {
        showMessage("请填写岗位名称。", "error");
        return;
    }

    submitButton.disabled = true;
    submitButton.textContent = "保存中……";

    try {

        const response = await fetch(`/api/v1/jobs/${jobId}`, {
            method: "PUT",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify(jobData)
        });

        if (!response.ok) {
            throw new Error("岗位保存失败，请稍后重试。");
        }

        const job = await response.json();

        document.getElementById("job-title").textContent = job.title;
        showMessage("保存成功。", "success");

    } catch (error) {

        showMessage(error.message, "error");

    } finally {

        submitButton.disabled = false;
        submitButton.textContent = "保存修改";
    }
});


deleteButton.addEventListener("click", async function () {

    const confirmed = window.confirm("确定删除这个岗位吗？此操作无法撤销。");

    if (!confirmed) {
        return;
    }

    deleteButton.disabled = true;
    deleteButton.textContent = "删除中……";

    try {

        const response = await fetch(`/api/v1/jobs/${jobId}`, {
            method: "DELETE"
        });

        if (!response.ok) {
            throw new Error("岗位删除失败，请稍后重试。");
        }

        window.location.href = "/jobs";

    } catch (error) {

        showMessage(error.message, "error");
        deleteButton.disabled = false;
        deleteButton.textContent = "删除岗位";
    }
});


function getValue(fieldId) {
    return document.getElementById(fieldId).value.trim();
}


function showMessage(message, type) {

    messageElement.textContent = message;
    messageElement.className = `form-message ${type}`;
    messageElement.style.display = "block";
}


loadJob();
