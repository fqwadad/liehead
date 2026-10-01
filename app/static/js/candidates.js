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

function currentFilterParams() {
    const params = new URLSearchParams();
    for (const id of ["keyword", "stage", "job_id", "city"]) {
        const value = document.getElementById(id).value.trim();
        if (value) params.set(id, value);
    }
    return params;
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
                <td><a href="/candidates/${candidate.id}">${escapeHtml(candidate.name)}</a></td>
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
    loadCandidates();
});

exportLink.addEventListener("click", () => {
    const params = currentFilterParams().toString();
    exportLink.href = `/api/v1/candidates/export.csv${params ? `?${params}` : ""}`;
});

Promise.all([loadJobs()]).then(loadCandidates).catch(error => {
    message.textContent = error.message;
});
