
from fastapi import APIRouter, Depends, HTTPException, Request

from db import get_db

router = APIRouter(
    prefix="/admin",
    tags=["Admin"]
)


# 驗證目前登入者是否為管理員
def require_admin(request: Request):
    session_user = request.session.get("user")

    if not session_user:
        raise HTTPException(
            status_code=401,
            detail="請先登入"
        )

    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, username, name, role, status
                FROM users
                WHERE id = %s
                """,
                (session_user["id"],)
            )
            user = cur.fetchone()

    if not user or user["status"] != "approved":
        raise HTTPException(
            status_code=403,
            detail="帳號無效或尚未核准"
        )

    if user["role"] != "admin":
        raise HTTPException(
            status_code=403,
            detail="只有管理員可以執行此操作"
        )

    return user


# 1. 查看待審核帳號
@router.get("/pending")
def get_pending_users(admin=Depends(require_admin)):
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, username, name, role, status, created_at
                FROM users
                WHERE status = 'pending'
                ORDER BY created_at ASC
                """
            )
            users = cur.fetchall()

    return {
        "count": len(users),
        "users": users
    }


# 2. 核准使用者
@router.post("/approve/{user_id}")
def approve_user(
    user_id: int,
    admin=Depends(require_admin)
):
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE users
                SET status = 'approved',
                    reviewed_at = CURRENT_TIMESTAMP,
                    reviewed_by = %s
                WHERE id = %s
                  AND status = 'pending'
                  AND role != 'admin'
                RETURNING id, username, name, role, status
                """,
                (admin["id"], user_id)
            )

            user = cur.fetchone()

    if not user:
        raise HTTPException(
            status_code=404,
            detail="找不到待審核的使用者"
        )

    return {
        "message": "使用者核准成功",
        "user": user
    }


# 3. 拒絕使用者
@router.post("/reject/{user_id}")
def reject_user(
    user_id: int,
    admin=Depends(require_admin)
):
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE users
                SET status = 'rejected',
                    reviewed_at = CURRENT_TIMESTAMP,
                    reviewed_by = %s
                WHERE id = %s
                  AND status = 'pending'
                  AND role != 'admin'
                RETURNING id, username, name, role, status
                """,
                (admin["id"], user_id)
            )

            user = cur.fetchone()

    if not user:
        raise HTTPException(
            status_code=404,
            detail="找不到待審核的使用者"
        )

    return {
        "message": "使用者已拒絕",
        "user": user
    }
