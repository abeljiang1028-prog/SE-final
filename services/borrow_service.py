from datetime import date, datetime, timedelta
from typing import Any

from services.conflict import _table_exists, check_all_conflicts


def get_week_bounds(target_date: date | None = None) -> tuple[date, date, list[date]]:
    """
    給定任一天（預設今天），回傳該週的 (week_start 週一, week_end 週日, 7天日期清單)。
    """
    base = target_date or date.today()
    # isoweekday(): 週一=1 ... 週日=7
    week_start = base - timedelta(days=base.isoweekday() - 1)
    week_end = week_start + timedelta(days=6)
    days = [week_start + timedelta(days=offset) for offset in range(7)]
    return week_start, week_end, days


def list_rooms(conn) -> list[dict[str, Any]]:
    """取得所有教室列表（供下拉選單與週視圖切換）。"""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT id, code, name, floor, capacity, equipment, description
            FROM rooms
            ORDER BY floor ASC, code ASC, id ASC
            """
        )
        return cur.fetchall()


def get_room_by_id(conn, room_id: int) -> dict[str, Any] | None:
    """依 room_id 取得單一教室資料。"""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT id, code, name, floor, capacity, equipment, description
            FROM rooms
            WHERE id = %s
            """,
            (room_id,),
        )
        return cur.fetchone()


def list_periods(conn) -> list[dict[str, Any]]:
    """取得第 1～13 節次設定（包含第 5 節午休 is_break 標記）。"""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT period_no, start_time, end_time, is_break
            FROM periods
            ORDER BY period_no ASC
            """
        )
        return cur.fetchall()


def list_active_items(conn) -> list[dict[str, Any]]:
    """取得所有可借用的啟用物品。"""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT id, item_code, name, category, total_qty, is_active
            FROM items
            WHERE is_active = TRUE
            ORDER BY id ASC
            """
        )
        return cur.fetchall()


def _attach_items_to_requests(conn, requests: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """為借用單列表補上各自的物品明細清單（items）。"""
    if not requests:
        return requests

    req_ids = [r["id"] for r in requests]
    items_by_req: dict[int, list[dict[str, Any]]] = {rid: [] for rid in req_ids}

    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT bri.borrow_request_id,
                   bri.item_id,
                   bri.quantity,
                   i.item_code,
                   i.name AS item_name,
                   i.category
            FROM borrow_request_items bri
            JOIN items i ON i.id = bri.item_id
            WHERE bri.borrow_request_id = ANY(%s)
            ORDER BY i.id ASC
            """,
            (req_ids,),
        )
        for row in cur.fetchall():
            items_by_req[row["borrow_request_id"]].append(row)

    for req in requests:
        req["items"] = items_by_req.get(req["id"], [])

    return requests


def get_week_schedule_matrix(
    conn,
    room_id: int,
    target_date: date | None = None,
) -> dict[str, Any]:
    """
    組裝指定教室、指定日期所屬一週（週一～週日 × 第 1～13 節）的週視圖資料。
    """
    week_start, week_end, days = get_week_bounds(target_date)
    periods = list_periods(conn)

    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT br.id,
                   br.user_id,
                   br.room_id,
                   br.borrow_date,
                   br.start_period,
                   br.end_period,
                   br.purpose,
                   br.status,
                   br.review_comment,
                   br.created_at,
                   u.name AS user_name,
                   u.username
            FROM borrow_requests br
            JOIN users u ON u.id = br.user_id
            WHERE br.room_id = %s
              AND br.borrow_date BETWEEN %s AND %s
              AND br.status <> 'cancelled'
            ORDER BY br.borrow_date ASC, br.start_period ASC, br.id ASC
            """,
            (room_id, week_start, week_end),
        )
        week_requests = cur.fetchall()

    _attach_items_to_requests(conn, week_requests)

    # 若模組三的 course_schedules 已存在，也一併撈出當週固定排課供週視圖參考
    courses_by_weekday: dict[int, list[dict[str, Any]]] = {d: [] for d in range(1, 8)}
    if _table_exists(conn, "courses") and _table_exists(conn, "course_schedules"):
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT cs.weekday,
                       cs.start_period,
                       cs.end_period,
                       c.name AS course_name,
                       u.name AS teacher_name
                FROM course_schedules cs
                JOIN courses c ON c.id = cs.course_id
                LEFT JOIN users u ON u.id = c.teacher_id
                WHERE cs.room_id = %s
                  AND cs.semester_id = (
                      SELECT id FROM semesters WHERE is_current LIMIT 1
                  )
                ORDER BY cs.weekday ASC, cs.start_period ASC
                """,
                (room_id,),
            )
            for c_row in cur.fetchall():
                courses_by_weekday.setdefault(c_row["weekday"], []).append(c_row)

    # 建立 13 列（periods） × 7 欄（days） 矩陣
    # 每個 cell 包含：
    #   - date: 該格日期
    #   - weekday: 1..7
    #   - period: period dict
    #   - requests: 落在該格節次區間內的借用單列表
    #   - courses: 落在該格節次區間內的固定排課列表
    matrix_rows: list[dict[str, Any]] = []
    for p in periods:
        p_no = p["period_no"]
        cells: list[dict[str, Any]] = []
        for d in days:
            weekday = d.isoweekday()
            cell_reqs = [
                r
                for r in week_requests
                if r["borrow_date"] == d and r["start_period"] <= p_no <= r["end_period"]
            ]
            cell_courses = [
                c
                for c in courses_by_weekday.get(weekday, [])
                if c["start_period"] <= p_no <= c["end_period"]
            ]
            cells.append(
                {
                    "date": d,
                    "weekday": weekday,
                    "period": p,
                    "requests": cell_reqs,
                    "courses": cell_courses,
                }
            )
        matrix_rows.append(
            {
                "period": p,
                "cells": cells,
            }
        )

    return {
        "week_start": week_start,
        "week_end": week_end,
        "prev_week_date": week_start - timedelta(days=7),
        "next_week_date": week_start + timedelta(days=7),
        "current_week_date": date.today(),
        "days": days,
        "periods": periods,
        "matrix_rows": matrix_rows,
        "week_requests": week_requests,
    }


def get_item_availability(
    conn,
    target_date: date,
    start_period: int,
    end_period: int,
) -> list[dict[str, Any]]:
    """
    計算指定日期與節次區間內，各啟用物品的總數、已佔用數（approved / checked_out）、
    待審中申請數量，以及目前剩餘可用數量。
    """
    items = list_active_items(conn)
    if not items:
        return []

    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT bri.item_id,
                   COALESCE(SUM(bri.quantity), 0) AS reserved_qty
            FROM borrow_request_items bri
            JOIN borrow_requests br ON br.id = bri.borrow_request_id
            WHERE br.borrow_date = %s
              AND br.status IN ('approved', 'checked_out')
              AND NOT (br.end_period < %s OR %s < br.start_period)
            GROUP BY bri.item_id
            """,
            (target_date, start_period, end_period),
        )
        reserved_map = {r["item_id"]: int(r["reserved_qty"]) for r in cur.fetchall()}

        cur.execute(
            """
            SELECT bri.item_id,
                   COALESCE(SUM(bri.quantity), 0) AS pending_qty
            FROM borrow_request_items bri
            JOIN borrow_requests br ON br.id = bri.borrow_request_id
            WHERE br.borrow_date = %s
              AND br.status = 'pending'
              AND NOT (br.end_period < %s OR %s < br.start_period)
            GROUP BY bri.item_id
            """,
            (target_date, start_period, end_period),
        )
        pending_map = {r["item_id"]: int(r["pending_qty"]) for r in cur.fetchall()}

    result: list[dict[str, Any]] = []
    for it in items:
        reserved = reserved_map.get(it["id"], 0)
        pending_qty = pending_map.get(it["id"], 0)
        available = max(0, int(it["total_qty"]) - reserved)
        result.append(
            {
                **it,
                "reserved_qty": reserved,
                "pending_qty": pending_qty,
                "available_qty": available,
            }
        )
    return result


def create_borrow_request(
    conn,
    user_id: int,
    room_id: int,
    borrow_date: date,
    start_period: int,
    end_period: int,
    purpose: str | None,
    requested_items: list[tuple[int, int]],
) -> tuple[bool, str, int | None]:
    """
    建立借用申請單（狀態為 pending）。
    同教室同時段允許有多張申請單送審，但若已有已核准/已借出或排課衝突，
    會回傳提示訊息（仍可視需求決定是否允許送審；此處在已佔用時阻擋並清楚說明）。
    """
    if start_period < 1 or end_period > 13 or end_period < start_period:
        return False, "節次區間不合法（需介於第 1～13 節且結束節次不得小於開始節次）", None

    room = get_room_by_id(conn, room_id)
    if not room:
        return False, "找不到指定的教室", None

    # 合併相同 item_id 的數量
    merged_items: dict[int, int] = {}
    for item_id, qty in requested_items:
        if qty > 0:
            merged_items[item_id] = merged_items.get(item_id, 0) + qty

    # 檢查物品庫存是否足夠
    avail_list = get_item_availability(conn, borrow_date, start_period, end_period)
    avail_map = {row["id"]: row for row in avail_list}

    for item_id, qty in merged_items.items():
        info = avail_map.get(item_id)
        if not info:
            return False, f"物品 ID {item_id} 不存在或已停用", None
        if qty > info["available_qty"]:
            return (
                False,
                f"「{info['name']}」在該時段剩餘可用數量僅剩 {info['available_qty']} 個（申請 {qty} 個）",
                None,
            )

    # 若已有已核准/已借出的借用單或固定排課佔用，提醒使用者
    conflicts = check_all_conflicts(conn, room_id, borrow_date, start_period, end_period)
    if conflicts:
        reasons = []
        for c in conflicts:
            d = c["detail"]
            if c["source"] == "borrow":
                reasons.append(
                    f"已有核准/借出申請（第 {d['start_period']}～{d['end_period']} 節，借用人：{d['user_name']}）"
                )
            elif c["source"] == "course":
                reasons.append(
                    f"已有固定排課《{d['course_name']}》（第 {d['start_period']}～{d['end_period']} 節）"
                )
        return False, "該時段已被佔用：" + "；".join(reasons), None

    clean_purpose = (purpose or "").strip() or None

    with conn.transaction():
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO borrow_requests
                    (user_id, room_id, borrow_date, start_period, end_period, purpose, status)
                VALUES (%s, %s, %s, %s, %s, %s, 'pending')
                RETURNING id
                """,
                (user_id, room_id, borrow_date, start_period, end_period, clean_purpose),
            )
            request_id = cur.fetchone()["id"]

            for item_id, qty in merged_items.items():
                cur.execute(
                    """
                    INSERT INTO borrow_request_items (borrow_request_id, item_id, quantity)
                    VALUES (%s, %s, %s)
                    """,
                    (request_id, item_id, qty),
                )

    return True, "借用申請已送出，等待管理員審核", request_id


def review_borrow_request(
    conn,
    request_id: int,
    admin_id: int,
    decision: str,
    review_comment: str | None = None,
) -> tuple[bool, str]:
    """
    管理員審核借用單：
    - decision == 'approve'：核准本單，並將同一教室、同一日期、重疊節次的其他 pending 申請單自動退件。
    - decision == 'reject'：退件本單。
    """
    if decision not in ("approve", "reject"):
        return False, "無效的審核動作"

    comment = (review_comment or "").strip() or None

    with conn.transaction():
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, room_id, borrow_date, start_period, end_period, status, review_comment
                FROM borrow_requests
                WHERE id = %s
                FOR UPDATE
                """,
                (request_id,),
            )
            req = cur.fetchone()
            if not req:
                return False, "找不到指定的借用申請單"

            if req["status"] != "pending":
                return False, f"此申請單目前狀態為「{req['status']}」，無法再次審核"

            if decision == "reject":
                cur.execute(
                    """
                    UPDATE borrow_requests
                    SET status = 'rejected',
                        reviewer_id = %s,
                        review_comment = %s,
                        reviewed_at = %s
                    WHERE id = %s
                    """,
                    (admin_id, comment, datetime.now(), request_id),
                )
                return True, f"申請單 #{request_id} 已退件"

            # decision == 'approve'：先確認是否有其他已核准/已借出衝突或排課衝突
            conflicts = check_all_conflicts(
                conn,
                room_id=req["room_id"],
                target_date=req["borrow_date"],
                start_period=req["start_period"],
                end_period=req["end_period"],
                exclude_request_id=request_id,
            )
            if conflicts:
                return False, "核准失敗：該教室在此時段已有已核准/借出紀錄或固定排課衝突"

            # 再次確認物品庫存是否足夠
            cur.execute(
                """
                SELECT bri.item_id, bri.quantity, i.name, i.total_qty
                FROM borrow_request_items bri
                JOIN items i ON i.id = bri.item_id
                WHERE bri.borrow_request_id = %s
                """,
                (request_id,),
            )
            req_items = cur.fetchall()

            avail_list = get_item_availability(
                conn,
                target_date=req["borrow_date"],
                start_period=req["start_period"],
                end_period=req["end_period"],
            )
            avail_map = {row["id"]: row["available_qty"] for row in avail_list}

            for ri in req_items:
                if ri["quantity"] > avail_map.get(ri["item_id"], 0):
                    return False, f"核准失敗：「{ri['name']}」可用數量不足"

            now = datetime.now()
            cur.execute(
                """
                UPDATE borrow_requests
                SET status = 'approved',
                    reviewer_id = %s,
                    review_comment = %s,
                    reviewed_at = %s
                WHERE id = %s
                """,
                (admin_id, comment, now, request_id),
            )

            # 同教室、同日期、重疊節次的其他 pending 申請單自動退件
            auto_reject_reason = "同教室同時段已有申請單獲准，系統自動退件"
            if comment:
                auto_reject_reason = f"{auto_reject_reason}（核准備註：{comment}）"

            cur.execute(
                """
                UPDATE borrow_requests
                SET status = 'rejected',
                    reviewer_id = %s,
                    review_comment = CASE
                        WHEN review_comment IS NULL OR review_comment = '' THEN %s
                        ELSE review_comment || '；' || %s
                    END,
                    reviewed_at = %s
                WHERE id <> %s
                  AND room_id = %s
                  AND borrow_date = %s
                  AND status = 'pending'
                  AND NOT (end_period < %s OR %s < start_period)
                RETURNING id
                """,
                (
                    admin_id,
                    auto_reject_reason,
                    auto_reject_reason,
                    now,
                    request_id,
                    req["room_id"],
                    req["borrow_date"],
                    req["start_period"],
                    req["end_period"],
                ),
            )
            auto_rejected_rows = cur.fetchall()

    if auto_rejected_rows:
        rejected_ids = ", ".join(f"#{r['id']}" for r in auto_rejected_rows)
        return (
            True,
            f"申請單 #{request_id} 已核准！同教室同時段申請單 {rejected_ids} 已自動退件",
        )
    return True, f"申請單 #{request_id} 已核准"


def mark_checked_out(conn, request_id: int, admin_id: int) -> tuple[bool, str]:
    """管理員註記領用借出（approved -> checked_out）。"""
    with conn.cursor() as cur:
        cur.execute(
            """
            UPDATE borrow_requests
            SET status = 'checked_out',
                checked_out_by = %s,
                checked_out_at = %s
            WHERE id = %s
              AND status = 'approved'
            RETURNING id
            """,
            (admin_id, datetime.now(), request_id),
        )
        updated = cur.fetchone()

    if not updated:
        return False, "僅「已核准（approved）」狀態的申請單可註記領用借出"
    return True, f"申請單 #{request_id} 已註記領用借出"


def mark_returned(conn, request_id: int, admin_id: int) -> tuple[bool, str]:
    """管理員確認歸還（checked_out -> returned）。"""
    with conn.cursor() as cur:
        cur.execute(
            """
            UPDATE borrow_requests
            SET status = 'returned',
                returned_by = %s,
                returned_at = %s
            WHERE id = %s
              AND status = 'checked_out'
            RETURNING id
            """,
            (admin_id, datetime.now(), request_id),
        )
        updated = cur.fetchone()

    if not updated:
        return False, "僅「已借出（checked_out）」狀態的申請單可確認歸還"
    return True, f"申請單 #{request_id} 已確認歸還"


def list_user_borrow_requests(conn, user_id: int) -> list[dict[str, Any]]:
    """查詢目前登入使用者的借用紀錄。"""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT br.*,
                   r.code AS room_code,
                   r.name AS room_name,
                   r.floor AS room_floor,
                   reviewer.name AS reviewer_name
            FROM borrow_requests br
            JOIN rooms r ON r.id = br.room_id
            LEFT JOIN users reviewer ON reviewer.id = br.reviewer_id
            WHERE br.user_id = %s
            ORDER BY br.created_at DESC, br.id DESC
            """,
            (user_id,),
        )
        rows = cur.fetchall()

    return _attach_items_to_requests(conn, rows)


def list_all_borrow_requests(
    conn,
    status_filter: str | None = None,
) -> list[dict[str, Any]]:
    """管理員查詢所有借用紀錄（可依 status 篩選）。"""
    sql = """
        SELECT br.*,
               r.code AS room_code,
               r.name AS room_name,
               r.floor AS room_floor,
               u.name AS user_name,
               u.username AS user_username,
               reviewer.name AS reviewer_name,
               checkout_admin.name AS checked_out_by_name,
               return_admin.name AS returned_by_name
        FROM borrow_requests br
        JOIN rooms r ON r.id = br.room_id
        JOIN users u ON u.id = br.user_id
        LEFT JOIN users reviewer ON reviewer.id = br.reviewer_id
        LEFT JOIN users checkout_admin ON checkout_admin.id = br.checked_out_by
        LEFT JOIN users return_admin ON return_admin.id = br.returned_by
    """
    params: list[Any] = []
    if status_filter and status_filter != "all":
        sql += " WHERE br.status = %s"
        params.append(status_filter)

    sql += """
        ORDER BY
            CASE br.status
                WHEN 'pending' THEN 1
                WHEN 'approved' THEN 2
                WHEN 'checked_out' THEN 3
                ELSE 4
            END,
            br.borrow_date ASC,
            br.start_period ASC,
            br.id DESC
    """

    with conn.cursor() as cur:
        cur.execute(sql, params)
        rows = cur.fetchall()

    return _attach_items_to_requests(conn, rows)