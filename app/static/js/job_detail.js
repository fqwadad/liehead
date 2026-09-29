const jobId = window.location.pathname.split("/").pop();

const loadingElement = document.getElementById("job-loading");
const form = document.getElementById("job-form");
const messageElement = document.getElementById("form-message");
const submitButton = document.getElementById("submit-button");
const deleteButton = document.getElementById("delete-button");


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
