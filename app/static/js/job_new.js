const form = document.getElementById("job-form");

const errorElement = document.getElementById("form-error");

const submitButton = document.getElementById("submit-button");


form.addEventListener("submit", async function (event) {

    // 阻止 HTML 表单默认提交行为
    event.preventDefault();


    // 读取表单数据
    const jobData = {

        title:
            document.getElementById("title").value.trim(),

        location:
            document.getElementById("location").value.trim() || null,

        salary_range:
            document.getElementById("salary_range").value.trim() || null,

        experience_requirement:
            document.getElementById("experience_requirement").value.trim() || null,

        education_requirement:
            document.getElementById("education_requirement").value.trim() || null,

        keywords:
            document.getElementById("keywords").value.trim() || null,

        description:
            document.getElementById("description").value.trim() || null,

        status:
            document.getElementById("status").value,

        notes:
            document.getElementById("notes").value.trim() || null
    };


    // 简单前端校验
    if (!jobData.title) {

        showError("请填写岗位名称。");

        return;
    }


    // 防止连续点击
    submitButton.disabled = true;

    submitButton.textContent = "保存中……";

    errorElement.style.display = "none";


    try {

        const response = await fetch(
            "/api/v1/jobs",
            {
                method: "POST",

                headers: {
                    "Content-Type": "application/json"
                },

                body: JSON.stringify(jobData)
            }
        );


        if (!response.ok) {

            const errorData = await response.json();

            throw new Error(
                errorData.detail || "岗位保存失败"
            );
        }


        // 保存成功后返回岗位列表
        window.location.href = "/jobs";


    } catch (error) {

        showError(error.message);

        submitButton.disabled = false;

        submitButton.textContent = "保存岗位";
    }

});


function showError(message) {

    errorElement.textContent = message;

    errorElement.style.display = "block";
}