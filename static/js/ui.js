const uiEnglish = document.getElementById("ui-english");
const uiLabels = uiEnglish ? JSON.parse(uiEnglish.textContent) : {};

function ui(message, values = {}) {
    if (typeof message !== "string") return ui("系統錯誤");
    const translation = Object.hasOwn(uiLabels, message) ? uiLabels[message] : message;
    return translation.replace(/\{(\w+)\}/g, (token, key) => Object.hasOwn(values, key) ? values[key] : token);
}

function uiEscape(value) {
    const element = document.createElement("span");
    element.textContent = value ?? "";
    return element.innerHTML;
}

function bookingItemName(item) {
    return uiEnglish && item.name_en ? item.name_en : ui(item.name);
}

function roomEquipmentItems(value) {
    return (value || "").split(/[、，,；;\n]+/).map((item) => item.trim()).filter(Boolean);
}

function roomEquipmentLabel(value) {
    if (!value) return ui("未提供");
    if (!uiEnglish) return value;
    return roomEquipmentItems(value).map((item) => ui(item)).join(", ");
}

function roomDetailValue(value) {
    if (!uiEnglish) return value;
    const room = /^(管\d+)(教室|研討室|會議室|默契咖啡)$/.exec(value);
    return room ? ui(room[2]) + " " + room[1] : ui(value);
}

document.addEventListener("click", (event) => {
    for (const menu of document.querySelectorAll(".site-menu[open]")) {
        if (!menu.contains(event.target) || event.target.closest(".site-menu-panel a, .site-menu-panel button")) {
            menu.open = false;
        }
    }
});

document.addEventListener("DOMContentLoaded", () => {
    for (const menu of document.querySelectorAll(".site-menu")) {
        let closeTimer;

        menu.addEventListener("pointerenter", (event) => {
            if (event.pointerType !== "mouse") return;
            clearTimeout(closeTimer);
            menu.open = true;
        });

        menu.addEventListener("pointerleave", (event) => {
            if (event.pointerType !== "mouse") return;
            clearTimeout(closeTimer);
            closeTimer = setTimeout(() => {
                if (!menu.querySelector(":focus-visible")) menu.open = false;
            }, 150);
        });
    }
});

document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape") return;
    const menu = document.querySelector(".site-menu[open]");
    if (menu) {
        menu.open = false;
        menu.querySelector("summary").focus();
    }
});
