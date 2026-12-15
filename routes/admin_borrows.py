from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from typing import Optional
from db import get_db
from routes.admin import require_admin
from routes.room_occupancy import ensure_no_course_conflict

router = APIRouter(prefix="/admin/borrows", tags=["Admin Borrows"])

class ReviewData(BaseModel):
    action: str # 'approve' 或 'reject'
    comment: Optional[str] = ""

# --- 1. 取得所有借用紀錄 (供管理員篩選) ---
@router.get("")
def get_all_borrows(admin = Depends(require_admin)):
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT 
                    br.id, br.borrow_date, br.start_period, br.end_period, 
                    br.purpose, br.status, br.review_comment, 
                    r.code as room_code, r.name as room_name,
                    u.name as user_name, u.username as user_username,
                    COALESCE(
                        json_agg(
                            json_build_object('name', i.name, 'name_en', to_jsonb(i)->>'name_en', 'quantity', bri.quantity)
                        ) FILTER (WHERE i.id IS NOT NULL), 
                        '[]'
                    ) as items
                FROM borrow_requests br
                JOIN rooms r ON br.room_id = r.id
                JOIN users u ON br.user_id = u.id
                LEFT JOIN borrow_request_items bri ON br.id = bri.borrow_request_id
                LEFT JOIN items i ON bri.item_id = i.id
                GROUP BY br.id, r.code, r.name, u.name, u.username
                ORDER BY br.created_at DESC
                """
            )
            records = cur.fetchall()
    return {"records": records}


# --- 2. 審核預約 (核准/退件) ---
@router.post("/{borrow_id}/review")
def review_borrow(borrow_id: int, data: ReviewData, admin = Depends(require_admin)):
    if data.action not in ['approve', 'reject']:
        raise HTTPException(status_code=400, detail="無效的操作")


    with get_db() as conn:
        with conn.cursor() as cur:

            # 防止多位管理員同時核准造成衝突
            cur.execute(
                "LOCK TABLE borrow_requests IN SHARE ROW EXCLUSIVE MODE"
            )

            # 先確認這張單子存在且是 pending 狀態
            cur.execute(
                """
                SELECT room_id, borrow_date, start_period, end_period
                FROM borrow_requests
                WHERE id = %s AND status = 'pending'
                """,
                (borrow_id,)
            )

            record = cur.fetchone()

            if not record:
                raise HTTPException(
                    status_code=400,
                    detail="找不到該單據或已審核過"
                )
            if data.action == 'reject':
                # 退件
                cur.execute(
                    "UPDATE borrow_requests SET status = 'rejected', reviewer_id = %s, review_comment = %s, reviewed_at = CURRENT_TIMESTAMP WHERE id = %s",
                    (admin["id"], data.comment, borrow_id)
                )
            else:
                ensure_no_course_conflict(
                    cur, record["room_id"], record["borrow_date"], record["start_period"], record["end_period"],
                )

                # 取得本次申請的物品與數量
                cur.execute(
                    """
                    SELECT i.id AS item_id, i.name, i.total_qty, i.is_active,
                           SUM(bri.quantity) AS quantity
                    FROM borrow_request_items bri
                    JOIN items i ON i.id = bri.item_id
                    WHERE bri.borrow_request_id = %s
                    GROUP BY i.id, i.name, i.total_qty
                    """,
                    (borrow_id,)
                )

                requested_items = cur.fetchall()

                # 逐一檢查物品庫存
                for item in requested_items:
                    if not item["is_active"]:
                        raise HTTPException(status_code=409, detail="申請包含已移除的設備，無法核准")
                    for period_no in range(
                        record["start_period"],
                        record["end_period"] + 1
                    ):
                        cur.execute(
                            """
                            SELECT COALESCE(SUM(bri.quantity), 0) AS used_qty
                            FROM borrow_request_items bri
                            JOIN borrow_requests br
                                ON br.id = bri.borrow_request_id
                            WHERE bri.item_id = %s
                              AND br.borrow_date = %s
                              AND br.status IN ('approved', 'checked_out')
                              AND br.id != %s
                              AND br.start_period <= %s
                              AND br.end_period >= %s
                            """,
                            (
                                item["item_id"],
                                record["borrow_date"],
                                borrow_id,
                                period_no,
                                period_no
                            )
                        )

                        used_qty = cur.fetchone()["used_qty"]
                        available_qty = item["total_qty"] - used_qty

                        if item["quantity"] > available_qty:
                            raise HTTPException(
                                status_code=400,
                                detail=(
                                    f'{item["name"]}庫存不足，'
                                    f'第{period_no}節剩餘'
                                    f'{available_qty}件，無法核准'
                                )
                            )

                # 核准
                cur.execute(
                    "UPDATE borrow_requests SET status = 'approved', reviewer_id = %s, review_comment = %s, reviewed_at = CURRENT_TIMESTAMP WHERE id = %s",
                    (admin["id"], data.comment, borrow_id)
                )
                
                # 自動退件衝突單 (同教室、同日期、時段重疊、狀態為 pending、且不是自己)
                cur.execute(
                    """
                    UPDATE borrow_requests
                    SET status = 'rejected', 
                        reviewer_id = %s, 
                        review_comment = '已被他人搶先預約',
                        reviewed_at = CURRENT_TIMESTAMP
                    WHERE room_id = %s 
                      AND borrow_date = %s
                      AND status = 'pending'
                      AND id != %s
                      AND (start_period <= %s AND end_period >= %s)
                    """,
                    (admin["id"], record["room_id"], record["borrow_date"], borrow_id, record["end_period"], record["start_period"])
                )
        conn.commit()

    return {"message": "審核完成"}


# --- 3. 註記領用 ---
@router.post("/{borrow_id}/checkout")
def checkout_borrow(borrow_id: int, admin = Depends(require_admin)):
    with get_db() as conn:
        with conn.cursor() as cur:

            # 防止同時領用造成庫存衝突
            cur.execute(
                "LOCK TABLE borrow_requests IN SHARE ROW EXCLUSIVE MODE"
            )

            # 確認申請單已核准
            cur.execute(
                """
                SELECT id, borrow_date
                FROM borrow_requests
                WHERE id = %s AND status = 'approved'
                """,
                (borrow_id,)
            )

            record = cur.fetchone()

            if not record:
                raise HTTPException(
                    status_code=400,
                    detail="單據狀態不正確，無法領用"
                )

            # 取得本次申請的物品
            cur.execute(
                """
                SELECT i.id AS item_id, i.name, i.total_qty,
                       SUM(bri.quantity) AS quantity
                FROM borrow_request_items bri
                JOIN items i ON i.id = bri.item_id
                WHERE bri.borrow_request_id = %s
                GROUP BY i.id, i.name, i.total_qty
                """,
                (borrow_id,)
            )

            requested_items = cur.fetchall()

            # 檢查實際尚未歸還的物品數量
            for item in requested_items:
                cur.execute(
                    """
                    SELECT COALESCE(SUM(bri.quantity), 0) AS used_qty
                    FROM borrow_request_items bri
                    JOIN borrow_requests br
                        ON br.id = bri.borrow_request_id
                    WHERE bri.item_id = %s
                      AND br.status = 'checked_out'
                    """,
                    (item["item_id"],)
                )

                used_qty = cur.fetchone()["used_qty"]
                available_qty = item["total_qty"] - used_qty

                if item["quantity"] > available_qty:
                    raise HTTPException(
                        status_code=400,
                        detail=(
                            f'{item["name"]}尚有物品未歸還，'
                            f'目前可領用{max(0, available_qty)}件，'
                            f'庫存不足，無法領用'
                        )
                    )

            # 確認領用
            cur.execute(
                """
                UPDATE borrow_requests
                SET status = 'checked_out',
                    checked_out_at = CURRENT_TIMESTAMP,
                    checked_out_by = %s
                WHERE id = %s AND status = 'approved'
                RETURNING id
                """,
                (admin["id"], borrow_id)
            )

            if not cur.fetchone():
                raise HTTPException(
                    status_code=400,
                    detail="單據狀態不正確，無法領用"
                )

        conn.commit()

    return {"message": "已註記領用"}

# --- 4. 確認歸還 ---
@router.post("/{borrow_id}/return")
def return_borrow(borrow_id: int, admin = Depends(require_admin)):
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE borrow_requests 
                SET status = 'returned', returned_at = CURRENT_TIMESTAMP, returned_by = %s
                WHERE id = %s AND status = 'checked_out'
                RETURNING id
                """,
                (admin["id"], borrow_id)
            )
            if not cur.fetchone():
                raise HTTPException(status_code=400, detail="單據狀態不正確，無法歸還")
        conn.commit()
    return {"message": "已確認歸還"}
