from datetime import date, datetime
from typing import Any

from fastapi import APIRouter, Form, HTTPException, Query, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

from db import get_db
from services.borrow_service import (
    create_borrow_request,
    get_item_availability,
    get_room_by_id,
    get_week_schedule_matrix,
    list_active_items,
    list_all_borrow_requests,
    list_rooms,
    list_user_borrow_requests,
    mark_checked_out,
    mark_returned,
    review_borrow_request,
)

router = APIRouter(
    prefix="/borrow",
    tags=["Borrow"],
)

templates = Jinja2Templates(directory="templates")


def _parse_date(date_str: str | None) -> date | None:
    """將 YYYY-MM-DD 字串轉為 date；若無效或為空則回傳 None。"""
    if not date_str:
        return None
    try:
        return datetime.strptime(date_str.strip(), "%Y-%m-%d").date()
    except ValueError:
        return None


def get_approved_user(request: Request) -> dict[str, Any] | None:
    """
    從 Session 取得登入者，並回查資料庫確認帳號存在且 status == 'approved'。
    未登入或未核准時回傳 None。
    """
    session_user = request.session.get("user")
    if not session_user or not session_user.get("id"):
        return None

    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, username, name, role, status
                FROM users
                WHERE id = %s
                """,
                (session_user["id"],),
            )
            user = cur.fetchone()

    if not user or user["status"] != "approved":
        return None

    return user


def require_login_or_redirect(request: Request) -> dict[str, Any] | RedirectResponse:
    """一般模組二頁面/操作要求已登入且已核准；未登入導向登入頁。"""
    user = get_approved_user(request)
    if not user:
        return RedirectResponse(
            url="/auth/login?err=" + "請先登入已核准的帳號後再使用空間借用功能",
            status_code=303,
        )
    return user


def require_admin_user(request: Request) -> dict[str, Any]:
    """管理員專用操作要求已登入且 role == 'admin'。"""
    user = get_approved_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="請先登入")
    if user["role"] != "admin":
        raise HTTPException(status_code=403, detail="只有管理員可以執行此操作")
    return user


@router.get("")
@router.get("/")
def borrow_index(
    request: Request,
    room_id: int | None = Query(default=None),
    week_date: str | None = Query(default=None),
    msg: str | None = Query(default=None),
    err: str | None = Query(default=None),
):
    """
    空間/物品預約借用主頁：
    顯示教室選擇、週視圖（週一～週日 × 第 1～13 節，第 5 節午休標記）與借用申請表單。
    """
    auth_result = require_login_or_redirect(request)
    if isinstance(auth_result, RedirectResponse):
        return auth_result
    current_user = auth_result

    target_date = _parse_date(week_date) or date.today()

    with get_db() as conn:
        rooms = list_rooms(conn)
        if not rooms:
            return templates.TemplateResponse(
                request=request,
                name="borrow/week_view.html",
                context={
                    "current_user": current_user,
                    "rooms": [],
                    "selected_room": None,
                    "items": [],
                    "week_data": None,
                    "target_date": target_date,
                    "msg": msg,
                    "err": err or "目前尚未建立任何教室資料，請先執行 seed_rooms_items.py。",
                },
            )

        selected_room = None
        if room_id is not None:
            selected_room = get_room_by_id(conn, room_id)
        if not selected_room:
            selected_room = rooms[0]

        week_data = get_week_schedule_matrix(
            conn,
            room_id=selected_room["id"],
            target_date=target_date,
        )
        items = list_active_items(conn)
        item_availability = get_item_availability(
            conn,
            target_date=target_date,
            start_period=1,
            end_period=1,
        )

    return templates.TemplateResponse(
        request=request,
        name="borrow/week_view.html",
        context={
            "current_user": current_user,
            "rooms": rooms,
            "selected_room": selected_room,
            "items": items,
            "item_availability": item_availability,
            "week_data": week_data,
            "target_date": target_date,
            "msg": msg,
            "err": err,
        },
    )


@router.post("/requests")
async def submit_borrow_request(
    request: Request,
    room_id: int = Form(...),
    borrow_date: str = Form(...),
    start_period: int = Form(...),
    end_period: int = Form(...),
    purpose: str = Form(default=""),
):
    """
    送出借用申請單（支援同時借用多項物品）。
    """
    auth_result = require_login_or_redirect(request)
    if isinstance(auth_result, RedirectResponse):
        return auth_result
    current_user = auth_result

    parsed_date = _parse_date(borrow_date)
    if not parsed_date:
        return RedirectResponse(
            url=f"/borrow?room_id={room_id}&err=日期格式不正確",
            status_code=303,
        )

    # 解析表單中多項物品（支援 qty_<item_id> 欄位，也相容 item_id + quantity 陣列）
    form_data = await request.form()
    requested_items: list[tuple[int, int]] = []

    for key, value in form_data.multi_items():
        if key.startswith("qty_"):
            try:
                item_id = int(key.removeprefix("qty_"))
                qty = int(str(value).strip() or "0")
                if qty > 0:
                    requested_items.append((item_id, qty))
            except ValueError:
                continue

    item_ids_raw = form_data.getlist("item_id")
    item_qtys_raw = form_data.getlist("quantity")
    if item_ids_raw and item_qtys_raw:
        for raw_id, raw_qty in zip(item_ids_raw, item_qtys_raw):
            try:
                item_id = int(str(raw_id))
                qty = int(str(raw_qty).strip() or "0")
                if qty > 0:
                    requested_items.append((item_id, qty))
            except ValueError:
                continue

    with get_db() as conn:
        ok, message, _ = create_borrow_request(
            conn=conn,
            user_id=current_user["id"],
            room_id=room_id,
            borrow_date=parsed_date,
            start_period=start_period,
            end_period=end_period,
            purpose=purpose,
            requested_items=requested_items,
        )

    redirect_date = parsed_date.isoformat()
    if ok:
        return RedirectResponse(
            url=f"/borrow/my?msg={message}",
            status_code=303,
        )
    return RedirectResponse(
        url=f"/borrow?room_id={room_id}&week_date={redirect_date}&err={message}",
        status_code=303,
    )


@router.get("/my")
def my_borrow_requests(
    request: Request,
    msg: str | None = Query(default=None),
    err: str | None = Query(default=None),
):
    """查看目前登入使用者的借用申請與歸還紀錄。"""
    auth_result = require_login_or_redirect(request)
    if isinstance(auth_result, RedirectResponse):
        return auth_result
    current_user = auth_result

    with get_db() as conn:
        requests_list = list_user_borrow_requests(conn, current_user["id"])

    return templates.TemplateResponse(
        request=request,
        name="borrow/my_requests.html",
        context={
            "current_user": current_user,
            "requests": requests_list,
            "msg": msg,
            "err": err,
        },
    )


@router.get("/admin")
def admin_borrow_manage(
    request: Request,
    status: str = Query(default="all"),
    msg: str | None = Query(default=None),
    err: str | None = Query(default=None),
):
    """管理員借用管理頁：審核（通過/退件/意見）、領用借出、歸還確認、全部紀錄查詢。"""
    auth_result = require_login_or_redirect(request)
    if isinstance(auth_result, RedirectResponse):
        return auth_result
    current_user = auth_result

    if current_user["role"] != "admin":
        return RedirectResponse(
            url="/borrow?err=只有管理員可以進入借用審核與領還管理頁",
            status_code=303,
        )

    with get_db() as conn:
        all_requests = list_all_borrow_requests(conn, status_filter=status)

    return templates.TemplateResponse(
        request=request,
        name="borrow/admin_manage.html",
        context={
            "current_user": current_user,
            "requests": all_requests,
            "status_filter": status,
            "msg": msg,
            "err": err,
        },
    )


@router.post("/admin/{request_id}/review")
def admin_review_request(
    request: Request,
    request_id: int,
    decision: str = Form(...),
    review_comment: str = Form(default=""),
):
    """管理員審核借用單（核准時同教室同時段其他 pending 自動退件）。"""
    admin_user = require_admin_user(request)

    with get_db() as conn:
        ok, message = review_borrow_request(
            conn=conn,
            request_id=request_id,
            admin_id=admin_user["id"],
            decision=decision,
            review_comment=review_comment,
        )

    param_key = "msg" if ok else "err"
    return RedirectResponse(
        url=f"/borrow/admin?{param_key}={message}",
        status_code=303,
    )


@router.post("/admin/{request_id}/checkout")
def admin_checkout_request(
    request: Request,
    request_id: int,
):
    """管理員註記領用借出（鑰匙/物品已借出）。"""
    admin_user = require_admin_user(request)

    with get_db() as conn:
        ok, message = mark_checked_out(
            conn=conn,
            request_id=request_id,
            admin_id=admin_user["id"],
        )

    param_key = "msg" if ok else "err"
    return RedirectResponse(
        url=f"/borrow/admin?{param_key}={message}",
        status_code=303,
    )


@router.post("/admin/{request_id}/return")
def admin_return_request(
    request: Request,
    request_id: int,
):
    """管理員確認歸還。"""
    admin_user = require_admin_user(request)

    with get_db() as conn:
        ok, message = mark_returned(
            conn=conn,
            request_id=request_id,
            admin_id=admin_user["id"],
        )

    param_key = "msg" if ok else "err"
    return RedirectResponse(
        url=f"/borrow/admin?{param_key}={message}",
        status_code=303,
    )