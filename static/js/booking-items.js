let bookingItemsRequest = 0;

async function showBookingItems(container, withQuantity = false) {
    const request = ++bookingItemsRequest;
    const status = document.createElement("p");
    status.className = "text-secondary mb-0";
    status.setAttribute("role", "status");
    status.textContent = ui("正在載入可借物品…");
    container.replaceChildren(status);

    try {
        const response = await fetch("/borrows/items", {cache: "no-store"});
        if (!response.ok) throw new Error();
        const {items} = await response.json();
        if (request !== bookingItemsRequest) return;
        if (!items.length) {
            status.textContent = ui("目前沒有可借用的物品，仍可預約教室。");
            return;
        }

        const rows = items.map((item) => {
            const row = document.createElement("div");
            row.className = "d-flex align-items-center justify-content-between gap-3 mb-2";
            const choice = document.createElement("label");
            choice.className = "form-check";
            const checkbox = document.createElement("input");
            checkbox.className = "form-check-input item-checkbox";
            checkbox.type = "checkbox";
            checkbox.value = item.id;
            checkbox.disabled = item.available_qty === 0;
            const name = bookingItemName(item);
            const availability = document.createElement("span");
            availability.className = "d-block small text-secondary";
            availability.textContent = ui("目前可借 {count}", {count: item.available_qty});
            choice.append(checkbox, name, availability);
            row.appendChild(choice);

            if (withQuantity) {
                const quantity = document.createElement("input");
                quantity.className = "form-control";
                quantity.id = "qty_" + item.id;
                quantity.type = "number";
                quantity.min = "1";
                quantity.max = String(item.available_qty);
                quantity.value = item.available_qty > 0 ? "1" : "0";
                quantity.style.width = "85px";
                quantity.disabled = true;
                quantity.setAttribute("aria-label", name + " · " + ui("借用數量"));
                checkbox.addEventListener("change", () => { quantity.disabled = !checkbox.checked; });
                row.appendChild(quantity);
            }
            return row;
        });
        container.replaceChildren(...rows);
    } catch {
        if (request === bookingItemsRequest) {
            status.textContent = ui("無法載入可借物品，請關閉表單後重試。");
        }
    }
}
