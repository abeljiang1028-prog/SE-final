const floorButtons = document.querySelectorAll("#floorButtons button");

const floorImage = document.getElementById("floorImage");
const mapTitle = document.getElementById("mapTitle");
const originalImage = document.getElementById("originalImage");

const roomListTitle = document.getElementById("roomListTitle");
const floorRoomList = document.getElementById("floorRoomList");
const roomCount = document.getElementById("roomCount");
const message = document.getElementById("message");
const mapMarkers = document.getElementById("mapMarkers");
const roomLocationStatus = document.getElementById("roomLocationStatus");
const locationQuery = new URLSearchParams(window.location.search);
const requestedFloor = locationQuery.get("floor");
const validFloor = Array.from(floorButtons).some((button) => button.dataset.floor === requestedFloor);
const requestedRoom = validFloor ? locationQuery.get("room_id") : null;

let requestNumber = 0;

function escapeHTML(value) {

    const div = document.createElement("div");

    div.textContent = value ?? "";

    return div.innerHTML
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#39;");
}

function changeFloor(floor, highlightedRoom = null) {

    for (const button of floorButtons) {

        button.classList.toggle(
            "active",
            button.dataset.floor === floor
        );
    }

    const imageURL =
        "/static/floorplans/" + floor + ".png";

    floorImage.src = imageURL;
    floorImage.alt = ui("{floor} 樓層平面圖", {floor});

    originalImage.href = imageURL;

    mapTitle.textContent =
        ui("{floor} 樓層平面圖", {floor});

    roomListTitle.textContent =
        ui("{floor} 空間清單", {floor});

    mapMarkers.replaceChildren();
    roomLocationStatus.hidden = true;

    loadFloorRooms(floor, highlightedRoom);
}

// 顯示樓層教室位置標記

function renderMapMarkers(rooms, highlightedRoom) {

    mapMarkers.replaceChildren();
    let foundMarker = false;

    for (const room of rooms) {

        // 尚未設定座標的教室不顯示標記

        if (
            room.map_x == null ||
            room.map_y == null
        ) {
            continue;
        }

        const x = Number(room.map_x);
        const y = Number(room.map_y);

        // 確認座標有效

        if (
            !Number.isFinite(x) ||
            !Number.isFinite(y) ||
            x < 0 || x > 100 ||
            y < 0 || y > 100
        ) {
            continue;
        }

        const marker = document.createElement("a");

        marker.className = "map-marker";
        if (String(room.id) === highlightedRoom) {
            marker.classList.add("map-marker-highlighted");
            foundMarker = true;
        }

        marker.style.left = x + "%";
        marker.style.top = y + "%";

        marker.href =
            "/rooms-page/" +
            encodeURIComponent(room.id);

        marker.setAttribute(
            "aria-label",
            ui("查看{room}詳細資訊", {room: room.code})
        );

        const label = document.createElement("span");

        label.className = "marker-label";

        label.textContent = room.code;

        const pin = document.createElement("div");

        pin.className = "map-pin";

        marker.appendChild(label);
        marker.appendChild(pin);

        mapMarkers.appendChild(marker);
    }
    return foundMarker;
}

async function loadFloorRooms(floor, highlightedRoom) {

    const currentRequest = ++requestNumber;

    floorRoomList.replaceChildren();
    roomCount.textContent = "";
    message.textContent = ui("正在載入空間資料...");

    try {

        const response = await fetch(
            "/rooms/?floor=" + encodeURIComponent(floor)
        );

        const data = await response.json();

        if (currentRequest !== requestNumber) {
            return;
        }

        if (!response.ok) {
            throw new Error(ui("無法取得樓層空間資料"));
        }

        roomCount.textContent =
            ui("共 {count} 筆空間", {count: data.count});

        message.textContent = "";
        
        // 顯示教室位置標記
        const foundMarker = renderMapMarkers(data.rooms, highlightedRoom);
        if (highlightedRoom) {
            const target = data.rooms.find((room) => String(room.id) === highlightedRoom);
            roomLocationStatus.hidden = false;
            roomLocationStatus.textContent = target
                ? ui(foundMarker ? "已標示 {room} 的位置" : "{room} 尚未設定平面圖位置", {room: target.code})
                : ui("在此樓層找不到指定空間");
        }

        if (data.count === 0) {

            message.textContent =
                ui("此樓層目前尚未收錄空間資料，仍可瀏覽樓層平面圖。");

            return;
        }

        for (const room of data.rooms) {

            const card = document.createElement("article");

            card.className = "floor-room-card";
            if (String(room.id) === highlightedRoom) {
                card.classList.add("floor-room-highlighted");
            }

            card.innerHTML = `
                <span class="room-code">
                    ${escapeHTML(room.code)}
                </span>

                <h3>
                    ${escapeHTML(ui(room.name))}
                </h3>

                <p>
                    ${ui("容量：")}${ui("{count} 人", {count: escapeHTML(room.capacity)})}
                </p>

                <p>
                    ${ui("設備：")} ${escapeHTML(roomEquipmentLabel(room.equipment))}
                </p>

                <a class="room-link"
                   href="/rooms-page/${encodeURIComponent(room.id)}">
                    ${ui("查看詳細資訊")}
                </a>
            `;

            floorRoomList.appendChild(card);
        }

    } catch (error) {

        if (currentRequest !== requestNumber) {
            return;
        }

        message.textContent = error.message;
    }
}

for (const button of floorButtons) {

    button.addEventListener("click", function () {

        changeFloor(button.dataset.floor);
    });
}

changeFloor(validFloor ? requestedFloor : "1F", requestedRoom);
