const searchForm = document.getElementById("searchForm");
const roomList = document.getElementById("roomList");
const resultCount = document.getElementById("resultCount");
const message = document.getElementById("message");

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
                     alt="${escapeHTML(room.name)}">`;
    }

    return `<div class="image-placeholder">
                ${ui("尚未提供空間照片")}
            </div>`;
}

async function loadRooms() {
    const params = new URLSearchParams();

    const fields = [
        "q",
        "floor",
        "min_capacity",
        "max_capacity",
        "equipment"
    ];

    for (const field of fields) {
        const value = document.getElementById(field).value.trim();

        if (value !== "") {
            params.append(field, value);
        }
    }

    roomList.innerHTML = "";
    resultCount.textContent = "";
    message.textContent = ui("正在載入空間資料...");

    try {
        const response = await fetch("/rooms/?" + params.toString());
        const data = await response.json();

        if (!response.ok) {
            throw new Error(
                typeof data.detail === "string"
                    ? data.detail
                    : ui("查詢條件有誤")
            );
        }

        resultCount.textContent = ui("共 {count} 筆空間", {count: data.count});
        message.textContent = "";

        if (data.count === 0) {
            message.textContent = ui("找不到符合條件的空間。");
            return;
        }

        for (const room of data.rooms) {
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
                        ${ui("查看詳細資訊")}
                    </button>
                </div>
            `;

            card.querySelector(".detail-btn")
                .addEventListener("click", function () {
                    window.location.href =
                        "/rooms-page/" + encodeURIComponent(room.id);
                });

            roomList.appendChild(card);
        }

    } catch (error) {
        message.textContent = error.message;
    }
}

searchForm.addEventListener("submit", function (event) {
    event.preventDefault();
    loadRooms();
});

searchForm.addEventListener("reset", function () {
    setTimeout(loadRooms, 0);
});

loadRooms();
