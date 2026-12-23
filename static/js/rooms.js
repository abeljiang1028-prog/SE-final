const searchForm = document.getElementById("searchForm");
const roomList = document.getElementById("roomList");
const resultCount = document.getElementById("resultCount");
const message = document.getElementById("message");
const equipmentPicker = document.getElementById("equipmentPicker");
const equipmentSummary = document.getElementById("equipmentSummary");
const equipmentChoices = document.getElementById("equipmentChoices");
const equipmentStatus = document.getElementById("equipmentStatus");
let roomSearchRequest = 0;

function chosenEquipment() {
    return equipmentChoices.querySelectorAll("input:checked");
}

function updateEquipmentSummary() {
    const count = chosenEquipment().length;
    equipmentSummary.textContent = count ? ui("已選 {count} 項", {count}) : ui("選擇設備");
}

async function loadEquipmentOptions() {
    try {
        const response = await fetch("/rooms/equipment-options");
        if (!response.ok) throw new Error();
        const {items} = await response.json();
        const common = ["投影機", "白板", "無線網路"];
        const options = [
            ...common.filter((item) => items.includes(item)),
            ...items.filter((item) => !common.includes(item)),
        ];
        for (const item of options) {
            const label = document.createElement("label");
            const input = document.createElement("input");
            input.type = "checkbox";
            input.value = item;
            label.append(input, ui(item));
            equipmentChoices.appendChild(label);
        }
        equipmentStatus.hidden = options.length > 0;
        equipmentStatus.textContent = ui("目前沒有設備選項");
    } catch {
        equipmentStatus.textContent = ui("無法載入設備選項");
    }
}

async function loadRooms() {
    const request = ++roomSearchRequest;
    const params = new URLSearchParams();

    const fields = [
        "q",
        "floor",
        "min_capacity",
        "max_capacity"
    ];

    for (const field of fields) {
        const value = document.getElementById(field).value.trim();

        if (value !== "") {
            params.append(field, value);
        }
    }
    for (const item of chosenEquipment()) {
        params.append("equipment_item", item.value);
    }

    roomList.innerHTML = "";
    resultCount.textContent = "";
    message.textContent = ui("正在載入空間資料...");

    try {
        const response = await fetch("/rooms/?" + params.toString());
        const data = await response.json();
        if (request !== roomSearchRequest) return;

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
            roomList.appendChild(createRoomCard(room, "查看詳細資訊", "/rooms-page/" + encodeURIComponent(room.id)));
        }

    } catch (error) {
        if (request === roomSearchRequest) message.textContent = error.message;
    }
}

searchForm.addEventListener("submit", function (event) {
    event.preventDefault();
    equipmentPicker.open = false;
    loadRooms();
});

searchForm.addEventListener("reset", function () {
    equipmentPicker.open = false;
    setTimeout(() => {
        updateEquipmentSummary();
        loadRooms();
    }, 0);
});

equipmentPicker.addEventListener("change", updateEquipmentSummary);
document.addEventListener("click", (event) => {
    if (!equipmentPicker.contains(event.target)) equipmentPicker.open = false;
});
equipmentPicker.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && equipmentPicker.open) {
        equipmentPicker.open = false;
        equipmentSummary.focus();
    }
});
loadEquipmentOptions();
loadRooms();
