import uuid
from pathlib import Path
from typing import Literal, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from db import get_db
from lost_found_store import claim_item, create_item, list_items, update_status
from routes.auth import require_approved_user
from ui import templates

router = APIRouter(tags=["Lost and Found"])

UPLOAD_DIR = Path("static/uploads/lost_found")
ALLOWED_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
MAX_IMAGE_BYTES = 5 * 1024 * 1024


class StatusPayload(BaseModel):
    status: Literal["open", "returned", "closed"]


def _fetch_rooms() -> list[dict]:
    try:
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT id, code, name, floor FROM rooms ORDER BY floor, code")
                return list(cur.fetchall())
    except Exception:
        return []


def _find_room(room_id: int) -> Optional[dict]:
    try:
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT id, code, name FROM rooms WHERE id = %s", (room_id,))
                return cur.fetchone()
    except Exception:
        return None


@router.get("/lost-found-page", response_class=HTMLResponse, include_in_schema=False)
def lost_found_page(request: Request):
    user = request.session.get("user")
    return templates.TemplateResponse(
        request=request,
        name="lost_found.html",
        context={
            "rooms": _fetch_rooms(),
            "current_user": user,
            "is_admin": bool(user and user.get("role") == "admin"),
        },
    )


@router.get("/lost-found/")
def get_lost_found_items(
    q: str = "",
    post_type: str = "",
    category: str = "",
    status: str = "",
    room_id: Optional[int] = None,
):
    items = list_items(
        q=q,
        post_type=post_type,
        category=category,
        status=status,
        room_id=room_id,
    )
    return {"count": len(items), "items": items}


@router.post("/lost-found/")
async def create_lost_found_item(
    post_type: Literal["found", "lost"] = Form("found"),
    title: str = Form(...),
    category: str = Form("other"),
    description: str = Form(""),
    room_id: Optional[str] = Form(None),
    location_text: str = Form(""),
    event_date: Optional[str] = Form(None),
    contact_info: str = Form(""),
    image: Optional[UploadFile] = File(None),
    user=Depends(require_approved_user),
):
    parsed_room_id: Optional[int] = None
    room_code: Optional[str] = None
    room_name: Optional[str] = None

    if room_id and room_id.strip():
        try:
            parsed_room_id = int(room_id.strip())
        except ValueError:
            raise HTTPException(status_code=400, detail="無效的教室編號")
        room = _find_room(parsed_room_id)
        if not room:
            raise HTTPException(status_code=404, detail="找不到指定的教室")
        room_code = room["code"]
        room_name = room["name"]

    image_url: Optional[str] = None
    if image and image.filename:
        ext = Path(image.filename).suffix.lower()
        if ext not in ALLOWED_IMAGE_EXTS:
            raise HTTPException(status_code=400, detail="僅支援 JPG、PNG 或 WebP 圖片格式")
        content = await image.read()
        if len(content) > MAX_IMAGE_BYTES:
            raise HTTPException(status_code=400, detail="圖片大小不可超過 5 MB")
        UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        filename = f"{uuid.uuid4().hex}{ext}"
        (UPLOAD_DIR / filename).write_bytes(content)
        image_url = f"/static/uploads/lost_found/{filename}"

    try:
        item = create_item(
            post_type=post_type,
            title=title,
            category=category,
            description=description,
            room_id=parsed_room_id,
            room_code=room_code,
            room_name=room_name,
            location_text=location_text,
            event_date=event_date,
            contact_info=contact_info,
            image_url=image_url,
            reporter_id=user["id"],
            reporter_name=user["name"],
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    return {"message": "已成功發布失物招領通報", "item": item}


@router.post("/lost-found/{item_id}/claim")
def claim_lost_found_item(item_id: int, user=Depends(require_approved_user)):
    try:
        item = claim_item(item_id, user_id=user["id"], user_name=user["name"])
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"message": "已送出認領申請，請依聯絡資訊領取", "item": item}


@router.post("/lost-found/{item_id}/status")
def update_lost_found_status(
    item_id: int,
    payload: StatusPayload,
    user=Depends(require_approved_user),
):
    try:
        item = update_status(
            item_id,
            new_status=payload.status,
            actor_id=user["id"],
            is_admin=(user.get("role") == "admin"),
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"message": "狀態已更新", "item": item}
