from contextlib import contextmanager
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from psycopg.errors import InsufficientPrivilege, UndefinedColumn, UndefinedTable, UniqueViolation
from pydantic import BaseModel, Field, field_validator

from db import get_db
from routes.admin import require_admin
from routes.auth import require_approved_user
from routes.room_occupancy import TAIPEI_TIME, ensure_no_borrow_conflict, ensure_no_official_conflict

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
    except (UndefinedTable, UndefinedColumn, InsufficientPrivilege) as exc:
        raise HTTPException(status_code=503, detail="排課資料庫尚未完成設定") from exc


class CourseTime(BaseModel):
    day: Literal["Mon", "Tue", "Wed", "Thu", "Fri"]
    period_no: int = Field(gt=0)


class CourseDetails(CourseTime):
    name: str = Field(min_length=1, max_length=100)
    room_id: int = Field(gt=0)
    teacher_id: int | None = Field(default=None, gt=0)
    instructor_id: int | None = Field(default=None, gt=0)
    end_period_no: int | None = Field(default=None, gt=0)

    @field_validator("name", mode="before")
    @classmethod
    def trim_name(cls, value):
        return value.strip() if isinstance(value, str) else value


def teaching_periods(cur):
    cur.execute("SELECT period_no FROM periods WHERE NOT is_break ORDER BY period_no")
    return [row["period_no"] for row in cur.fetchall()]


def validate_course_range(cur, start, end):
    if start > end:
        raise HTTPException(status_code=422, detail="開始節次不能大於結束節次")
    periods = teaching_periods(cur)
    if start not in periods or end not in periods:
        raise HTTPException(status_code=422, detail="請選擇有效的上課節次")


def resolve_teacher(cur, user, data, original=None):
    if user["role"] != "admin":
        if data.instructor_id is not None or data.teacher_id not in (None, user["id"]):
            raise HTTPException(status_code=403, detail="教師只能為自己的帳號排課")
        if original and original["instructor_id"]:
            return None, original["instructor_id"]
        return user["id"], None
    if data.instructor_id is not None:
        cur.execute("SELECT 1 FROM course_instructors WHERE id = %s", (data.instructor_id,))
        if data.teacher_id is not None or cur.fetchone() is None:
            raise HTTPException(status_code=422, detail="請選擇授課教師")
        return None, data.instructor_id
    cur.execute(
        "SELECT id FROM users WHERE id = %s AND role = 'teacher' AND status = 'approved'",
        (data.teacher_id,),
    )
    if cur.fetchone() is None:
        raise HTTPException(status_code=422, detail="請選擇已核准的教師帳號")
    return data.teacher_id, None


def course_values(cur, data, user, original=None):
    teacher_id, instructor_id = resolve_teacher(cur, user, data, original)
    end = data.end_period_no or data.period_no
    validate_course_range(cur, data.period_no, end)
    cur.execute("SELECT 1 FROM rooms WHERE id = %s", (data.room_id,))
    if cur.fetchone() is None:
        raise HTTPException(status_code=422, detail="請選擇有效的教室")
    return data.name, teacher_id, instructor_id, data.room_id, data.day, data.period_no, end


def result_id(cur):
    row = cur.fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="查無可操作的課程")
    return row


def editable_course(cur, course_id, user):
    cur.execute("""
        SELECT room_id, period_no, COALESCE(end_period_no, period_no) AS end_period_no,
               instructor_id, starts_on, ends_on
        FROM course_schedules AS cs
        WHERE id = %s AND (%s OR teacher_id = %s OR instructor_id IN (
            SELECT id FROM course_instructors WHERE user_id = %s
        ))
        FOR UPDATE
    """, (course_id, user["role"] == "admin", user["id"], user["id"]))
    return result_id(cur)


def validate_occupancy(cur, room_id, day, start, end, *, course_id=None, original=None):
    starts_on = original["starts_on"] if original else None
    ends_on = original["ends_on"] if original else None
    ensure_no_borrow_conflict(cur, room_id, day, start, end, starts_on=starts_on, ends_on=ends_on)
    ensure_no_official_conflict(cur, room_id, day, start, end, course_id=course_id,
                                starts_on=starts_on or datetime.now(TAIPEI_TIME).date(), ends_on=ends_on)


@router.get("")
def schedule_data(user=Depends(require_scheduler)):
    with scheduling_cursor() as cur:
        cur.execute("""
            SELECT c.id, c.name, c.name_en, c.instructor_id, c.source_code,
                   COALESCE(c.teacher_id, i.user_id) AS teacher_id,
                   COALESCE(i.name, u.name) AS teacher, c.room_id, r.code AS room, r.floor,
                   c.day, c.period_no, COALESCE(c.end_period_no, c.period_no) AS end_period_no
            FROM course_schedules AS c
            LEFT JOIN course_instructors AS i ON c.instructor_id = i.id
            LEFT JOIN users AS u ON c.teacher_id = u.id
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
        instructors = []
        if user["role"] == "admin":
            cur.execute("""
                SELECT id, name, username FROM users
                WHERE role = 'teacher' AND status = 'approved' ORDER BY name, id
            """)
            teachers = cur.fetchall()
            cur.execute("SELECT id, name, user_id FROM course_instructors ORDER BY name, id")
            instructors = cur.fetchall()
    return {
        "courses": courses, "rooms": rooms, "periods": periods, "teachers": teachers,
        "instructors": instructors,
    }


@router.post("/courses", status_code=201)
def create_course(data: CourseDetails, user=Depends(require_scheduler)):
    with scheduling_cursor(lock_borrows=True) as cur:
        values = course_values(cur, data, user)
        end = data.end_period_no or data.period_no
        validate_occupancy(cur, data.room_id, data.day, data.period_no, end)
        cur.execute("""
            INSERT INTO course_schedules (name, teacher_id, instructor_id, room_id, day, period_no, end_period_no)
            VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id
        """, values)
        return result_id(cur)


@router.put("/courses/{course_id}")
def update_course(course_id: int, data: CourseDetails, user=Depends(require_scheduler)):
    with scheduling_cursor(lock_borrows=True) as cur:
        original = editable_course(cur, course_id, user)
        end = data.end_period_no
        if end is None:
            # Older clients omit the end. Preserve it when editing the same start.
            end = original["end_period_no"] if original["period_no"] == data.period_no else data.period_no
        data = data.model_copy(update={"end_period_no": end})
        values = course_values(cur, data, user, original)
        validate_occupancy(cur, data.room_id, data.day, data.period_no, end, course_id=course_id, original=original)
        cur.execute("""
            UPDATE course_schedules
            SET name_en = CASE WHEN name = %s THEN name_en END,
                name = %s, teacher_id = %s, instructor_id = %s, room_id = %s, day = %s,
                period_no = %s, end_period_no = %s
            WHERE id = %s RETURNING id
        """, (data.name, *values, course_id))
        return result_id(cur)


@router.patch("/courses/{course_id}/time")
def move_course(course_id: int, data: CourseTime, admin=Depends(require_admin)):
    with scheduling_cursor(lock_borrows=True) as cur:
        original = editable_course(cur, course_id, admin)
        periods = teaching_periods(cur)
        if data.period_no not in periods:
            raise HTTPException(status_code=422, detail="請選擇有效的上課節次")
        duration = sum(original["period_no"] <= period <= original["end_period_no"] for period in periods)
        end_index = periods.index(data.period_no) + duration - 1
        if not duration or end_index >= len(periods):
            raise HTTPException(status_code=422, detail="新時段放不下這堂課的所有節次")
        end = periods[end_index]
        validate_occupancy(cur, original["room_id"], data.day, data.period_no, end, course_id=course_id, original=original)
        cur.execute("""
            UPDATE course_schedules SET day = %s, period_no = %s, end_period_no = %s
            WHERE id = %s RETURNING id
        """, (data.day, data.period_no, end, course_id))
        return result_id(cur)


@router.delete("/courses/{course_id}")
def delete_course(course_id: int, user=Depends(require_scheduler)):
    with scheduling_cursor(lock_borrows=True) as cur:
        editable_course(cur, course_id, user)
        cur.execute("DELETE FROM course_schedules WHERE id = %s RETURNING id", (course_id,))
        return result_id(cur)


class InstructorAccount(BaseModel):
    user_id: int | None = Field(gt=0)


@router.put("/instructors/{instructor_id}/account")
def link_instructor(instructor_id: int, data: InstructorAccount, admin=Depends(require_admin)):
    try:
        with scheduling_cursor(lock_borrows=True) as cur:
            if data.user_id is not None:
                cur.execute("SELECT 1 FROM users WHERE id = %s AND role = 'teacher' AND status = 'approved'", (data.user_id,))
                if cur.fetchone() is None:
                    raise HTTPException(status_code=422, detail="請選擇已核准的教師帳號")
            cur.execute("UPDATE course_instructors SET user_id = %s WHERE id = %s RETURNING id", (data.user_id, instructor_id))
            instructor = cur.fetchone()
            if instructor is None:
                raise HTTPException(status_code=404, detail="找不到授課教師")
            return instructor
    except UniqueViolation as exc:
        raise HTTPException(status_code=409, detail="此帳號已綁定其他授課教師") from exc
