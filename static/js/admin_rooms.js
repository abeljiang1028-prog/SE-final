const $ = id => document.getElementById(id);

let rooms = [];

const dialog = $("roomDialog");
const form = $("roomForm");

const fields = [
    "code",
    "name",
    "floor",
    "capacity",
    "equipment",
    "description",
    "image_url",
    "panorama_url",
    "map_x",
    "map_y"
];

function escapeHTML(value) {
    const div = document.createElement("div");
    div.textContent = value ?? "";
    return div.innerHTML;
}

async function apiRequest(url, options = {}) {
    const response = await fetch(url, {
        credentials: "same-origin",
        ...options
    });

    const data = await response.json();

    if (!response.ok) {
        if (typeof data.detail === "string") {
            throw new Error(data.detail);
        }

        if (Array.isArray(data.detail)) {
            throw new Error(
                data.detail.map(item => item.msg).join("、")
            );
        }

        throw new Error(ui("操作失敗：") + response.status);
    }

    return data;
}

async function loadRooms() {
    $("message").textContent = ui("載入中...");

    try {
        const data = await apiRequest("/rooms/");

        rooms = data.rooms;

        updateStats();
        renderTable();

        $("message").textContent = "";

    } catch (error) {
        $("message").textContent = error.message;
    }
}

function updateStats() {
    $("totalRooms").textContent = rooms.length;

    $("totalCapacity").textContent = rooms.reduce(
        (total, room) => total + Number(room.capacity || 0),
        0
    );

    $("totalFloors").textContent = new Set(
        rooms.map(room => room.floor)
    ).size;
}

function renderTable() {
    const keyword = $("searchInput").value.trim().toLowerCase();

    const filtered = rooms.filter(room =>
        String(room.code).toLowerCase().includes(keyword) ||
        String(room.name).toLowerCase().includes(keyword)
    );

    const table = $("roomTable");

    table.innerHTML = "";

    if (filtered.length === 0) {
        table.innerHTML = `
            <tr>
                <td colspan="7">${ui("沒有符合條件的空間")}</td>
            </tr>
        `;
        return;
    }

    for (const room of filtered) {
        const row = document.createElement("tr");

        row.innerHTML = `
            <td>${escapeHTML(room.id)}</td>
            <td>${escapeHTML(room.code)}</td>
            <td>${escapeHTML(room.name)}</td>
            <td>${escapeHTML(room.floor)}</td>
            <td>${ui("{count} 人", {count: escapeHTML(room.capacity)})}</td>
            <td>${escapeHTML(room.equipment || ui("未提供"))}</td>
            <td>
                <button class="edit-btn">${ui("修改")}</button>
                <button class="delete-btn">${ui("刪除")}</button>
            </td>
        `;

        row.querySelector(".edit-btn").onclick = () => {
            editRoom(room.id);
        };

        row.querySelector(".delete-btn").onclick = () => {
            deleteRoom(room.id, room.name);
        };

        table.appendChild(row);
    }
}

function openAddRoom() {
    form.reset();

    $("roomId").value = "";
    $("dialogTitle").textContent = ui("新增空間");
    $("formMessage").textContent = "";

    dialog.showModal();
}

async function editRoom(id) {
    try {
        const room = await apiRequest("/rooms/" + id);

        form.reset();

        $("roomId").value = room.id;
        $("dialogTitle").textContent = ui("修改空間");
        $("formMessage").textContent = "";

        for (const field of fields) {
            $(field).value = room[field] ?? "";
        }

        dialog.showModal();

    } catch (error) {
        alert(error.message);
    }
}

function optionalText(id) {
    return $(id).value.trim() || null;
}

function optionalNumber(id) {
    const value = $(id).value.trim();

    return value === "" ? null : Number(value);
}

form.addEventListener("submit", async function (event) {
    event.preventDefault();

    const id = $("roomId").value;

    const payload = {
        code: $("code").value.trim(),
        name: $("name").value.trim(),
        floor: $("floor").value.trim(),
        capacity: Number($("capacity").value),
        equipment: optionalText("equipment"),
        description: optionalText("description"),
        image_url: optionalText("image_url"),
        panorama_url: optionalText("panorama_url"),
        map_x: optionalNumber("map_x"),
        map_y: optionalNumber("map_y")
    };

    if (!payload.code || !payload.name || !payload.floor) {
        $("formMessage").textContent = ui("必填欄位不得為空白");
        return;
    }

    const url = id ? "/rooms/" + id : "/rooms/";
    const method = id ? "PUT" : "POST";

    $("saveBtn").disabled = true;
    $("formMessage").textContent = "";

    try {
        const data = await apiRequest(url, {
            method: method,
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify(payload)
        });

        dialog.close();

        await loadRooms();

        alert(data.message);

    } catch (error) {
        $("formMessage").textContent = error.message;

    } finally {
        $("saveBtn").disabled = false;
    }
});

async function deleteRoom(id, name) {
    const confirmed = confirm(
        ui("確定要刪除「{name}」嗎？此操作無法復原。", {name})
    );

    if (!confirmed) return;

    try {
        const data = await apiRequest("/rooms/" + id, {
            method: "DELETE"
        });

        await loadRooms();

        alert(data.message);

    } catch (error) {
        alert(error.message);
    }
}

$("addRoomBtn").onclick = openAddRoom;

$("cancelBtn").onclick = () => {
    dialog.close();
};

$("searchInput").addEventListener("input", renderTable);

// ==============================
// 360° 全景照片管理
// ==============================

let adminPanoramaViewer = null;

function clearPanoramaPreview() {
    if (adminPanoramaViewer) {
        adminPanoramaViewer.destroy();
        adminPanoramaViewer = null;
    }

    $("adminPanorama").innerHTML = "";
    $("adminPanorama").hidden = true;
}

function previewPanorama() {
    clearPanoramaPreview();

    const url = $("panorama_url").value.trim();

    if (!url) {
        $("panoramaStatus").textContent =
            ui("請先輸入全景照片路徑");
        return;
    }

    try {
        const imageURL = new URL(url, window.location.origin);

        if (!["http:", "https:"].includes(imageURL.protocol)) {
            throw new Error(ui("不支援的圖片路徑"));
        }

        $("adminPanorama").hidden = false;

        $("panoramaStatus").textContent =
            ui("正在載入全景照片...");

        adminPanoramaViewer = pannellum.viewer("adminPanorama", {
            type: "equirectangular",
            panorama: imageURL.href,
            autoLoad: true,
            autoRotate: -2,
            showZoomCtrl: true,
            showFullscreenCtrl: true,
            compass: false,
            hfov: 100
        });

        adminPanoramaViewer.on("load", function () {
            $("panoramaStatus").textContent =
                ui("全景照片載入成功");
        });

        adminPanoramaViewer.on("error", function () {
            $("panoramaStatus").textContent =
                ui("載入失敗，請確認圖片路徑是否正確");
        });

    } catch (error) {
        clearPanoramaPreview();

        $("panoramaStatus").textContent =
            ui("無法載入全景照片：") + error.message;
    }
}

$("previewPanoramaBtn").onclick = previewPanorama;

$("removePanoramaBtn").onclick = function () {
    $("panorama_url").value = "";

    clearPanoramaPreview();

    $("panoramaStatus").textContent =
        ui("已清除全景照片路徑，請按儲存資料確認變更");
};

$("panorama_url").addEventListener("input", function () {
    clearPanoramaPreview();

    $("panoramaStatus").textContent =
        ui("路徑已變更，請按預覽全景");
});

dialog.addEventListener("close", function () {
    clearPanoramaPreview();

    $("panoramaStatus").textContent =
        ui("尚未預覽全景照片");
});

loadRooms();