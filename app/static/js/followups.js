const followupList = document.getElementById("followup-list");
const periodButtons = document.querySelectorAll("[data-period]");

async function loadFollowups(period) {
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
            const time = document.createElement("time");
            time.textContent = followup.due_at.replace("T", " ").slice(0, 16);
            details.append(link, sub);
            item.append(details, time);
            followupList.appendChild(item);
        }
    } catch (error) {
        followupList.textContent = error.message;
    }
}

periodButtons.forEach(button => button.addEventListener("click", () => loadFollowups(button.dataset.period)));
loadFollowups("today");
