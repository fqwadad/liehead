const dashboardTodos = document.getElementById("dashboard-todos");
const dashboardStages = document.getElementById("dashboard-stages");

function renderTodo(todo) {
    const item = document.createElement("div");
    item.className = "todo-item";
    const details = document.createElement("div");
    const link = document.createElement("a");
    link.href = `/candidates/${todo.candidate_id}`;
    link.textContent = todo.candidate_name;
    const sub = document.createElement("small");
    sub.textContent = `${todo.job_title || todo.current_position || "未关联岗位"} · ${todo.next_action || "待跟进"}`;
    const time = document.createElement("time");
    time.textContent = todo.due_at.replace("T", " ").slice(0, 16);
    details.append(link, sub);
    item.append(details, time);
    return item;
}

async function loadDashboard() {
    try {
        const [summaryResponse, todosResponse] = await Promise.all([
            fetch("/api/v1/dashboard/summary"),
            fetch("/api/v1/dashboard/todos")
        ]);
        if (!summaryResponse.ok || !todosResponse.ok) throw new Error("首页数据加载失败，请刷新重试。");
        const summary = await summaryResponse.json();
        const todos = await todosResponse.json();
        document.getElementById("today-count").textContent = summary.today_count;
        document.getElementById("overdue-count").textContent = summary.overdue_count;
        document.getElementById("pending-recommendation-count").textContent = summary.pending_recommendation_count;
        document.getElementById("interviewing-count").textContent = summary.interviewing_count;
        dashboardTodos.replaceChildren();
        if (!todos.length) {
            dashboardTodos.textContent = "今天没有待跟进或逾期事项";
            return;
        }
        for (const todo of todos) dashboardTodos.appendChild(renderTodo(todo));
    } catch (error) {
        dashboardTodos.textContent = error.message;
    }
}

loadDashboard();

async function loadStageCounts() {
    try {
        const response = await fetch("/api/v1/dashboard/stages");
        if (!response.ok) throw new Error("招聘阶段统计加载失败，请刷新重试。");
        const stages = await response.json();
        dashboardStages.replaceChildren();
        for (const stage of stages) {
            const link = document.createElement("a");
            link.className = "stage-count-card";
            link.href = `/candidates?stage=${encodeURIComponent(stage.stage)}`;
            const label = document.createElement("span");
            label.textContent = stage.label;
            const count = document.createElement("strong");
            count.textContent = stage.count;
            link.append(label, count);
            dashboardStages.appendChild(link);
        }
    } catch (error) {
        dashboardStages.textContent = error.message;
    }
}

loadStageCounts();
