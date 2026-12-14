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
        placeholder.textContent = ui("尚未提供空間照片");

        container.replaceChildren(placeholder);
    }

    if (!url) {
        showPlaceholder();
        return;
    }

    const img = document.createElement("img");

    img.className = "room-photo";
    img.alt = ui(room.name || "空間照片");
    img.onerror = showPlaceholder;
    img.src = url;

    container.appendChild(img);
}

function showEquipment(equipment) {

    const container = $("roomEquipment");

    container.replaceChildren();

    if (!equipment) {
        container.textContent = ui("尚未提供設備資訊");
        return;
    }

    for (const item of roomEquipmentItems(equipment)) {

        const tag = document.createElement("span");

        tag.className = "equipment-tag";
        tag.textContent = ui(item);

        container.appendChild(tag);
    }
}

function showDescription(description) {

    const container = $("roomDescription");
    const sourceLink = $("sourceLink");

    container.replaceChildren();
    sourceLink.hidden = true;

    if (!description) {
        container.textContent = ui("尚未提供詳細資訊");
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
            label.textContent = ui(match[1].trim());

            const value = document.createElement("div");
            value.className = "info-value";
            value.textContent = roomDetailValue(match[2].trim());

            row.append(label, value);

        } else {

            row.textContent = line;
        }

        container.appendChild(row);
    }
}

// 顯示教室所在樓層及位置

function showFloorMap(room) {

    const container = $("roomFloorMap");
    const status = $("mapStatus");

    container.replaceChildren();

    const floors = ["B1", "1F", "2F", "3F", "4F", "5F"];
    const guideLink = $("floorGuideLink");

    // 確認樓層是否有效

    if (!floors.includes(room.floor)) {
        status.textContent = ui("尚未提供此樓層平面圖");
        guideLink.textContent = ui("查看完整樓層導覽 →");
        return;
    }

    const destination = new URLSearchParams({floor: room.floor, room_id: room.id});
    guideLink.href = "/floorplans-page?" + destination.toString() + "#mapTitle";

    // 建立平面圖容器

    const viewport = document.createElement("div");
    viewport.className = "floor-map-viewport detail-floor-map";
    viewport.dataset.floor = room.floor;
    const crop = document.createElement("div");
    crop.className = "floor-map-crop";
    crop.dataset.floor = room.floor;
    const leftEdge = {B1: 30, "1F": 16}[room.floor];
    if (leftEdge && (room.map_x == null || Number(room.map_x) >= leftEdge)) {
        crop.classList.add("detail-map-tight");
    }
    const map = document.createElement("div");
    map.className = "floor-map-surface";
    crop.appendChild(map);
    viewport.appendChild(crop);

    // 載入對應樓層圖片

    const img = document.createElement("img");

    img.className = "floor-map-image";
    img.width = 7680;
    img.height = 4320;

    img.src = "/static/floorplans/" + room.floor + ".png";

    img.alt = ui("{floor} 樓層平面圖", {floor: room.floor});

    img.onerror = function () {
        container.replaceChildren();
        status.textContent = ui("無法載入樓層平面圖");
    };

    map.appendChild(img);

    container.appendChild(viewport);

    // 檢查教室是否已設定座標

    if (room.map_x == null || room.map_y == null) {
        status.textContent = ui("此空間尚未設定位置");
        return;
    }

    const x = Number(room.map_x);
    const y = Number(room.map_y);

    // 檢查座標是否有效

    if (
        !Number.isFinite(x) ||
        !Number.isFinite(y) ||
        x < 0 || x > 100 ||
        y < 0 || y > 100
    ) {
        status.textContent = ui("此空間的位置座標無效");
        return;
    }

    // 建立教室定位標記

    const marker = document.createElement("div");

    marker.className = "detail-map-marker";

    marker.style.left = x + "%";
    marker.style.top = y + "%";

    // 建立教室編號

    const label = document.createElement("span");

    label.className = "detail-marker-label";

    label.textContent = room.code;

    // 建立紅色定位圖示

    const pin = document.createElement("div");

    pin.className = "detail-map-pin";

    marker.append(label, pin);

    map.appendChild(marker);

    status.textContent =
        ui("目前位置：") + " " + room.code + "｜" + ui(room.name);
}

// 360° 全景瀏覽
const panoramaCredits = {
    "/static/panoramas/b1.jpg": [
        "DerMische",
        "Bahnhof-Mooskamp_Werkshalle-innen.jpg"
    ],
    "/static/panoramas/2f.jpg": [
        "Waldyrious",
        "Biblioteca_Pública_de_Évora_-_Hall_de_entrada_(360_panorama).jpg"
    ],
    "/static/panoramas/3f.jpg": [
        "Waldyrious",
        "Biblioteca_Pública_de_Évora_-_Sala_de_exposições_(360_panorama).jpg"
    ],
    "/static/panoramas/4f.jpg": [
        "Waldyrious",
        "Biblioteca_Pública_de_Évora_-_Sala_Nova_(360_panorama).jpg"
    ]
};

function showPanorama(room) {

    const container = $("panorama");
    const message = $("panoramaMessage");

    const url = safeURL(room.panorama_url);

    // 檢查是否有全景照片

    if (!url) {
        container.style.display = "none";
        message.textContent = ui("尚未提供全景照片");
        return;
    }

    // 檢查 Pannellum 是否成功載入

    if (typeof pannellum === "undefined") {
        message.textContent = ui("無法載入全景瀏覽器");
        return;
    }

    container.style.display = "block";

    const path = new URL(url).pathname;
    const credit = panoramaCredits[path];
    message.textContent = credit || path === "/static/panoramas/test.jpg"
        ? ui("樓層示意全景，非實際教室。拖曳旋轉，使用滾輪縮放。")
        : ui("拖曳滑鼠旋轉視角，使用滾輪縮放");

    if (credit) {
        const [author, file] = credit;
        const source = $("panoramaCredit");
        $("panoramaSource").href = "https://commons.wikimedia.org/wiki/File:" + encodeURIComponent(file);
        $("panoramaSource").textContent = author + "／Wikimedia Commons";
        source.hidden = false;
    }

    // 建立全景瀏覽器

    requestAnimationFrame(function () {

        try {

            const viewer = pannellum.viewer("panorama", {

                type: "equirectangular",

                panorama: url,

                autoLoad: true,

                autoRotate: -2,

                showControls: true,

                showFullscreenCtrl: true,

                showZoomCtrl: true,

                mouseZoom: true,

                draggable: true,

                compass: false,

                hfov: 100,

                minHfov: 50,

                maxHfov: 120

            });

            viewer.on("error", function () {
                message.textContent = ui("無法載入全景照片");
            });

        } catch (error) {
            message.textContent = ui("全景瀏覽器初始化失敗");
        }

    });
}

async function loadRoomDetail() {

    try {

        const response = await fetch(
            "/rooms/" + encodeURIComponent(roomId)
        );

        const room = await response.json();

        if (!response.ok) {
            throw new Error(ui("無法取得空間詳細資料"));
        }

        $("roomTitle").textContent =
            `${room.code}｜${ui(room.name)}`;

        $("roomFloor").textContent =
            `${ui("樓層：")}${room.floor}`;

        $("roomCapacity").textContent =
            `${ui("容量：")}${ui("{count} 人", {count: room.capacity})}`;

        document.title =
            `${room.code}｜${ui(room.name)}｜NCNU`;

        showPhoto(room);
        showEquipment(room.equipment);
        showDescription(room.description);
        showFloorMap(room);
        showPanorama(room);
        $("message").hidden = true;
        $("detailContent").hidden = false;

    } catch (error) {

        $("message").textContent = error.message;
    }
}

loadRoomDetail();
