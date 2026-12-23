from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from datetime import date, datetime, timedelta
from typing import List, Optional
from db import get_db
from routes.auth import get_current_user
from routes.room_occupancy import TAIPEI_TIME, course_slots, ensure_no_course_conflict

router = APIRouter(prefix="/borrows", tags=["Borrows"])

# --- 資料格式定義 ---
class ItemCreate(BaseModel):
    item_id: int
    quantity: int = 1

class BorrowCreate(BaseModel):
    room_id: int
    borrow_date: date
    start_period: int
    end_period: int
    purpose: Optional[str] = None # 借用目的（選填）
    items: List[ItemCreate] = []  # 多項物品


# --- 1. 取得可借物品清單 ---
@router.get("/items")
def get_items(current_user = Depends(get_current_user)):
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT i.id, i.item_code, i.name, i.category,
                       to_jsonb(i)->>'name_en' AS name_en,
                       GREATEST(i.total_qty - COALESCE(checked_out.quantity, 0), 0) AS available_qty
                FROM items AS i
                LEFT JOIN (
                    SELECT bri.item_id, SUM(bri.quantity) AS quantity
                    FROM borrow_request_items AS bri
                    JOIN borrow_requests AS br ON br.id = bri.borrow_request_id
                    WHERE br.status = 'checked_out'
                    GROUP BY bri.item_id
                ) AS checked_out ON checked_out.item_id = i.id
                WHERE i.is_active
                ORDER BY i.id
            """)
            items = cur.fetchall()
    return {"items": items}


# --- 2. 取得教室清單 ---
@router.get("/rooms")
def get_rooms(current_user = Depends(get_current_user)):
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT id, code, name, floor, capacity, equipment, image_url
                FROM rooms
                ORDER BY code
            """)
            rooms = cur.fetchall()
    return {"rooms": rooms}


# --- 3. 建立借用申請單 ---
@router.post("/")
def create_borrow_request(
    data: BorrowCreate,
    current_user = Depends(get_current_user)
):
    # 解決 KeyError 的關鍵修改：先將 user_id 拿出來
    # 因為你的 get_current_user 回傳的是 {"user": {"id": ...}}
    real_user_id = current_user["user"]["id"]
    
    # 基本時間檢查
    today = datetime.now(TAIPEI_TIME).date()

    if data.borrow_date < today:
        raise HTTPException(
            status_code=400,
            detail="不能申請過去日期的借用"
        )

    if data.start_period > data.end_period:
        raise HTTPException(
            status_code=400,
            detail="開始節次不能大於結束節次"
        )
        
    with get_db() as conn:
        with conn.cursor() as cur:

            # 檢查節次是否合法
            if not (1 <= data.start_period <= data.end_period <= 13):
                raise HTTPException(
                    status_code=400,
                    detail="借用節次不合法"
                )

            # 取得開始節次的時間
            cur.execute(
                "SELECT start_time FROM periods WHERE period_no = %s",
                (data.start_period,)
            )
            period = cur.fetchone()

            if not period:
                raise HTTPException(
                    status_code=400,
                    detail="找不到指定節次"
                )

            now = datetime.now(TAIPEI_TIME)

            if data.borrow_date == now.date():
                if now.time() >= period["start_time"]:
                    raise HTTPException(
                        status_code=400,
                        detail="不能申請已經開始的節次"
                    )

            # 與排課寫入、借用審核使用同一張表的交易鎖。
            cur.execute("LOCK TABLE borrow_requests IN ROW EXCLUSIVE MODE")
            ensure_no_course_conflict(cur, data.room_id, data.borrow_date, data.start_period, data.end_period)

            # 檢查物品數量與總庫存
            if data.items:
                seen_items = set()

                for item in data.items:

                    # 檢查數量是否合法
                    if item.quantity <= 0:
                        raise HTTPException(
                            status_code=400,
                            detail="借用數量必須大於 0"
                        )

                    # 防止重複提交相同物品
                    if item.item_id in seen_items:
                        raise HTTPException(
                            status_code=400,
                            detail="不能重複申請相同物品"
                        )

                    seen_items.add(item.item_id)

                    # 查詢物品庫存
                    cur.execute(
                        """
                        SELECT name, total_qty, is_active
                        FROM items
                        WHERE id = %s
                        """,
                        (item.item_id,)
                    )

                    stock = cur.fetchone()

                    # 檢查物品是否存在
                    if not stock:
                        raise HTTPException(
                            status_code=400,
                            detail="借用物品不存在"
                        )

                    # 檢查物品是否停用
                    if not stock["is_active"]:
                        raise HTTPException(
                            status_code=400,
                            detail=f'{stock["name"]}目前不開放借用'
                        )

                    # 檢查是否超過總庫存
                    if item.quantity > stock["total_qty"]:
                        raise HTTPException(
                            status_code=400,
                            detail=f'{stock["name"]}庫存不足，總庫存為 {stock["total_qty"]} 件'
                        )

            # 步驟 A: 寫入主表 borrow_requests
            cur.execute(
                """
                INSERT INTO borrow_requests 
                (user_id, room_id, borrow_date, start_period, end_period, purpose)
                VALUES (%s, %s, %s, %s, %s, %s)
                RETURNING id
                """,
                (real_user_id, data.room_id, data.borrow_date, 
                 data.start_period, data.end_period, data.purpose)
            )
            request_id = cur.fetchone()["id"]
            
            # 步驟 B: 寫入明細表 borrow_request_items
            if data.items:
                for item in data.items:
                    cur.execute(
                        """
                        INSERT INTO borrow_request_items 
                        (borrow_request_id, item_id, quantity)
                        VALUES (%s, %s, %s)
                        """,
                        (request_id, item.item_id, item.quantity)
                    )
            
            conn.commit()
            
    return {"message": "申請已送出", "request_id": request_id}
# --- 4. 查詢我的借用紀錄 ---
@router.get("/my")
def get_my_borrows(current_user = Depends(get_current_user)):
    real_user_id = current_user["user"]["id"]
    
    with get_db() as conn:
        with conn.cursor() as cur:
            # 使用 JOIN 將借用單、教室、物品明細全部撈出來
            # 使用 json_agg 將多個物品打包成一個 JSON 陣列，方便前端使用
            cur.execute(
                """
                SELECT 
                    br.id, br.borrow_date, br.start_period, br.end_period, 
                    br.purpose, br.status, br.review_comment, br.created_at,
                    r.code as room_code, r.name as room_name,
                    COALESCE(
                        json_agg(
                            json_build_object('name', i.name, 'name_en', to_jsonb(i)->>'name_en', 'quantity', bri.quantity)
                        ) FILTER (WHERE i.id IS NOT NULL), 
                        '[]'
                    ) as items
                FROM borrow_requests br
                JOIN rooms r ON br.room_id = r.id
                LEFT JOIN borrow_request_items bri ON br.id = bri.borrow_request_id
                LEFT JOIN items i ON bri.item_id = i.id
                WHERE br.user_id = %s
                GROUP BY br.id, r.code, r.name
                ORDER BY br.borrow_date DESC, br.start_period DESC
                """,
                (real_user_id,)
            )
            records = cur.fetchall()
            
    return {"records": records}


# --- 5. 取消預約 ---
@router.post("/cancel/{borrow_id}")
def cancel_borrow(borrow_id: int, current_user = Depends(get_current_user)):
    real_user_id = current_user["user"]["id"]
    
    with get_db() as conn:
        with conn.cursor() as cur:
            # 只能取消自己的單子，且狀態必須是 pending（待審核）
            cur.execute(
                """
                UPDATE borrow_requests
                SET status = 'cancelled'
                WHERE id = %s AND user_id = %s AND status = 'pending'
                RETURNING id
                """,
                (borrow_id, real_user_id)
            )
            cancelled = cur.fetchone()
            
        conn.commit()

    if not cancelled:
        raise HTTPException(
            status_code=400, 
            detail="找不到該預約單，或該單據已無法取消（可能已審核或已取消）"
        )
        
    return {"message": "已成功取消預約", "borrow_id": cancelled["id"]}

# --- 6. 取得特定教室、特定週次的預約狀況 ---
@router.get("/room/{room_id}/week")
def get_room_week_borrows(
    room_id: int, 
    start_date: date, # 該週的星期一日期
    current_user = Depends(get_current_user)
):
    end_date = start_date + timedelta(days=6)
    
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, borrow_date, start_period, end_period, status
                FROM borrow_requests
                WHERE room_id = %s 
                  AND borrow_date BETWEEN %s AND %s
                  AND status IN ('pending', 'approved', 'checked_out')
                ORDER BY (status = 'pending') DESC, id ASC
                """,
                (room_id, start_date, end_date)
            )
            records = cur.fetchall()
            scheduled = course_slots(cur, start_date, end_date, room_id)

    return {"records": records, "course_slots": scheduled}


# --- 7. 取得指定日期所有教室的預約狀況 ---
@router.get("/date")
def get_date_borrows(
    date: date, 
    current_user = Depends(get_current_user)
):
    with get_db() as conn:
        with conn.cursor() as cur:
            # 撈取該日所有未取消、未退件的預約單
            cur.execute(
                """
                SELECT id, room_id, start_period, end_period, status
                FROM borrow_requests
                WHERE borrow_date = %s
                  AND status IN ('pending', 'approved', 'checked_out')
                """,
                (date,)
            )
            records = cur.fetchall()
            scheduled = course_slots(cur, date, date)

    return {"records": records, "course_slots": scheduled}
