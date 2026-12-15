from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request

from db import get_db
from routes.auth import require_approved_user

router = APIRouter(
    prefix="/admin",
    tags=["Admin"]
)


# 驗證目前登入者是否為管理員
def require_admin(request: Request):
    user = require_approved_user(request)
    if user["role"] != "admin":
        raise HTTPException(
            status_code=403,
            detail="只有管理員可以執行此操作"
        )

    return user


# 1. 查看待審核帳號
@router.get("/pending")
def get_pending_users(admin=Depends(require_admin)):
    users = pending_users()
    return {"count": len(users), "users": users}


def pending_users(*, teachers_only: bool = False):
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, username, name, role, status, created_at
                FROM users
                WHERE status = 'pending' AND (NOT %s OR role = 'teacher')
                ORDER BY created_at ASC, id ASC
                """,
                (teachers_only,),
            )
            return cur.fetchall()


# 2. 核准使用者
@router.post("/approve/{user_id}")
def approve_user(
    user_id: int,
    admin=Depends(require_admin)
):
    user = review_pending_user(user_id, admin["id"], "approved")
    return {"message": "使用者核准成功", "user": user}


@router.post("/reject/{user_id}")
def reject_user(user_id: int, admin=Depends(require_admin)):
    user = review_pending_user(user_id, admin["id"], "rejected")
    return {"message": "使用者已拒絕", "user": user}


def review_pending_user(
    user_id: int, reviewer_id: int, status: Literal["approved", "rejected"], *, teachers_only: bool = False,
):
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE users
                SET status = %s,
                    reviewed_at = CURRENT_TIMESTAMP,
                    reviewed_by = %s
                WHERE id = %s
                  AND status = 'pending'
                  AND role != 'admin'
                  AND (NOT %s OR role = 'teacher')
                RETURNING id, username, name, role, status
                """,
                (status, reviewer_id, user_id, teachers_only)
            )

            user = cur.fetchone()

    if not user:
        raise HTTPException(
            status_code=404,
            detail="找不到待審核的使用者"
        )

    return user
