from typing import Literal

from fastapi import APIRouter, Form, HTTPException, Request
from psycopg.errors import UniqueViolation
from pwdlib import PasswordHash

from db import get_db

router = APIRouter(
    prefix="/auth",
    tags=["Authentication"]
)

password_hash = PasswordHash.recommended()


@router.post("/register")
def register(
    username: str = Form(...),
    password: str = Form(...),
    name: str = Form(...)
):
    user = create_pending_account(username, password, name, role="user")
    return {"message": "註冊成功，請等待管理員審核", "user": user}


def create_pending_account(username: str, password: str, name: str, *, role: Literal["user", "teacher"]):
    username = username.strip()
    name = name.strip()

    # 檢查基本資料
    if not username or not name:
        raise HTTPException(
            status_code=400,
            detail="帳號和姓名不能為空"
        )

    if len(username) > 50:
        raise HTTPException(
            status_code=400,
            detail="帳號不可超過 50 個字元"
        )

    if len(name) > 100:
        raise HTTPException(
            status_code=400,
            detail="姓名不可超過 100 個字元"
        )

    if len(password) < 8:
        raise HTTPException(
            status_code=400,
            detail="密碼至少需要 8 個字元"
        )

    # 使用 Argon2 雜湊密碼
    hashed_password = password_hash.hash(password)

    try:
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO users
                    (username, password_hash, name, role, status)
                    VALUES (%s, %s, %s, %s, 'pending')
                    RETURNING id, username, name, role, status
                    """,
                    (username, hashed_password, name, role)
                )

                user = cur.fetchone()

        return user

    except UniqueViolation:
        raise HTTPException(
            status_code=409,
            detail="此帳號已經被使用"
        )

@router.post("/login")
def login(
    request: Request,
    username: str = Form(...),
    password: str = Form(...)
):
    user = authenticate(username, password)
    start_session(request, user)
    return {
        "message": "登入成功",
        "user": request.session["user"]
    }


def authenticate(username: str, password: str):
    username = username.strip()

    # 查詢使用者
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, username, password_hash, name, role, status
                FROM users
                WHERE username = %s
                """,
                (username,)
            )
            user = cur.fetchone()

    # 驗證帳號與密碼
    if not user or not password_hash.verify(
        password, user["password_hash"]
    ):
        raise HTTPException(
            status_code=401,
            detail="帳號或密碼錯誤"
        )

    # 檢查審核狀態
    if user["status"] == "pending":
        raise HTTPException(
            status_code=403,
            detail="帳號尚未通過管理員審核"
        )

    if user["status"] == "rejected":
        raise HTTPException(
            status_code=403,
            detail="帳號申請已被拒絕"
        )

    return user


def start_session(request: Request, user):
    request.session.clear()

    request.session["user"] = {
        "id": user["id"],
        "username": user["username"],
        "name": user["name"],
        "role": user["role"]
    }


@router.post("/logout")
def logout(request: Request):
    request.session.clear()

    return {
        "message": "登出成功"
    }

@router.get("/me")
def get_current_user(request: Request):
    user = request.session.get("user")

    if not user:
        raise HTTPException(
            status_code=401,
            detail="尚未登入"
        )

    return {
        "user": user
    }


def require_approved_user(request: Request):
    session_user = get_current_user(request)["user"]
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, username, name, role, status FROM users WHERE id = %s",
                (session_user["id"],),
            )
            user = cur.fetchone()
    if not user or user["status"] != "approved":
        raise HTTPException(status_code=403, detail="帳號無效或尚未核准")
    return user
