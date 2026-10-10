console.log("LieHead frontend loaded.");

const themeChoices = document.querySelectorAll("[data-theme-choice]");
function updateThemeChoices() {
    const currentTheme = document.documentElement.dataset.theme;
    for (const choice of themeChoices) {
        choice.setAttribute("aria-pressed", String(choice.dataset.themeChoice === currentTheme));
    }
}
for (const choice of themeChoices) {
    choice.addEventListener("click", () => {
        const theme = choice.dataset.themeChoice;
        document.documentElement.dataset.theme = theme;
        try { localStorage.setItem("liehead-theme", theme); } catch (_) { /* Browsing still works without storage. */ }
        updateThemeChoices();
    });
}
updateThemeChoices();

const sidebarToggle = document.getElementById("sidebar-toggle");
const appSidebar = document.getElementById("app-sidebar");
if (sidebarToggle && appSidebar) {
    const setSidebarOpen = open => {
        sidebarToggle.setAttribute("aria-expanded", String(open));
        appSidebar.classList.toggle("sidebar-open", open);
    };
    sidebarToggle.addEventListener("click", () => setSidebarOpen(!appSidebar.classList.contains("sidebar-open")));
    document.getElementById("sidebar-close")?.addEventListener("click", () => setSidebarOpen(false));
    document.addEventListener("keydown", event => {
        if (event.key === "Escape") setSidebarOpen(false);
    });
}

fetch("/api/v1/ai/config")
    .then(response => response.ok ? response.json() : null)
    .then(config => {
        const status = document.getElementById("ai-sidebar-status");
        if (status && config?.configured) status.textContent = "AI 已配置";
    })
    .catch(() => {});
