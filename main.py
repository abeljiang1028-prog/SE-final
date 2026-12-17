import os

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from db import get_db
from routes.admin import router as admin_router, require_admin
from routes.admin_borrows import router as admin_borrows_router
from routes.auth import require_approved_user, router as auth_router
from routes.borrows import router as borrows_router
from routes.inventory import router as inventory_router
from routes.lost_found import router as lost_found_router
from routes.rooms import router as rooms_router
from routes.scheduling import check_scheduling_role, router as scheduling_router
from routes.signin import login_url, return_path, router as signin_router, session_csrf
from ui import templates
from datetime import date
from typing import Literal, Optional
from pydantic import BaseModel, Field
from announcements_store import (
    ensure_initialized,
    list_announcements as list_announcements_store,
    create_announcement as create_announcement_store,
    delete_announcement as delete_announcement_store,
)

load_dotenv()

secret_key = os.getenv("SESSION_SECRET_KEY")

if not secret_key:
    raise RuntimeError("SESSION_SECRET_KEY 未設定")

ensure_initialized()

app = FastAPI(
    title="SE-final API",
    description="三人期末專案共用 API",
    version="1.0.0"
)
app.mount("/static", StaticFiles(directory="static"), name="static")
app.include_router(admin_borrows_router)

# Session 中介軟體
app.add_middleware(
    SessionMiddleware,
    secret_key=secret_key,
    session_cookie="se_final_session",
    same_site="lax",
    https_only=os.getenv("SESSION_HTTPS_ONLY", "").lower() == "true"
)

# 加入帳號系統路由
app.include_router(auth_router)
app.include_router(signin_router)
app.include_router(admin_router)
app.include_router(rooms_router)
app.include_router(borrows_router)
app.include_router(inventory_router)
app.include_router(lost_found_router)
app.include_router(scheduling_router)


@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={
            "announcements": _fetch_announcements(),
            "is_admin": _is_current_admin(request),
        },
    )


@app.get("/language/{language}", include_in_schema=False)
def set_language(language: str, next: str = "/"):
    if language not in {"en", "zh-Hant"}:
        raise HTTPException(status_code=404)
    response = RedirectResponse(return_path(next), status_code=303)
    response.set_cookie(
        "ui_language", language, max_age=365 * 24 * 60 * 60,
        httponly=True, samesite="lax",
        secure=os.getenv("SESSION_HTTPS_ONLY", "").lower() == "true",
    )
    return response


@app.get("/test-db")
def test_db():
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT
                    current_database() AS database,
                    current_user AS db_user
            """)
            result = cur.fetchone()

    return {
        "status": "success",
        "database": result["database"],
        "db_user": result["db_user"]
    }


@app.get("/rooms-page", response_class=HTMLResponse)
def rooms_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="rooms.html"
    )


@app.get("/admin/rooms-page", response_class=HTMLResponse)
def admin_rooms_page(
    request: Request,
    admin=Depends(require_admin)
):
    return templates.TemplateResponse(
        request=request,
        name="admin_rooms.html"
    )


@app.get("/rooms-page/{room_id}", response_class=HTMLResponse)
def room_detail_page(request: Request, room_id: int):
    return templates.TemplateResponse(
        request=request,
        name="room_detail.html",
        context={"room_id": room_id}
    )


@app.get("/floorplans-page", response_class=HTMLResponse)
def floorplans_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="floorplans.html"
    )


# 管理員空間位置設定頁面
@app.get("/admin/positions-page", response_class=HTMLResponse)
def admin_positions_page(
    request: Request,
    admin=Depends(require_admin)
):
    return templates.TemplateResponse(
        request=request,
        name="admin_positions.html"
    )
def require_borrow_page_user(request: Request):
    try:
        return require_approved_user(request)
    except HTTPException as exc:
        if exc.status_code != 401:
            raise
        destination = request.url.path
        if request.url.query:
            destination += "?" + request.url.query
        raise HTTPException(
            status_code=303, headers={"Location": login_url(destination)}
        ) from exc


@app.get("/borrows-page", response_class=HTMLResponse)
def borrows_page(request: Request, user=Depends(require_borrow_page_user)):
    return templates.TemplateResponse(
        request=request,
        name="borrows_home.html"
    )


@app.get("/my-borrows-page", response_class=HTMLResponse)
def my_borrows_page(request: Request, user=Depends(require_borrow_page_user)):
    return templates.TemplateResponse(
        request=request,
        name="my_borrows.html"
    )


@app.get("/borrows-room-page", response_class=HTMLResponse)
def borrows_room_page(request: Request, room_id: int, user=Depends(require_borrow_page_user)):
    return templates.TemplateResponse(
        request=request,
        name="borrows_room.html",
        context={"room_id": room_id}
    )


@app.get("/borrows-date-page", response_class=HTMLResponse)
def borrows_date_page(request: Request, date: str, user=Depends(require_borrow_page_user)):
    # 將使用者選擇的日期傳給模板
    return templates.TemplateResponse(
        request=request,
        name="borrows_date.html",
        context={"selected_date": date}
    )


@app.get("/admin/borrows-page", response_class=HTMLResponse)
def admin_borrows_page(request: Request, admin=Depends(require_admin)):
    return templates.TemplateResponse(
        request=request,
        name="admin_borrows.html"
    )


@app.get("/scheduling-page", response_class=HTMLResponse)
def scheduling_page(request: Request, user=Depends(require_borrow_page_user)):
    try:
        check_scheduling_role(user)
    except HTTPException as exc:
        return templates.TemplateResponse(
            request=request,
            name="scheduling_access.html",
            context={
                "message": exc.detail,
                "csrf": session_csrf(request),
                "login_url": login_url(request.url.path),
            },
            status_code=exc.status_code,
            headers={"Cache-Control": "no-store"},
        )
    template_name = "admin_scheduling.html" if user.get("role") == "admin" else "scheduling.html"
    return templates.TemplateResponse(
        request=request,
        name=template_name,
        context={"current_user": user}
    )


@app.get("/admin/scheduling-page", response_class=HTMLResponse)
def admin_scheduling_page(request: Request, admin=Depends(require_admin)):
    return templates.TemplateResponse(
        request=request,
        name="admin_scheduling.html",
        context={"current_user": admin}
    )




class AnnouncementCreate(BaseModel):
    category: Literal["booking", "scheduling"] = "booking"
    badge_text: str = Field(..., min_length=1, max_length=30)
    badge_style: Literal["warning", "info", "success", "primary", "secondary", "danger"] = "primary"
    title: str = Field(..., min_length=1, max_length=200)
    content: str = Field(..., min_length=1)
    link_url: Optional[str] = Field(default=None, max_length=255)
    open_periods_modal: bool = False
    is_pinned: bool = False
    published_on: Optional[date] = None


def _is_current_admin(request: Request) -> bool:
    try:
        require_admin(request)
        return True
    except HTTPException:
        return False


def _sanitize_link_url(link_url: Optional[str]) -> Optional[str]:
    if not link_url:
        return None
    cleaned = link_url.strip()
    if not cleaned:
        return None
    # 僅允許站內相對路徑（如 /borrows-page），避免 javascript: 或外部跳轉風險
    if not cleaned.startswith("/") or cleaned.startswith("//"):
        raise HTTPException(status_code=400, detail="連結網址必須是以 / 開頭的站內路徑")
    return cleaned


def _fetch_announcements(category: Optional[str] = None):
    return list_announcements_store(category)


@app.get("/api/announcements")
def list_announcements(category: Optional[str] = None):
    if category is not None and category not in {"all", "booking", "scheduling"}:
        raise HTTPException(status_code=400, detail="無效的公告分類")
    filter_cat = None if category in {None, "all"} else category
    return {"announcements": _fetch_announcements(filter_cat)}


@app.post("/api/announcements", status_code=201)
def create_announcement(payload: AnnouncementCreate, admin=Depends(require_admin)):
    safe_url = None if payload.open_periods_modal else _sanitize_link_url(payload.link_url)
    data = payload.model_dump(mode="json")
    data["link_url"] = safe_url
    if not data.get("published_on"):
        data["published_on"] = date.today().isoformat()
    created = create_announcement_store(data, admin["id"])
    return {"message": "公告已新增", "announcement": created}


@app.delete("/api/announcements/{announcement_id}")
def delete_announcement(announcement_id: int, admin=Depends(require_admin)):
    if not delete_announcement_store(announcement_id):
        raise HTTPException(status_code=404, detail="找不到該則公告")
    return {"message": "公告已刪除", "id": announcement_id}