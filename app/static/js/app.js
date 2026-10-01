console.log("LieHead frontend loaded.");

fetch("/api/v1/ai/config")
    .then(response => response.ok ? response.json() : null)
    .then(config => {
        const status = document.getElementById("ai-sidebar-status");
        if (status && config?.configured) status.textContent = "● AI 已配置";
    })
    .catch(() => {});
