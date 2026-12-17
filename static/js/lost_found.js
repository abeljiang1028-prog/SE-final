const filterForm = document.getElementById("filterForm");
const itemList = document.getElementById("itemList");
const resultCount = document.getElementById("resultCount");
const message = document.getElementById("message");

const createDialog = document.getElementById("createDialog");
const detailDialog = document.getElementById("detailDialog");
const createForm = document.getElementById("createForm");
const createError = document.getElementById("createError");
const openCreateBtn = document.getElementById("openCreateBtn");

const isLoggedIn = document.body.dataset.loggedIn === "true";
const currentUserId = Number(document.body.dataset.userId || 0);
const isAdmin = document.body.dataset.isAdmin === "true";

const POST_TYPE_LABELS = {
    found: "拾獲招領",
    lost: "遺失協尋",
};

const CATEGORY_LABELS = {
    electronics: "3C 電子產品",
    card: "證件 / 票卡",
    stationery: "書籍 / 文具",
    personal: "隨身物品 / 雨具",
    other: "其他物品",
};

const STATUS_LABELS = {
    open: "待認領 / 協尋中",
    claimed: "認領申請中",
    returned: "已歸還",
    closed: "已結案",
};

function escapeHTML(val) {
    const div = document.createElement("div");
    div.textContent = val ?? "";
    return div.innerHTML;
}

function locationText(item) {
    const parts = [];
    if (item.room_code) parts.push(`${item.room_code} ${item.room_name || ""}`.trim());
    if (item.location_text) parts.push(item.location_text);
    return parts.join(" · ") || ui("未指定地點");
}

function renderCardImage(item) {
    if (item.image_url) {
        return `<img class="lf-image" src="${escapeHTML(item.image_url)}" alt="${escapeHTML(item.title)}">`;
    }
    return `
        <div class="lf-placeholder">
            <svg class="ui-icon" aria-hidden="true" viewBox="0 0 24 24" width="28" height="28" fill="none" stroke="currentColor" stroke-width="1.6"><rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="8.5" cy="8.5" r="1.5"/><polyline points="21 15 16 10 5 21"/></svg>
            <span>${ui("未附照片")}</span>
        </div>`;
}

async function loadItems() {
    const params = new URLSearchParams();
    for (const id of ["q", "post_type", "category", "room_id", "status"]) {
        const val = document.getElementById(id).value.trim();
        if (val) params.append(id, val);
    }

    itemList.innerHTML = "";
    resultCount.textContent = "";
    message.textContent = ui("正在載入失物招領資料…");

    try {
        const res = await fetch("/lost-found/?" + params.toString());
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || ui("載入失敗"));

        resultCount.textContent = ui("共 {count} 筆紀錄", { count: data.count });
        message.textContent = "";

        if (data.count === 0) {
            message.textContent = ui("目前沒有符合條件的失物招領紀錄。");
            return;
        }

        for (const item of data.items) {
            const card = document.createElement("article");
            card.className = "lf-card";
            const typeLabel = ui(POST_TYPE_LABELS[item.post_type] || item.post_type);
            const statusLabel = ui(STATUS_LABELS[item.status] || item.status);
            const catLabel = ui(CATEGORY_LABELS[item.category] || item.category);

            card.innerHTML = `
                ${renderCardImage(item)}
                <div class="lf-content">
                    <div class="lf-badges">
                        <span class="lf-badge badge-${escapeHTML(item.post_type)}">${escapeHTML(typeLabel)}</span>
                        <span class="lf-badge badge-status-${escapeHTML(item.status)}">${escapeHTML(statusLabel)}</span>
                        <span class="lf-badge badge-status-closed">${escapeHTML(catLabel)}</span>
                    </div>
                    <h3>${escapeHTML(item.title)}</h3>
                    <div class="lf-meta-block">
                        <p class="lf-meta">${ui("地點：")}${escapeHTML(locationText(item))}</p>
                        <p class="lf-meta">${ui("日期：")}<span class="mono-figure">${escapeHTML(item.event_date || "")}</span></p>
                        <p class="lf-meta">${ui("聯絡 / 保管：")}${escapeHTML(item.contact_info || ui("請見詳情"))}</p>
                    </div>
                    <button type="button" class="detail-btn">${ui("查看詳情")}</button>
                </div>
            `;
            card.querySelector(".detail-btn").addEventListener("click", () => openDetail(item));
            itemList.appendChild(card);
        }
    } catch (err) {
        message.textContent = err.message;
    }
}

function openDetail(item) {
    document.getElementById("detailTitle").textContent = item.title;
    const body = document.getElementById("detailBody");
    const foot = document.getElementById("detailFoot");

    const typeLabel = ui(POST_TYPE_LABELS[item.post_type] || item.post_type);
    const statusLabel = ui(STATUS_LABELS[item.status] || item.status);
    const catLabel = ui(CATEGORY_LABELS[item.category] || item.category);

    body.innerHTML = `
        ${item.image_url ? `<img class="detail-photo" src="${escapeHTML(item.image_url)}" alt="${escapeHTML(item.title)}">` : ""}
        <div class="lf-badges">
            <span class="lf-badge badge-${escapeHTML(item.post_type)}">${escapeHTML(typeLabel)}</span>
            <span class="lf-badge badge-status-${escapeHTML(item.status)}">${escapeHTML(statusLabel)}</span>
            <span class="lf-badge badge-status-closed">${escapeHTML(catLabel)}</span>
        </div>
        <p class="lf-meta"><strong>${ui("地點：")}</strong>${escapeHTML(locationText(item))}</p>
        <p class="lf-meta"><strong>${ui("日期：")}</strong><span class="mono-figure">${escapeHTML(item.event_date || "")}</span></p>
        <p class="lf-meta"><strong>${ui("聯絡 / 保管處：")}</strong>${escapeHTML(item.contact_info || ui("未填寫"))}</p>
        <p class="lf-meta"><strong>${ui("通報人：")}</strong>${escapeHTML(item.reporter_name || "")}</p>
        ${item.claimed_by_name ? `<p class="lf-meta"><strong>${ui("認領人：")}</strong>${escapeHTML(item.claimed_by_name)}</p>` : ""}
        <p class="lf-meta"><strong>${ui("描述：")}</strong>${escapeHTML(item.description || ui("無補充描述"))}</p>
    `;

    foot.innerHTML = "";
    const canManage = isAdmin || (isLoggedIn && currentUserId === item.reporter_id);

    if (item.status === "open") {
        if (isLoggedIn) {
            const claimBtn = document.createElement("button");
            claimBtn.type = "button";
            claimBtn.className = "btn-primary";
            claimBtn.textContent = item.post_type === "found" ? ui("申請認領") : ui("我拾獲了此物品");
            claimBtn.addEventListener("click", () => handleClaim(item.id));
            foot.appendChild(claimBtn);
        } else {
            const loginLink = document.createElement("a");
            loginLink.href = "/login?next=/lost-found-page";
            loginLink.className = "btn-primary-action";
            loginLink.textContent = ui("登入後申請認領");
            foot.appendChild(loginLink);
        }
    }

    if (canManage && item.status !== "returned") {
        const retBtn = document.createElement("button");
        retBtn.type = "button";
        retBtn.className = "btn-primary";
        retBtn.textContent = ui("標記已歸還");
        retBtn.addEventListener("click", () => handleStatus(item.id, "returned"));
        foot.appendChild(retBtn);
    }

    if (canManage && item.status === "claimed") {
        const reopenBtn = document.createElement("button");
        reopenBtn.type = "button";
        reopenBtn.className = "btn-secondary";
        reopenBtn.textContent = ui("退回待認領");
        reopenBtn.addEventListener("click", () => handleStatus(item.id, "open"));
        foot.appendChild(reopenBtn);
    }

    if (canManage && item.status !== "closed") {
        const closeBtn = document.createElement("button");
        closeBtn.type = "button";
        closeBtn.className = "btn-secondary";
        closeBtn.textContent = ui("下架結案");
        closeBtn.addEventListener("click", () => handleStatus(item.id, "closed"));
        foot.appendChild(closeBtn);
    }

    const dismissBtn = document.createElement("button");
    dismissBtn.type = "button";
    dismissBtn.className = "btn-secondary";
    dismissBtn.textContent = ui("關閉");
    dismissBtn.addEventListener("click", () => detailDialog.close());
    foot.appendChild(dismissBtn);

    detailDialog.showModal();
}

async function handleClaim(itemId) {
    const res = await fetch(`/lost-found/${itemId}/claim`, { method: "POST" });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
        alert(data.detail || ui("認領失敗"));
        return;
    }
    detailDialog.close();
    loadItems();
}

async function handleStatus(itemId, status) {
    const res = await fetch(`/lost-found/${itemId}/status`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
        alert(data.detail || ui("更新狀態失敗"));
        return;
    }
    detailDialog.close();
    loadItems();
}

filterForm.addEventListener("submit", (e) => {
    e.preventDefault();
    loadItems();
});

filterForm.addEventListener("reset", () => {
    setTimeout(loadItems, 0);
});

if (openCreateBtn) {
    openCreateBtn.addEventListener("click", () => {
        createForm.reset();
        createError.hidden = true;
        const dateInput = document.getElementById("c_event_date");
        if (dateInput && !dateInput.value) {
            dateInput.value = new Date().toISOString().slice(0, 10);
        }
        createDialog.showModal();
    });
}

document.querySelectorAll("[data-close]").forEach((btn) => {
    btn.addEventListener("click", () => {
        const target = document.getElementById(btn.dataset.close);
        if (target) target.close();
    });
});

createForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    createError.hidden = true;
    const formData = new FormData(createForm);
    try {
        const res = await fetch("/lost-found/", { method: "POST", body: formData });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) {
            createError.textContent = data.detail || ui("發布失敗");
            createError.hidden = false;
            return;
        }
        createDialog.close();
        loadItems();
    } catch {
        createError.textContent = ui("系統錯誤，請稍後再試");
        createError.hidden = false;
    }
});

loadItems();
