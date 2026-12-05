"""
時段衝突檢查（模組二、模組三共用）


衝突判定核心公式：
    兩區間 [a_start, a_end] 與 [b_start, b_end] 重疊
    ⟺ NOT (a_end < b_start OR b_end < a_start)
    ⟺ a_start <= b_end AND b_start <= a_end
"""

from datetime import date


def _table_exists(conn, table_name: str) -> bool:
    """檢查資料表是否存在。"""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT EXISTS (
                SELECT 1 FROM information_schema.tables
                WHERE table_schema = 'public' AND table_name = %s
            ) AS ok
            """,
            (table_name,),
        )
        return cur.fetchone()["ok"]


def find_borrow_conflicts(
    conn,
    room_id: int,
    target_date: date,
    start_period: int,
    end_period: int,
    exclude_request_id: int | None = None,
) -> list[dict]:
    """
    查該教室在該日期、該節次區間內，是否已有核准/借出的借用單。
    """
    sql = """
        SELECT br.id, br.user_id, br.start_period, br.end_period,
               br.status, u.name AS user_name
        FROM borrow_requests br
        JOIN users u ON u.id = br.user_id
        WHERE br.room_id = %s
          AND br.borrow_date = %s
          AND br.status IN ('approved', 'checked_out')
          AND NOT (br.end_period < %s OR %s < br.start_period)
    """
    params = [room_id, target_date, start_period, end_period]

    if exclude_request_id is not None:
        sql += " AND br.id <> %s"
        params.append(exclude_request_id)

    with conn.cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchall()


def find_course_conflicts(
    conn,
    room_id: int,
    target_date: date,
    start_period: int,
    end_period: int,
) -> list[dict]:
    """
    查該教室在該日期（換算成星期幾）、該節次區間內是否已有排課。
    """
    if not (
        _table_exists(conn, "courses")
        and _table_exists(conn, "course_schedules")
    ):
        return []

    weekday = target_date.isoweekday()

    sql = """
        SELECT cs.id AS schedule_id,
               cs.start_period, cs.end_period,
               c.id AS course_id,
               c.name AS course_name,
               u.name AS teacher_name
        FROM course_schedules cs
        JOIN courses c ON c.id = cs.course_id
        LEFT JOIN users u ON u.id = c.teacher_id
        WHERE cs.room_id = %s
          AND cs.weekday = %s
          AND cs.semester_id = (
              SELECT id FROM semesters WHERE is_current LIMIT 1
          )
          AND NOT (cs.end_period < %s OR %s < cs.start_period)
    """
    with conn.cursor() as cur:
        cur.execute(sql, (room_id, weekday, start_period, end_period))
        return cur.fetchall()


def check_all_conflicts(
    conn,
    room_id: int,
    target_date: date,
    start_period: int,
    end_period: int,
    exclude_request_id: int | None = None,
) -> list[dict]:
    """
    回傳格式：
        [
            {"source": "borrow", "detail": {...}},
            {"source": "course", "detail": {...}},
        ]
    """
    conflicts: list[dict] = []

    for row in find_borrow_conflicts(
        conn, room_id, target_date, start_period, end_period, exclude_request_id
    ):
        conflicts.append({"source": "borrow", "detail": row})

    for row in find_course_conflicts(
        conn, room_id, target_date, start_period, end_period
    ):
        conflicts.append({"source": "course", "detail": row})

    return conflicts