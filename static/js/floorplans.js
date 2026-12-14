const floorButtons = document.querySelectorAll("#floorButtons button");

const floorImage = document.getElementById("floorImage");
const mapTitle = document.getElementById("mapTitle");
const originalImage = document.getElementById("originalImage");

const roomListTitle = document.getElementById("roomListTitle");
const floorRoomList = document.getElementById("floorRoomList");
const roomCount = document.getElementById("roomCount");
const message = document.getElementById("message");
const mapMarkers = document.getElementById("mapMarkers");
const mapViewport = document.getElementById("mapViewport");
const roomLocationStatus = document.getElementById("roomLocationStatus");
const locationQuery = new URLSearchParams(window.location.search);
const requestedFloor = locationQuery.get("floor");
const validFloor = Array.from(floorButtons).some((button) => button.dataset.floor === requestedFloor);
const requestedRoom = validFloor ? locationQuery.get("room_id") : null;

let requestNumber = 0;

// Room bounds as [left, top, right, bottom, roundedEnd] in the original image's percentages.
const roomOutlines = {
    "1F": {
        "管112": [63, 46.81, 68.42, 54.37],
        "管113": [63, 54.67, 68.42, 62.37],
        "管115": [63, 62.67, 68.42, 70.37],
    },
    "2F": {
        "管203": [53.75, 46.81, 58.17, 54.37],
        "管204": [48.58, 46.81, 53.58, 54.37],
        "管206": [48.58, 35.56, 53.58, 44.15],
        "管207": [53.75, 35.56, 58.17, 44.15],
        "管210": [63, 35.56, 68.42, 43.26],
        "管212": [63, 46.81, 68.42, 54.37],
        "管213": [63, 54.67, 68.42, 62.37],
        "管215": [63, 62.67, 68.42, 78.37],
        "管217": [63, 78.67, 68.42, 83.85],
        "管226": [52.17, 84.15, 58.42, 94.22],
        "管228": [45.83, 84.15, 52, 94.22],
        "管241": [10.83, 84.15, 19.67, 94.22],
        "管255": [3.42, 54.67, 9.25, 62.37],
        "管260": [3.42, 23.26, 9.25, 38.96],
        "管268": [14, 23.26, 27.25, 45.04, true],
    },
    "3F": {
        "管305": [48.58, 46.81, 52.08, 54.37],
        "管312": [63, 35.56, 68.42, 43.26],
        "管316": [63, 54.67, 68.42, 57.48],
        "管320": [63, 78.67, 68.42, 83.85],
        "管328": [56.67, 84.15, 61, 94.22],
        "管329": [52.17, 84.15, 56.5, 94.22],
        "管331": [47.67, 84.15, 52, 94.22],
        "管350": [3.42, 78.67, 9.25, 83.85],
        "管352": [3.42, 62.67, 9.25, 74.67],
        "管371": [14, 23.26, 27.25, 45.04, true],
    },
    "4F": {
        "管427": [56.67, 84.15, 61, 94.22],
        "管432": [43.25, 84.15, 45.25, 94.22],
        "管443": [10.83, 84.15, 15.17, 94.22],
        "管451": [3.42, 78.67, 9.25, 83.85],
        "管457": [3.42, 46.81, 9.25, 54.37],
    },
    "B1": {
        "管B11": [63, 27.56, 68.42, 44.15],
        "管B15": [63, 66.67, 68.42, 78.37],
    },
};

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
    let highlightedMarker = null;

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
        const bounds = roomOutlines[room.floor]?.[room.code];
        const matchesPosition = bounds && x >= bounds[0] && x <= bounds[2]
            && y >= bounds[1] && y <= bounds[3];
        if (matchesPosition) {
            const [left, top, right, bottom, rounded] = bounds;
            marker.style.left = left + "%";
            marker.style.top = top + "%";
            marker.style.width = (right - left) + "%";
            marker.style.height = (bottom - top) + "%";
            if (rounded) marker.classList.add("map-marker-rounded");
        } else {
            marker.classList.add("map-marker-point");
            marker.style.left = x + "%";
            marker.style.top = y + "%";
        }
        if (String(room.id) === highlightedRoom) {
            marker.classList.add("map-marker-highlighted");
            highlightedMarker = marker;
        }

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

        marker.appendChild(label);

        mapMarkers.appendChild(marker);
    }
    return highlightedMarker;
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
        const marker = renderMapMarkers(data.rooms, highlightedRoom);
        if (marker) {
            const bounds = marker.getBoundingClientRect();
            const viewport = mapViewport.getBoundingClientRect();
            mapViewport.scrollLeft += bounds.left + bounds.width / 2 - viewport.left - viewport.width / 2;
        } else {
            mapViewport.scrollLeft = floor === "1F" || floor === "B1" ? mapViewport.scrollWidth : 0;
        }
        if (highlightedRoom) {
            const target = data.rooms.find((room) => String(room.id) === highlightedRoom);
            roomLocationStatus.hidden = false;
            roomLocationStatus.textContent = target
                ? ui(marker ? "已標示 {room} 的位置" : "{room} 尚未設定平面圖位置", {room: target.code})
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
