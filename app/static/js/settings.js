const aiTestButton = document.getElementById("ai-test-button");
const aiTestMessage = document.getElementById("ai-test-message");

async function loadAIConfig() {
    try {
        const response = await fetch("/api/v1/ai/config");
        if (!response.ok) throw new Error("读取 AI 配置失败。");
        const config = await response.json();
        document.getElementById("ai-base-url").textContent = config.base_url || "未配置";
        document.getElementById("ai-model").textContent = config.model || "未配置";
        document.getElementById("ai-key-status").textContent = config.key_configured ? "已配置（不显示密钥）" : "未配置";
        aiTestButton.disabled = !config.configured;
    } catch (error) {
        document.getElementById("ai-base-url").textContent = error.message;
    }
}

aiTestButton?.addEventListener("click", async () => {
    aiTestButton.disabled = true;
    aiTestButton.textContent = "测试中……";
    aiTestMessage.hidden = false;
    aiTestMessage.className = "form-message";
    aiTestMessage.textContent = "正在连接模型服务……";
    try {
        const response = await fetch("/api/v1/ai/test", {method: "POST"});
        const result = await response.json();
        if (!response.ok) throw new Error(typeof result.detail === "string" ? result.detail : "连接测试失败。");
        aiTestMessage.className = "form-message success";
        aiTestMessage.textContent = `连接成功：${result.reply}`;
    } catch (error) {
        aiTestMessage.className = "form-message error";
        aiTestMessage.textContent = error.message;
    } finally {
        aiTestButton.disabled = false;
        aiTestButton.textContent = "测试连接";
    }
});

loadAIConfig();

const backupButton = document.getElementById("backup-create-button");
const backupMessage = document.getElementById("backup-message");
const backupList = document.getElementById("backup-list");

function showBackupMessage(text, type) {
    backupMessage.hidden = false;
    backupMessage.className = `form-message ${type}`;
    backupMessage.textContent = text;
}

async function loadBackups() {
    try {
        const response = await fetch("/api/v1/backups");
        if (!response.ok) throw new Error("备份列表加载失败。");
        const backups = await response.json();
        backupList.replaceChildren();
        if (!backups.length) {
            backupList.textContent = "暂无备份";
            return;
        }
        for (const backup of backups) {
            const row = document.createElement("div");
            row.className = "backup-row";
            const label = document.createElement("span");
            label.textContent = `${backup.created_at.replace("T", " ").slice(0, 19)} · ${(backup.size_bytes / 1024 / 1024).toFixed(2)} MB`;
            const link = document.createElement("a");
            link.className = "secondary-button";
            link.href = `/api/v1/backups/${encodeURIComponent(backup.filename)}/download`;
            link.textContent = "下载备份";
            row.append(label, link);
            backupList.appendChild(row);
        }
    } catch (error) {
        backupList.textContent = error.message;
    }
}

backupButton?.addEventListener("click", async () => {
    backupButton.disabled = true;
    backupButton.textContent = "备份中……";
    try {
        const response = await fetch("/api/v1/backups", {method: "POST"});
        const result = await response.json();
        if (!response.ok) throw new Error(typeof result.detail === "string" ? result.detail : "备份失败。");
        showBackupMessage("备份已创建，请点击下方“下载备份”并妥善保存。", "success");
        await loadBackups();
    } catch (error) {
        showBackupMessage(error.message, "error");
    } finally {
        backupButton.disabled = false;
        backupButton.textContent = "立即备份";
    }
});

loadBackups();
