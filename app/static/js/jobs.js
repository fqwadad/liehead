async function loadJobs() {

    const loadingElement = document.getElementById("jobs-loading");
    const emptyElement = document.getElementById("jobs-empty");
    const listElement = document.getElementById("jobs-list");

    try {

        // 请求 FastAPI 的岗位接口
        const response = await fetch("/api/v1/jobs");

        if (!response.ok) {
            throw new Error("岗位数据加载失败");
        }

        // 把服务器返回的 JSON 转成 JavaScript 数据
        const jobs = await response.json();

        loadingElement.style.display = "none";

        // 如果没有岗位
        if (jobs.length === 0) {
            emptyElement.style.display = "block";
            return;
        }

        // 遍历数据库返回的岗位
        for (const job of jobs) {

            const card = document.createElement("div");

            card.className = "job-card";

            card.innerHTML = `
                <div class="job-card-main">

                    <h3>
                        <a class="job-card-link" href="/jobs/${job.id}">
                            ${escapeHtml(job.title)}
                        </a>
                    </h3>

                    <div class="job-meta">

                        <span>
                            ${escapeHtml(job.location || "地点未填写")}
                        </span>

                        <span>
                            ${escapeHtml(job.salary_range || "薪资未填写")}
                        </span>

                    </div>

                    <p>
                        ${escapeHtml(job.description || "暂无岗位描述")}
                    </p>

                </div>

                <div class="job-card-actions">
                    <span class="job-card-status">
                        ${formatJobStatus(job.status)}
                    </span>
                    <a class="secondary-button job-action-link" href="/jobs/${job.id}">
                        查看 / 编辑
                    </a>
                </div>
            `;

            listElement.appendChild(card);
        }

    } catch (error) {

        loadingElement.textContent =
            "岗位加载失败，请稍后重试。";

        console.error(error);
    }
}


function escapeHtml(value) {

    const element = document.createElement("div");

    element.textContent = value;

    return element.innerHTML;
}


function formatJobStatus(status) {

    if (status === "active") {
        return "招聘中";
    }

    if (status === "paused") {
        return "暂停";
    }

    if (status === "closed") {
        return "已关闭";
    }

    return status;
}


// 页面加载完成以后自动读取岗位
document.addEventListener(
    "DOMContentLoaded",
    loadJobs
);
