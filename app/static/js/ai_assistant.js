const aiForm = document.getElementById("ai-draft-form");
const aiButton = document.getElementById("ai-draft-submit");
const aiMessage = document.getElementById("ai-draft-message");
const previewDialog = document.getElementById("ai-send-preview");

function confirmPreview(text) {
    document.getElementById("ai-send-preview-text").textContent = text;
    previewDialog.showModal();
    return new Promise(resolve => {
        const cancel = document.getElementById("ai-send-cancel");
        const confirm = document.getElementById("ai-send-confirm");
        function finish(approved) {
            cancel.removeEventListener("click", onCancel);
            confirm.removeEventListener("click", onConfirm);
            previewDialog.removeEventListener("cancel", onCancel);
            previewDialog.close();
            resolve(approved);
        }
        function onCancel(event) { event.preventDefault(); finish(false); }
        function onConfirm() { finish(true); }
        cancel.addEventListener("click", onCancel);
        confirm.addEventListener("click", onConfirm);
        previewDialog.addEventListener("cancel", onCancel);
    });
}

function showMessage(text, kind = "") {
    aiMessage.hidden = false;
    aiMessage.className = `form-message ${kind}`;
    aiMessage.textContent = text;
}

aiForm.addEventListener("submit", async event => {
    event.preventDefault();
    const task = document.getElementById("ai-task").value;
    const candidateText = document.getElementById("ai-candidate-text").value.trim();
    const jobText = document.getElementById("ai-job-text").value.trim();
    if (task !== "summary" && !jobText) {
        showMessage("请先填写岗位要求。", "error");
        return;
    }
    const description = task === "summary" ? "候选人摘要" : task === "match" ? "岗位匹配要点" : "推荐理由草稿";
    const textToSend = `任务：${description}\n\n候选人材料：\n${candidateText}\n\n岗位要求：\n${jobText || "未提供"}`;
    if (!await confirmPreview(textToSend)) return;
    aiButton.disabled = true;
    showMessage("正在等待模型回复……");
    try {
        const response = await fetch("/api/v1/ai/draft", {
            method: "POST",
            headers: {"Content-Type": "application/json", "X-LieHead-Request": "ai-draft"},
            body: JSON.stringify({task, candidate_text: candidateText, job_text: jobText || null, consent: true})
        });
        const result = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(typeof result.detail === "string" ? result.detail : "生成失败");
        document.getElementById("ai-draft-result").value = result.draft;
        showMessage("草稿已生成。请核对事实并自行修改后再使用。", "success");
    } catch (error) {
        showMessage(error.message, "error");
    } finally {
        aiButton.disabled = false;
    }
});
