function escapeHTML(value) {
    const div = document.createElement("div");
    div.textContent = value ?? "";
    return div.innerHTML
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#39;");
}

function safeImageURL(value) {
    if (!value) return "";

    try {
        const url = new URL(value, window.location.origin);

        if (["http:", "https:"].includes(url.protocol)) {
            return escapeHTML(url.href);
        }
    } catch (error) {
        return "";
    }

    return "";
}

function roomImage(room) {
    const imageURL = safeImageURL(room.image_url);

    if (imageURL) {
        return `<img class="room-image"
                     src="${imageURL}"
                     alt="${escapeHTML(ui(room.name))}">`;
    }

    return `<div class="image-placeholder">
                ${ui("尚未提供空間照片")}
            </div>`;
}

function createRoomCard(room, actionLabel, destination) {
    const card = document.createElement("article");
    card.className = "room-card";

    card.innerHTML = `
        ${roomImage(room)}

        <div class="room-content">
            <span class="room-code">
                ${escapeHTML(room.code)}
            </span>

            <h3>${escapeHTML(ui(room.name))}</h3>

            <p>${ui("樓層：")}${escapeHTML(room.floor)}</p>
            <p>${ui("容量：")}${ui("{count} 人", {count: escapeHTML(room.capacity)})}</p>
            <p>${ui("設備：")} ${escapeHTML(roomEquipmentLabel(room.equipment))}</p>

            <button class="detail-btn">
                ${escapeHTML(ui(actionLabel))}
            </button>
        </div>
    `;

    card.querySelector(".detail-btn")
        .addEventListener("click", function () {
            window.location.href = destination;
        });

    return card;
}
