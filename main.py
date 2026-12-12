
import os

from dotenv import load_dotenv
from fastapi import FastAPI
from starlette.middleware.sessions import SessionMiddleware

from db import get_db
from routes.auth import router as auth_router
from routes.admin import router as admin_router
from routes.admin import require_admin
from routes.rooms import router as rooms_router
from routes.signin import router as signin_router

from fastapi import Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi import Depends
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
    https_only=os.getenv("SESSION_HTTPS_ONLY", "").lower() == "true"
)

# 加入帳號系統路由
app.include_router(auth_router)
app.include_router(signin_router)
app.include_router(admin_router)
app.include_router(rooms_router)


@app.get("/")
def home():
    return {"message": "SE-final 啟動成功"}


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
