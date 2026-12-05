import os

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware

from db import get_db
from routes.admin import router as admin_router, require_admin
from routes.admin_borrows import router as admin_borrows_router
from routes.auth import get_current_user, router as auth_router
from routes.borrows import router as borrows_router
from routes.courses import router as courses_router
from routes.rooms import router as rooms_router

load_dotenv()

secret_key = os.getenv("SESSION_SECRET_KEY")

if not secret_key:
    raise RuntimeError("SESSION_SECRET_KEY 未設定")

app = FastAPI(
    title="SE-final API",
    description="三人期末專案共用 API",
    version="1.0.0"
)
app.mount("/static", StaticFiles(directory="static"), name="static")

templates = Jinja2Templates(directory="templates")

# Session 中介軟體
app.add_middleware(
    SessionMiddleware,
    secret_key=secret_key,
    session_cookie="se_final_session",
    same_site="lax",
    https_only=False
)

# 加入系統路由
app.include_router(auth_router)
app.include_router(admin_router)
app.include_router(admin_borrows_router)
app.include_router(rooms_router)
app.include_router(borrows_router)
app.include_router(courses_router)


@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="index.html"
    )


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


@app.get("/borrows-page", response_class=HTMLResponse)
def borrows_page(request: Request, user=Depends(get_current_user)):
    return templates.TemplateResponse(
        request=request,
        name="borrows_home.html"
    )


@app.get("/my-borrows-page", response_class=HTMLResponse)
def my_borrows_page(request: Request, user=Depends(get_current_user)):
    return templates.TemplateResponse(
        request=request,
        name="my_borrows.html"
    )


@app.get("/borrows-room-page", response_class=HTMLResponse)
def borrows_room_page(request: Request, room_id: int, user=Depends(get_current_user)):
    return templates.TemplateResponse(
        request=request,
        name="borrows_room.html",
        context={"room_id": room_id}
    )


@app.get("/borrows-date-page", response_class=HTMLResponse)
def borrows_date_page(request: Request, date: str, user=Depends(get_current_user)):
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


@app.get("/courses-page", response_class=HTMLResponse)
def courses_page(request: Request, user=Depends(get_current_user)):
    """排課總覽（週日曆）與老師排課管理頁面"""
    return templates.TemplateResponse(
        request=request,
        name="courses.html",
        context={"current_user": user["user"]}
    )


@app.get("/admin/courses-page", response_class=HTMLResponse)
def admin_courses_page(request: Request, admin=Depends(require_admin)):
    """管理員排課指派、衝突清單與 Drag & Drop 調課頁面"""
    return templates.TemplateResponse(
        request=request,
        name="admin_courses.html",
        context={"current_user": admin["user"]}
    )
