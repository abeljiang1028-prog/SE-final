const floorSelect = document.getElementById("floorSelect");
const roomSelect = document.getElementById("roomSelect");

const floorImage = document.getElementById("floorImage");
const mapTitle = document.getElementById("mapTitle");

const positionMarker = document.getElementById("positionMarker");
const markerLabel = document.getElementById("markerLabel");

const coordinateX = document.getElementById("coordinateX");
const coordinateY = document.getElementById("coordinateY");

const roomStatus = document.getElementById("roomStatus");
const message = document.getElementById("message");

const saveBtn = document.getElementById("saveBtn");
const resetBtn = document.getElementById("resetBtn");

let rooms = [];
let selectedRoom = null;

let mapX = null;
let mapY = null;

let requestNumber = 0;
let saving = false;


// 顯示操作訊息

function showMessage(text, type = "") {

    message.textContent = text;
    message.className = type;
}


// 更新按鈕狀態

function updateButtons() {

    const validPosition =
        mapX !== null && mapY !== null;

    const changed =
        selectedRoom &&
        (
            mapX !== selectedRoom.map_x ||
            mapY !== selectedRoom.map_y
        );

    saveBtn.disabled =
        saving || !selectedRoom ||
        !validPosition || !changed;

    resetBtn.disabled =
        saving || !selectedRoom || !changed;
}


// 更新座標及地圖標記

function updateMarker() {

    if (
        !selectedRoom ||
        mapX === null ||
        mapY === null
    ) {

        positionMarker.hidden = true;

        coordinateX.textContent = "—";
        coordinateY.textContent = "—";

    } else {

        positionMarker.hidden = false;

        positionMarker.style.left = mapX + "%";
        positionMarker.style.top = mapY + "%";

        markerLabel.textContent = selectedRoom.code;

        coordinateX.textContent =
            mapX.toFixed(2) + "%";

        coordinateY.textContent =
            mapY.toFixed(2) + "%";
    }

    updateButtons();
}


// 載入指定樓層的教室

async function loadRooms() {

    const currentRequest = ++requestNumber;

    const floor = floorSelect.value;

    rooms = [];
    selectedRoom = null;

    mapX = null;
    mapY = null;

    updateMarker();

    roomSelect.replaceChildren();
    roomSelect.disabled = true;

    roomStatus.textContent = ui("正在載入空間資料...");

    showMessage("");

    mapTitle.textContent =
        ui("{floor} 樓層平面圖", {floor});

    floorImage.src =
        "/static/floorplans/" + floor + ".png";

    floorImage.alt =
        ui("{floor} 樓層平面圖", {floor});

    try {

        const response = await fetch(
            "/rooms/?floor=" + encodeURIComponent(floor)
        );

        const data = await response.json();

        if (currentRequest !== requestNumber) {
            return;
        }

        if (!response.ok) {
            throw new Error(ui("無法取得空間資料"));
        }

        rooms = data.rooms;

        if (rooms.length === 0) {

            const option = document.createElement("option");

            option.textContent = ui("此樓層沒有空間資料");

            roomSelect.appendChild(option);

            roomStatus.textContent =
                ui("此樓層目前沒有可設定的空間。");

            return;
        }

        for (const room of rooms) {

            const option = document.createElement("option");

            option.value = room.id;

            const status =
                room.map_x !== null &&
                room.map_y !== null
                    ? ui("（已定位）")
                    : ui("（未定位）");

            option.textContent =
                room.code + "｜" + room.name + status;

            roomSelect.appendChild(option);
        }

        roomSelect.disabled = false;

        selectRoom();

    } catch (error) {

        if (currentRequest !== requestNumber) {
            return;
        }

        roomStatus.textContent = ui("載入失敗");

        showMessage(error.message, "error");
    }
}


// 選擇教室

function selectRoom() {

    selectedRoom = rooms.find(
        room => String(room.id) === roomSelect.value
    ) || null;

    if (!selectedRoom) {

        mapX = null;
        mapY = null;

        updateMarker();

        return;
    }

    mapX = selectedRoom.map_x;
    mapY = selectedRoom.map_y;

    roomStatus.textContent =
        mapX !== null && mapY !== null
            ? ui("此空間已設定位置，可重新調整。")
            : ui("此空間尚未設定位置。");

    showMessage("");

    updateMarker();
}


// 點擊平面圖計算座標

floorImage.addEventListener("click", function (event) {

    if (!selectedRoom || saving) {
        return;
    }

    if (!floorImage.complete || !floorImage.naturalWidth) {
        return;
    }

    const rect = floorImage.getBoundingClientRect();

    const x = event.clientX - rect.left;
    const y = event.clientY - rect.top;

    mapX = Number(
        Math.min(100, Math.max(0, x / rect.width * 100))
            .toFixed(2)
    );

    mapY = Number(
        Math.min(100, Math.max(0, y / rect.height * 100))
            .toFixed(2)
    );

    updateMarker();

    showMessage(ui("已選擇位置，請確認後儲存。"));
});


// 儲存教室座標

saveBtn.addEventListener("click", async function () {

    if (!selectedRoom || saving) {
        return;
    }

    if (mapX === null || mapY === null) {
        return;
    }

    saving = true;

    floorSelect.disabled = true;
    roomSelect.disabled = true;

    updateButtons();

    showMessage(ui("正在儲存座標..."));

    try {

        const response = await fetch(
            "/rooms/" +
            encodeURIComponent(selectedRoom.id) +
            "/position",
            {
                method: "PATCH",

                headers: {
                    "Content-Type": "application/json"
                },

                credentials: "same-origin",

                body: JSON.stringify({
                    map_x: mapX,
                    map_y: mapY
                })
            }
        );

        const data = await response.json();

        if (!response.ok) {

            throw new Error(
                typeof data.detail === "string"
                    ? data.detail
                    : ui("座標儲存失敗")
            );
        }

        selectedRoom.map_x = data.room.map_x;
        selectedRoom.map_y = data.room.map_y;

        mapX = selectedRoom.map_x;
        mapY = selectedRoom.map_y;

        const option =
            roomSelect.options[roomSelect.selectedIndex];

        option.textContent =
            selectedRoom.code + "｜" +
            selectedRoom.name + ui("（已定位）");

        roomStatus.textContent =
            ui("此空間已設定位置，可重新調整。");

        showMessage(
            ui("{room} 的位置儲存成功！", {room: selectedRoom.code}),
            "success"
        );

    } catch (error) {

        showMessage(error.message, "error");

    } finally {

        saving = false;

        floorSelect.disabled = false;
        roomSelect.disabled = false;

        updateMarker();
    }
});


// 取消修改，恢復原本座標

resetBtn.addEventListener("click", function () {

    if (!selectedRoom || saving) {
        return;
    }

    mapX = selectedRoom.map_x;
    mapY = selectedRoom.map_y;

    updateMarker();

    showMessage(ui("已恢復原本的位置。"));
});


// 樓層及教室切換事件

floorSelect.addEventListener("change", loadRooms);

roomSelect.addEventListener("change", selectRoom);


// 初始化頁面

loadRooms();