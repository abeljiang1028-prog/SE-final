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
                尚未提供空間照片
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
    message.textContent = "正在載入空間資料...";

    try {
        const response = await fetch("/rooms/?" + params.toString());
        const data = await response.json();

        if (!response.ok) {
            throw new Error(
                typeof data.detail === "string"
                    ? data.detail
                    : "查詢條件有誤"
            );
        }

        resultCount.textContent = `共 ${data.count} 筆空間`;
        message.textContent = "";

        if (data.count === 0) {
            message.textContent = "找不到符合條件的空間。";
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

                    <h3>${escapeHTML(room.name)}</h3>

                    <p>樓層：${escapeHTML(room.floor)}</p>
                    <p>容量：${escapeHTML(room.capacity)} 人</p>
                    <p>設備：${escapeHTML(room.equipment || "未提供")}</p>

                    <button class="detail-btn">
                        查看詳細資訊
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

document.getElementById("closeDialog")
    .addEventListener("click", function () {
        roomDialog.close();
    });

loadRooms();