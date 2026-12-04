
import os

from dotenv import load_dotenv
from fastapi import FastAPI
from starlette.middleware.sessions import SessionMiddleware

from db import get_db
from routes.auth import router as auth_router
from routes.admin import router as admin_router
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

# Session 中介軟體
app.add_middleware(
    SessionMiddleware,
    secret_key=secret_key,
    session_cookie="se_final_session",
    same_site="lax",
    https_only=False
)

# 加入帳號系統路由
app.include_router(auth_router)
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