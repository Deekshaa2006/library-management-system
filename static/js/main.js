const sidebar = document.querySelector("[data-sidebar]");
const sidebarToggle = document.querySelector("[data-sidebar-toggle]");
const sidebarBackdrop = document.querySelector("[data-sidebar-backdrop]");
const navigationLinks = document.querySelectorAll(".sidebar-nav .nav-link");

function setSidebarOpen(isOpen) {
    if (!sidebar || !sidebarToggle || !sidebarBackdrop) {
        return;
    }

    sidebar.classList.toggle("is-open", isOpen);
    sidebarBackdrop.classList.toggle("is-visible", isOpen);
    document.body.classList.toggle("sidebar-open", isOpen);
    sidebarToggle.setAttribute("aria-expanded", String(isOpen));
    sidebarToggle.setAttribute("aria-label", isOpen ? "Close navigation" : "Open navigation");
}

sidebarToggle?.addEventListener("click", () => {
    setSidebarOpen(sidebarToggle.getAttribute("aria-expanded") !== "true");
});

sidebarBackdrop?.addEventListener("click", () => setSidebarOpen(false));

navigationLinks.forEach((link) => {
    link.addEventListener("click", () => {
        navigationLinks.forEach((item) => item.classList.remove("active"));
        link.classList.add("active");
        setSidebarOpen(false);
    });
});

document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
        setSidebarOpen(false);
    }
});

document.querySelectorAll("[data-confirm-delete]").forEach((form) => {
    form.addEventListener("submit", (event) => {
        if (!window.confirm(form.dataset.confirmDelete)) {
            event.preventDefault();
        }
    });
});

document.querySelectorAll("[data-confirm-return]").forEach((form) => {
    form.addEventListener("submit", (event) => {
        if (!window.confirm(form.dataset.confirmReturn)) {
            event.preventDefault();
        }
    });
});

const issueDateInput = document.querySelector("[data-issue-date]");
const dueDateInput = document.querySelector("[data-due-date]");

function updateDueDatePreview() {
    if (!issueDateInput || !dueDateInput || !issueDateInput.value) {
        return;
    }

    const [year, month, day] = issueDateInput.value.split("-").map(Number);
    const dueDate = new Date(0);
    dueDate.setUTCHours(0, 0, 0, 0);
    dueDate.setUTCFullYear(year, month - 1, day);
    dueDate.setUTCDate(dueDate.getUTCDate() + 14);
    dueDateInput.value = dueDate.toISOString().slice(0, 10);
}

issueDateInput?.addEventListener("input", updateDueDatePreview);
issueDateInput?.addEventListener("change", updateDueDatePreview);
updateDueDatePreview();
