const followupList = document.getElementById("followup-list");
const periodButtons = document.querySelectorAll("[data-period]");
const followupMessage = document.getElementById("followup-message");
let activePeriod = "today";

async function loadFollowups(period) {
    activePeriod = period;
    followupList.textContent = "正在加载……";
    periodButtons.forEach(button => button.classList.toggle("active", button.dataset.period === period));
    try {
        const response = await fetch(`/api/v1/followups?period=${period}`);
        if (!response.ok) throw new Error("跟进列表加载失败，请刷新重试。");
        const followups = await response.json();
        followupList.replaceChildren();
        if (!followups.length) {
            followupList.textContent = "这个时间范围内暂无待跟进候选人";
            return;
        }
        for (const followup of followups) {
            const item = document.createElement("div");
            item.className = "todo-item";
            const details = document.createElement("div");
            const link = document.createElement("a");
            link.href = `/candidates/${followup.candidate_id}`;
            link.textContent = followup.candidate_name;
            const sub = document.createElement("small");
            sub.textContent = `${followup.job_title || followup.current_position || "未关联岗位"} · ${followup.next_action || "待跟进"}`;
            if (followup.description) {
                const description = document.createElement("small");
                description.textContent = followup.description;
                details.append(link, sub, description);
            } else {
                details.append(link, sub);
            }
            const time = document.createElement("time");
            time.textContent = followup.due_at.replace("T", " ").slice(0, 16);
            const actions = document.createElement("div");
            actions.className = "todo-actions";
            const completeButton = document.createElement("button");
            completeButton.className = "secondary-button";
            completeButton.type = "button";
            if (followup.task_id != null) {
                completeButton.dataset.completeTaskId = followup.task_id;
            } else {
                completeButton.dataset.completeCandidateId = followup.candidate_id;
            }
            completeButton.textContent = "标记完成";
            actions.append(time, completeButton);
            item.append(details, actions);
            followupList.appendChild(item);
        }
    } catch (error) {
        followupList.textContent = error.message;
    }
}

followupList.addEventListener("click", async event => {
    const button = event.target.closest("[data-complete-candidate-id], [data-complete-task-id]");
    if (!button) return;
    const note = window.prompt("完成这次跟进？可填写完成备注（留空也可以）；取消则不保存。", "");
    if (note === null) return;
    if (note.length > 1000) {
        followupMessage.textContent = "完成备注不能超过 1000 字。";
        followupMessage.className = "form-message error";
        followupMessage.hidden = false;
        return;
    }
    button.disabled = true;
    try {
        const url = button.dataset.completeTaskId
            ? `/api/v1/followup-tasks/${button.dataset.completeTaskId}/complete`
            : `/api/v1/followups/${button.dataset.completeCandidateId}/complete`;
        const response = await fetch(url, {
            method: "POST",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify({note: note.trim() || null})
        });
        if (!response.ok) {
            const error = await response.json().catch(() => ({}));
            throw new Error(typeof error.detail === "string" ? error.detail : "标记完成失败，请重试。");
        }
        followupMessage.textContent = "已完成跟进，记录可在候选人详情页查看。";
        followupMessage.className = "form-message success";
        followupMessage.hidden = false;
        await loadFollowups(activePeriod);
    } catch (error) {
        followupMessage.textContent = error.message;
        followupMessage.className = "form-message error";
        followupMessage.hidden = false;
        button.disabled = false;
    }
});

periodButtons.forEach(button => button.addEventListener("click", () => {
    const period = button.dataset.period;
    window.history.replaceState(null, "", `/followups?period=${period}`);
    loadFollowups(period);
}));
const requestedPeriod = new URLSearchParams(window.location.search).get("period");
loadFollowups(["today", "week", "overdue", "all"].includes(requestedPeriod) ? requestedPeriod : "today");
