import secrets

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from psycopg.errors import UndefinedColumn, UniqueViolation

from db import get_db
from routes.admin import require_admin
from ui import templates

PAGE = "/admin/inventory"
MAX_QUANTITY = 2_147_483_647
router = APIRouter(prefix=PAGE, dependencies=[Depends(require_admin)], include_in_schema=False)


def check_token(request: Request, csrf: str):
    token = request.session.get("inventory_csrf")
    if not token or not secrets.compare_digest(token.encode(), csrf.encode()):
        raise HTTPException(status_code=403, detail="請重新開啟設備管理頁")


def render_inventory(request: Request, *, error=None, status_code=200):
    token = request.session.get("inventory_csrf")
    if not token:
        token = request.session["inventory_csrf"] = secrets.token_urlsafe(32)
    with get_db() as conn, conn.cursor() as cur:
        cur.execute("""
            SELECT i.id, i.item_code, i.name, i.category, i.total_qty, i.is_active,
                   to_jsonb(i)->>'name_en' AS name_en
            FROM items AS i
            ORDER BY is_active DESC, item_code
        """)
        items = cur.fetchall()
    return templates.TemplateResponse(
        request=request, name="admin_inventory.html", status_code=status_code,
        context={
            "items": items, "csrf": token, "max_quantity": MAX_QUANTITY,
            "error": error, "notice": request.session.pop("inventory_notice", None),
        },
        headers={"Cache-Control": "no-store"},
    )


def finish_inventory(request: Request, message: str):
    request.session["inventory_notice"] = message
    return RedirectResponse(PAGE, status_code=303)


@router.get("", response_class=HTMLResponse)
def inventory_page(request: Request):
    return render_inventory(request)


@router.post("", response_class=HTMLResponse)
def add_item(
    request: Request, csrf: str = Form(...), code: str = Form(..., max_length=20),
    name: str = Form(..., max_length=100), category: str = Form(..., max_length=20),
    quantity: int = Form(..., ge=0, le=MAX_QUANTITY),
    name_en: str = Form("", max_length=100),
):
    check_token(request, csrf)
    values = (code.strip().upper(), name.strip(), category.strip())
    if not all(values) or len(values[0]) > 20:
        return render_inventory(request, error="請輸入設備編號、名稱和類別", status_code=400)
    try:
        with get_db() as conn, conn.cursor() as cur:
            english_name = name_en.strip()
            if english_name:
                cur.execute(
                    "INSERT INTO items (item_code, name, category, total_qty, name_en) VALUES (%s, %s, %s, %s, %s)",
                    (*values, quantity, english_name),
                )
            else:
                cur.execute(
                    "INSERT INTO items (item_code, name, category, total_qty) VALUES (%s, %s, %s, %s)",
                    (*values, quantity),
                )
    except UniqueViolation:
        return render_inventory(request, error="設備編號已存在", status_code=409)
    except UndefinedColumn:
        return render_inventory(request, error="資料庫尚未啟用設備英文名稱欄位", status_code=503)
    return finish_inventory(request, "設備已新增")


def change_item(item_id: int, expected_quantity: int, quantity: int | None):
    with get_db() as conn, conn.cursor() as cur:
        # Share the lock held by approval and pickup before checking reservations.
        cur.execute("LOCK TABLE borrow_requests IN SHARE ROW EXCLUSIVE MODE")
        cur.execute("SELECT total_qty FROM items WHERE id = %s AND is_active", (item_id,))
        item = cur.fetchone()
        if not item:
            raise HTTPException(status_code=404, detail="設備不存在或已移除")
        if item["total_qty"] != expected_quantity:
            raise HTTPException(status_code=409, detail="庫存已被更新，請確認目前數量後再試")
        if quantity is None or quantity < item["total_qty"]:
            cur.execute("""
                WITH reserved AS (
                    SELECT br.borrow_date, br.start_period, br.end_period, br.status, bri.quantity
                    FROM borrow_request_items AS bri
                    JOIN borrow_requests AS br ON br.id = bri.borrow_request_id
                    WHERE bri.item_id = %s AND br.status IN ('approved', 'checked_out')
                ), per_period AS (
                    SELECT SUM(r.quantity) AS total
                    FROM reserved AS r
                    CROSS JOIN LATERAL generate_series(r.start_period, r.end_period) AS p(period_no)
                    GROUP BY r.borrow_date, p.period_no
                )
                SELECT GREATEST(
                    COALESCE((SELECT MAX(total) FROM per_period), 0),
                    COALESCE((SELECT SUM(quantity) FROM reserved WHERE status = 'checked_out'), 0)
                ) AS minimum
            """, (item_id,))
            if (quantity or 0) < cur.fetchone()["minimum"]:
                raise HTTPException(status_code=409, detail="設備仍有已核准或未歸還的借用，無法減量或移除")
        if quantity is None:
            cur.execute("UPDATE items SET is_active = FALSE WHERE id = %s", (item_id,))
        else:
            cur.execute("UPDATE items SET total_qty = %s WHERE id = %s", (quantity, item_id))


@router.post("/{item_id}", response_class=HTMLResponse)
def update_item(
    request: Request, item_id: int, csrf: str = Form(...),
    action: str = Form(...), expected_quantity: int = Form(..., ge=0, le=MAX_QUANTITY),
    quantity: int | None = Form(None, ge=0, le=MAX_QUANTITY),
):
    check_token(request, csrf)
    if action not in {"quantity", "remove"} or (action == "quantity" and quantity is None):
        return render_inventory(request, error="請輸入有效的庫存數量", status_code=400)
    try:
        change_item(item_id, expected_quantity, None if action == "remove" else quantity)
    except HTTPException as exc:
        return render_inventory(request, error=exc.detail, status_code=exc.status_code)
    return finish_inventory(request, "設備已移除" if action == "remove" else "庫存數量已更新")
