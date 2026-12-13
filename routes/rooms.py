import re

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from psycopg.errors import UniqueViolation

from db import get_db
from routes.admin import require_admin


router = APIRouter(
    prefix="/rooms",
    tags=["Rooms"]
)


def equipment_items(value: str | None) -> set[str]:
    return {item.strip() for item in re.split(r"[、，,；;\n]+", value or "") if item.strip()}

# 空間新增資料格式
class RoomCreate(BaseModel):
    code: str = Field(min_length=1)
    name: str = Field(min_length=1)
    floor: str = Field(min_length=1)
    capacity: int = Field(gt=0)
    equipment: str | None = None
    description: str | None = None
    image_url: str | None = None
    panorama_url: str | None = None
    map_x: float | None = Field(default=None, ge=0, le=100)
    map_y: float | None = Field(default=None, ge=0, le=100)

    @field_validator("code", "name", "floor")
    @classmethod
    def validate_text(cls, value: str):
        value = value.strip()

        if not value:
            raise ValueError("欄位不得為空白")

        return value

# 空間座標更新格式
class RoomPosition(BaseModel):
    map_x: float = Field(ge=0, le=100)
    map_y: float = Field(ge=0, le=100)

# 1. 查詢所有空間
@router.get("/")
def get_rooms(
    q: str = Query(default=None, description="空間名稱或編號"),
    floor: str = Query(default=None, description="樓層"),
    min_capacity: int = Query(default=None, ge=0),
    max_capacity: int = Query(default=None, ge=0),
    equipment: str = Query(default=None, description="設備"),
    equipment_item: list[str] | None = Query(default=None, description="必須具備的設備項目"),
):
    if min_capacity is not None and max_capacity is not None:
        if min_capacity > max_capacity:
            raise HTTPException(
                status_code=400,
                detail="最低容量不得大於最高容量"
            )
        
    sql = """
        SELECT *
        FROM rooms
        WHERE 1=1
    """
    params = []

    if q:
        sql += " AND (name ILIKE %s OR code ILIKE %s)"
        keyword = f"%{q}%"
        params.extend([keyword, keyword])

    if floor:
        sql += " AND floor = %s"
        params.append(floor)

    if min_capacity is not None:
        sql += " AND capacity >= %s"
        params.append(min_capacity)

    if max_capacity is not None:
        sql += " AND capacity <= %s"
        params.append(max_capacity)

    if equipment:
        sql += " AND equipment ILIKE %s"
        params.append(f"%{equipment}%")

    sql += " ORDER BY floor, code"

    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            rooms = cur.fetchall()

    required = {item.strip() for item in equipment_item or [] if item.strip()}
    if required:
        rooms = [room for room in rooms if required <= equipment_items(room["equipment"])]

    return {
        "count": len(rooms),
        "rooms": rooms
    }


@router.get("/equipment-options")
def get_equipment_options():
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT DISTINCT equipment FROM rooms WHERE equipment IS NOT NULL")
            options = {item for row in cur.fetchall() for item in equipment_items(row["equipment"])}
    return {"items": sorted(options)}


# 2. 查詢單一空間
@router.get("/{room_id}")
def get_room(room_id: int):
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT * FROM rooms WHERE id = %s",
                (room_id,)
            )
            room = cur.fetchone()

    if not room:
        raise HTTPException(
            status_code=404,
            detail="找不到此空間"
        )

    return room

# 3. 新增空間（管理員）
@router.post("/")
def create_room(
    room: RoomCreate,
    admin=Depends(require_admin)
):
    try:
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO rooms (
                        code,
                        name,
                        floor,
                        capacity,
                        equipment,
                        description,
                        image_url,
                        panorama_url,
                        map_x,
                        map_y
                    )
                    VALUES (
                        %(code)s,
                        %(name)s,
                        %(floor)s,
                        %(capacity)s,
                        %(equipment)s,
                        %(description)s,
                        %(image_url)s,
                        %(panorama_url)s,
                        %(map_x)s,
                        %(map_y)s
                    )
                    RETURNING *
                    """,
                    room.model_dump()
                )

                new_room = cur.fetchone()

    except UniqueViolation:
        raise HTTPException(
            status_code=409,
            detail="此空間編號已存在"
        )

    return {
        "message": "空間新增成功",
        "room": new_room
    }

# 4. 修改空間（管理員）
@router.put("/{room_id}")
def update_room(
    room_id: int,
    room: RoomCreate,
    admin=Depends(require_admin)
):
    try:
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE rooms
                    SET
                        code = %(code)s,
                        name = %(name)s,
                        floor = %(floor)s,
                        capacity = %(capacity)s,
                        equipment = %(equipment)s,
                        description = %(description)s,
                        image_url = %(image_url)s,
                        panorama_url = %(panorama_url)s,
                        map_x = %(map_x)s,
                        map_y = %(map_y)s
                    WHERE id = %(id)s
                    RETURNING *
                    """,
                    {**room.model_dump(), "id": room_id}
                )

                updated_room = cur.fetchone()

    except UniqueViolation:
        raise HTTPException(
            status_code=409,
            detail="此空間編號已存在"
        )

    if not updated_room:
        raise HTTPException(
            status_code=404,
            detail="找不到此空間"
        )

    return {
        "message": "空間修改成功",
        "room": updated_room
    }

# 5. 刪除空間（管理員）
@router.delete("/{room_id}")
def delete_room(
    room_id: int,
    admin=Depends(require_admin)
):
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                DELETE FROM rooms
                WHERE id = %s
                RETURNING *
                """,
                (room_id,)
            )

            deleted_room = cur.fetchone()

    if not deleted_room:
        raise HTTPException(
            status_code=404,
            detail="找不到此空間"
        )

    return {
        "message": "空間刪除成功",
        "room": deleted_room
    }

# 6. 更新空間位置座標（管理員）
@router.patch("/{room_id}/position")
def update_room_position(
    room_id: int,
    position: RoomPosition,
    admin=Depends(require_admin)
):
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE rooms
                SET
                    map_x = %s,
                    map_y = %s
                WHERE id = %s
                RETURNING *
                """,
                (
                    position.map_x,
                    position.map_y,
                    room_id
                )
            )

            updated_room = cur.fetchone()

    if not updated_room:
        raise HTTPException(
            status_code=404,
            detail="找不到此空間"
        )

    return {
        "message": "空間位置更新成功",
        "room": updated_room
    }
