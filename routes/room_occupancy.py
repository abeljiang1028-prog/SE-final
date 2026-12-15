from datetime import datetime, timedelta, timezone

from fastapi import HTTPException

TAIPEI_TIME = timezone(timedelta(hours=8))
WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


def ensure_no_course_conflict(cur, room_id, borrow_date, start_period, end_period):
    cur.execute("""
        SELECT 1 FROM course_schedules AS cs
        WHERE room_id = %s AND day = %s AND period_no <= %s
          AND COALESCE(end_period_no, period_no) >= %s
          AND %s BETWEEN COALESCE(starts_on, '-infinity'::date) AND COALESCE(ends_on, 'infinity'::date)
        LIMIT 1
    """, (room_id, WEEKDAYS[borrow_date.weekday()], end_period, start_period, borrow_date))
    if cur.fetchone() is not None:
        raise HTTPException(status_code=409, detail="此教室的借用時段已有排課")


def ensure_no_borrow_conflict(cur, room_id, weekday, start_period, end_period, *, starts_on=None, ends_on=None):
    today = datetime.now(TAIPEI_TIME).date()
    cur.execute("""
        SELECT 1 FROM borrow_requests
        WHERE room_id = %s AND borrow_date >= %s
          AND borrow_date <= COALESCE(%s::date, 'infinity'::date)
          AND EXTRACT(ISODOW FROM borrow_date) = %s
          AND start_period <= %s AND end_period >= %s
          AND status IN ('approved', 'checked_out')
        LIMIT 1
    """, (room_id, max(today, starts_on) if starts_on else today, ends_on,
          WEEKDAYS.index(weekday) + 1, end_period, start_period))
    if cur.fetchone() is not None:
        raise HTTPException(status_code=409, detail="此教室的排課時段與已確認的借用重疊")


def ensure_no_official_conflict(cur, room_id, day, start, end, *, course_id=None, starts_on=None, ends_on=None):
    cur.execute("""
        SELECT 1 FROM course_schedules
        WHERE source_code IS NOT NULL AND room_id = %s AND day = %s
          AND id IS DISTINCT FROM %s AND period_no <= %s AND end_period_no >= %s
          AND ends_on >= COALESCE(%s::date, '-infinity'::date)
          AND starts_on <= COALESCE(%s::date, 'infinity'::date)
        LIMIT 1
    """, (room_id, day, course_id, end, start, starts_on, ends_on))
    if cur.fetchone() is not None:
        raise HTTPException(status_code=409, detail="此教室的時段已有資管系課程")


def course_slots(cur, start_date, end_date, room_id=None):
    cur.execute("""
        SELECT cs.room_id, slot.day::date AS borrow_date, cs.period_no,
               COALESCE(cs.end_period_no, cs.period_no) AS end_period,
               cs.name, cs.name_en, COALESCE(i.name, u.name) AS teacher
        FROM generate_series(%s::timestamp, %s::timestamp, INTERVAL '1 day') AS slot(day)
        JOIN course_schedules AS cs ON cs.day = (%s::text[])[EXTRACT(ISODOW FROM slot.day)::integer]
        LEFT JOIN course_instructors AS i ON i.id = cs.instructor_id
        LEFT JOIN users AS u ON u.id = cs.teacher_id
        WHERE (%s::integer IS NULL OR cs.room_id = %s)
          AND slot.day::date BETWEEN COALESCE(cs.starts_on, '-infinity'::date) AND COALESCE(cs.ends_on, 'infinity'::date)
        ORDER BY borrow_date, cs.room_id, cs.period_no, cs.id
    """, (start_date, end_date, list(WEEKDAYS), room_id, room_id))
    return cur.fetchall()
