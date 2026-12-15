from contextlib import contextmanager
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from psycopg.errors import InsufficientPrivilege, UndefinedTable
from pydantic import BaseModel, Field, field_validator

from db import get_db
from routes.admin import require_admin
from routes.auth import require_approved_user
from routes.room_occupancy import ensure_no_borrow_conflict

router = APIRouter(prefix="/api/scheduling", tags=["Scheduling"])


def check_scheduling_role(user):
    if user["role"] not in {"teacher", "admin"}:
        raise HTTPException(status_code=403, detail="只有教師和管理員可以使用志願排課")
    return user


def require_scheduler(request: Request):
    return check_scheduling_role(require_approved_user(request))


@contextmanager
def scheduling_cursor(*, lock_borrows=False):
    try:
        with get_db() as conn, conn.cursor() as cursor:
            if lock_borrows:
                # 與借用申請及核准序列化，避免雙方同時通過時段檢查。
                cursor.execute("LOCK TABLE borrow_requests IN SHARE ROW EXCLUSIVE MODE")
            yield cursor
    except (UndefinedTable, InsufficientPrivilege) as exc:
        raise HTTPException(status_code=503, detail="排課資料庫尚未完成設定") from exc


class CourseTime(BaseModel):
    day: Literal["Mon", "Tue", "Wed", "Thu", "Fri"]
    period_no: int = Field(gt=0)


class CourseDetails(CourseTime):
    name: str = Field(min_length=1, max_length=100)
    room_id: int = Field(gt=0)
    teacher_id: int | None = Field(default=None, gt=0)

    @field_validator("name", mode="before")
    @classmethod
    def trim_name(cls, value):
        return value.strip() if isinstance(value, str) else value


def validate_period(cur, period_no):
    cur.execute("SELECT 1 FROM periods WHERE period_no = %s AND NOT is_break", (period_no,))
    if cur.fetchone() is None:
        raise HTTPException(status_code=422, detail="請選擇有效的上課節次")


def resolve_teacher(cur, user, requested_id):
    if user["role"] != "admin":
        if requested_id is not None and requested_id != user["id"]:
            raise HTTPException(status_code=403, detail="教師只能為自己的帳號排課")
        return user["id"]
    cur.execute(
        "SELECT id FROM users WHERE id = %s AND role = 'teacher' AND status = 'approved'",
        (requested_id,),
    )
    if cur.fetchone() is None:
        raise HTTPException(status_code=422, detail="請選擇已核准的教師帳號")
    return requested_id


def course_values(cur, data, user):
    teacher_id = resolve_teacher(cur, user, data.teacher_id)
    validate_period(cur, data.period_no)
    cur.execute("SELECT 1 FROM rooms WHERE id = %s", (data.room_id,))
    if cur.fetchone() is None:
        raise HTTPException(status_code=422, detail="請選擇有效的教室")
    return data.name, teacher_id, data.room_id, data.day, data.period_no


def result_id(cur):
    row = cur.fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="查無可操作的課程")
    return row


def editable_room(cur, course_id, user):
    cur.execute("""
        SELECT room_id FROM course_schedules
        WHERE id = %s AND (%s OR teacher_id = %s)
        FOR UPDATE
    """, (course_id, user["role"] == "admin", user["id"]))
    return result_id(cur)["room_id"]


@router.get("")
def schedule_data(user=Depends(require_scheduler)):
    with scheduling_cursor() as cur:
        cur.execute("""
            SELECT c.id, c.name, c.teacher_id, u.name AS teacher, c.room_id,
                   r.code AS room, r.floor, c.day, c.period_no
            FROM course_schedules AS c
            JOIN users AS u ON c.teacher_id = u.id
            JOIN rooms AS r ON c.room_id = r.id
            ORDER BY c.id
        """)
        courses = cur.fetchall()
        cur.execute("SELECT id, code, name, floor FROM rooms ORDER BY floor, code")
        rooms = cur.fetchall()
        cur.execute("""
            SELECT period_no, LEFT(start_time::text, 5) || '-' ||
                   LEFT(end_time::text, 5) AS label
            FROM periods WHERE NOT is_break ORDER BY period_no
        """)
        periods = cur.fetchall()
        teachers = []
        if user["role"] == "admin":
            cur.execute("""
                SELECT id, name, username FROM users
                WHERE role = 'teacher' AND status = 'approved' ORDER BY name, id
            """)
            teachers = cur.fetchall()
    return {"courses": courses, "rooms": rooms, "periods": periods, "teachers": teachers}


@router.post("/courses", status_code=201)
def create_course(data: CourseDetails, user=Depends(require_scheduler)):
    with scheduling_cursor(lock_borrows=True) as cur:
        values = course_values(cur, data, user)
        ensure_no_borrow_conflict(cur, data.room_id, data.day, data.period_no)
        cur.execute("""
            INSERT INTO course_schedules (name, teacher_id, room_id, day, period_no)
            VALUES (%s, %s, %s, %s, %s) RETURNING id
        """, values)
        return result_id(cur)


@router.put("/courses/{course_id}")
def update_course(course_id: int, data: CourseDetails, user=Depends(require_scheduler)):
    with scheduling_cursor(lock_borrows=True) as cur:
        editable_room(cur, course_id, user)
        values = course_values(cur, data, user)
        ensure_no_borrow_conflict(cur, data.room_id, data.day, data.period_no)
        cur.execute("""
            UPDATE course_schedules
            SET name = %s, teacher_id = %s, room_id = %s, day = %s, period_no = %s
            WHERE id = %s RETURNING id
        """, (*values, course_id))
        return result_id(cur)


@router.patch("/courses/{course_id}/time")
def move_course(course_id: int, data: CourseTime, admin=Depends(require_admin)):
    with scheduling_cursor(lock_borrows=True) as cur:
        room_id = editable_room(cur, course_id, admin)
        validate_period(cur, data.period_no)
        ensure_no_borrow_conflict(cur, room_id, data.day, data.period_no)
        cur.execute("""
            UPDATE course_schedules SET day = %s, period_no = %s WHERE id = %s RETURNING id
        """, (data.day, data.period_no, course_id))
        return result_id(cur)


@router.delete("/courses/{course_id}")
def delete_course(course_id: int, user=Depends(require_scheduler)):
    with scheduling_cursor() as cur:
        cur.execute("""
            DELETE FROM course_schedules
            WHERE id = %s AND (%s OR teacher_id = %s) RETURNING id
        """, (course_id, user["role"] == "admin", user["id"]))
        return result_id(cur)
