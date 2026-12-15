from datetime import datetime, timedelta, timezone

from fastapi import HTTPException


WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
TAIPEI_TIME = timezone(timedelta(hours=8))


def ensure_no_course_conflict(cur, room_id, borrow_date, start_period, end_period):
    cur.execute("""
        SELECT 1 FROM course_schedules
        WHERE room_id = %s AND day = %s AND period_no BETWEEN %s AND %s
        LIMIT 1
    """, (room_id, WEEKDAYS[borrow_date.weekday()], start_period, end_period))
    if cur.fetchone() is not None:
        raise HTTPException(status_code=409, detail="此教室的借用時段已有排課")


def ensure_no_borrow_conflict(cur, room_id, weekday, period_no):
    today = datetime.now(TAIPEI_TIME).date()
    cur.execute("""
        SELECT 1 FROM borrow_requests
        WHERE room_id = %s AND borrow_date >= %s
          AND EXTRACT(ISODOW FROM borrow_date) = %s
          AND %s BETWEEN start_period AND end_period
          AND status IN ('approved', 'checked_out')
        LIMIT 1
    """, (room_id, today, WEEKDAYS.index(weekday) + 1, period_no))
    if cur.fetchone() is not None:
        raise HTTPException(status_code=409, detail="此教室的排課時段與已確認的借用重疊")


def course_slots(cur, start_date, end_date, room_id=None):
    cur.execute("""
        SELECT DISTINCT cs.room_id, slot.day::date AS borrow_date, cs.period_no
        FROM generate_series(%s::timestamp, %s::timestamp, INTERVAL '1 day') AS slot(day)
        JOIN course_schedules AS cs ON cs.day = (%s::text[])[EXTRACT(ISODOW FROM slot.day)::integer]
        WHERE (%s::integer IS NULL OR cs.room_id = %s)
        ORDER BY borrow_date, cs.room_id, cs.period_no
    """, (start_date, end_date, list(WEEKDAYS), room_id, room_id))
    return cur.fetchall()
