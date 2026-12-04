const roomId = document.body.dataset.roomId;

function $(id) {
    return document.getElementById(id);
}

function safeURL(value) {

    if (!value) return null;

    try {
        const url = new URL(value, window.location.origin);

        if (["http:", "https:"].includes(url.protocol)) {
            return url.href;
        }

    } catch (error) {
        return null;
    }

    return null;
}

function showPhoto(room) {

    const container = $("roomPhoto");
    const url = safeURL(room.image_url);

    container.replaceChildren();

    function showPlaceholder() {
        const placeholder = document.createElement("div");

        placeholder.className = "placeholder";
        placeholder.textContent = "尚未提供空間照片";

        container.replaceChildren(placeholder);
    }

    if (!url) {
        showPlaceholder();
        return;
    }

    const img = document.createElement("img");

    img.className = "room-photo";
    img.alt = room.name || "空間照片";
    img.onerror = showPlaceholder;
    img.src = url;

    container.appendChild(img);
}

function showEquipment(equipment) {

    const container = $("roomEquipment");

    container.replaceChildren();

    if (!equipment) {
        container.textContent = "尚未提供設備資訊";
        return;
    }

    const items = equipment.split(/[、，,；;\n]+/);

    for (const item of items) {

        if (!item.trim()) continue;

        const tag = document.createElement("span");

        tag.className = "equipment-tag";
        tag.textContent = item.trim();

        container.appendChild(tag);
    }
}

function showDescription(description) {

    const container = $("roomDescription");
    const sourceLink = $("sourceLink");

    container.replaceChildren();
    sourceLink.hidden = true;

    if (!description) {
        container.textContent = "尚未提供詳細資訊";
        return;
    }

    const lines = description.split("\n");

    for (const line of lines) {

        if (!line.trim()) continue;

        const match = line.match(/^([^：:]+)[：:](.*)$/);

        if (match && match[1].trim() === "資料來源") {

            const url = safeURL(match[2].trim());

            if (url) {
                sourceLink.href = url;
                sourceLink.hidden = false;
            }

            continue;
        }

        const row = document.createElement("div");
        row.className = "info-row";

        if (match) {

            const label = document.createElement("span");
            label.className = "info-label";
            label.textContent = match[1].trim();

            const value = document.createElement("div");
            value.className = "info-value";
            value.textContent = match[2].trim();

            row.append(label, value);

        } else {

            row.textContent = line;
        }

        container.appendChild(row);
    }
}

async function loadRoomDetail() {

    try {

        const response = await fetch(
            "/rooms/" + encodeURIComponent(roomId)
        );

        const room = await response.json();

        if (!response.ok) {
            throw new Error("無法取得空間詳細資料");
        }

        $("roomTitle").textContent =
            `${room.code}｜${room.name}`;

        $("roomFloor").textContent =
            `樓層：${room.floor}`;

        $("roomCapacity").textContent =
            `容量：${room.capacity} 人`;

        document.title =
            `${room.code}｜${room.name}｜暨大管院`;

        showPhoto(room);
        showEquipment(room.equipment);
        showDescription(room.description);

        $("message").hidden = true;
        $("detailContent").hidden = false;

    } catch (error) {

        $("message").textContent = error.message;
    }
}

loadRoomDetail();