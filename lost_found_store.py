import json
import os
import threading
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

DATA_DIR = Path(__file__).with_name("data")
DATA_DIR.mkdir(exist_ok=True)
STORE_PATH = DATA_DIR / "lost_found.json"

TAIPEI_TIME = timezone(timedelta(hours=8))
_lock = threading.Lock()

VALID_POST_TYPES = {"found", "lost"}
VALID_CATEGORIES = {"electronics", "card", "stationery", "personal", "other"}
VALID_STATUSES = {"open", "claimed", "returned", "closed"}


def _now_iso() -> str:
    return datetime.now(TAIPEI_TIME).isoformat(timespec="seconds")


def _read_all_unlocked() -> list[dict]:
    if not STORE_PATH.exists():
        return []
    try:
        data = json.loads(STORE_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except (OSError, json.JSONDecodeError):
        return []


def _write_all_unlocked(items: list[dict]) -> None:
    tmp_path = STORE_PATH.with_suffix(".json.tmp")
    tmp_path.write_text(
        json.dumps(items, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    os.replace(tmp_path, STORE_PATH)


def list_items(
    *,
    q: str = "",
    post_type: str = "",
    category: str = "",
    status: str = "",
    room_id: Optional[int] = None,
) -> list[dict]:
    with _lock:
        items = _read_all_unlocked()

    q_lower = q.strip().lower()
    result = []
    for item in items:
        if post_type and item.get("post_type") != post_type:
            continue
        if category and item.get("category") != category:
            continue
        if status and item.get("status") != status:
            continue
        if room_id is not None and item.get("room_id") != room_id:
            continue
        if q_lower:
            haystack = " ".join(
                str(item.get(k) or "")
                for k in ("title", "description", "location_text", "room_code", "room_name", "contact_info", "reporter_name")
            ).lower()
            if q_lower not in haystack:
                continue
        result.append(item)

    result.sort(key=lambda x: (x.get("event_date") or "", x.get("id") or 0), reverse=True)
    return result


def get_item(item_id: int) -> Optional[dict]:
    with _lock:
        for item in _read_all_unlocked():
            if item.get("id") == item_id:
                return dict(item)
    return None


def create_item(
    *,
    post_type: str,
    title: str,
    category: str,
    description: str,
    room_id: Optional[int],
    room_code: Optional[str],
    room_name: Optional[str],
    location_text: str,
    event_date: Optional[str],
    contact_info: str,
    image_url: Optional[str],
    reporter_id: int,
    reporter_name: str,
) -> dict:
    if post_type not in VALID_POST_TYPES:
        raise ValueError("無效的通報類型")
    if category not in VALID_CATEGORIES:
        category = "other"

    clean_title = title.strip()
    if not clean_title:
        raise ValueError("物品名稱不可為空")

    final_date = (event_date or "").strip() or date.today().isoformat()

    with _lock:
        items = _read_all_unlocked()
        next_id = max((int(i.get("id") or 0) for i in items), default=0) + 1
        new_item = {
            "id": next_id,
            "post_type": post_type,
            "title": clean_title[:120],
            "category": category,
            "description": description.strip()[:1000],
            "room_id": room_id,
            "room_code": room_code,
            "room_name": room_name,
            "location_text": location_text.strip()[:120],
            "event_date": final_date,
            "contact_info": contact_info.strip()[:150],
            "image_url": image_url,
            "status": "open",
            "reporter_id": reporter_id,
            "reporter_name": reporter_name,
            "claimed_by": None,
            "claimed_by_name": None,
            "claimed_at": None,
            "resolved_by": None,
            "resolved_at": None,
            "created_at": _now_iso(),
        }
        items.append(new_item)
        _write_all_unlocked(items)
        return dict(new_item)


def claim_item(item_id: int, *, user_id: int, user_name: str) -> dict:
    with _lock:
        items = _read_all_unlocked()
        for item in items:
            if item.get("id") == item_id:
                if item.get("status") != "open":
                    raise ValueError("此項目目前已非待認領狀態")
                item["status"] = "claimed"
                item["claimed_by"] = user_id
                item["claimed_by_name"] = user_name
                item["claimed_at"] = _now_iso()
                _write_all_unlocked(items)
                return dict(item)
    raise LookupError("找不到該筆失物招領紀錄")


def update_status(
    item_id: int,
    *,
    new_status: str,
    actor_id: int,
    is_admin: bool,
) -> dict:
    if new_status not in VALID_STATUSES:
        raise ValueError("無效的狀態")

    with _lock:
        items = _read_all_unlocked()
        for item in items:
            if item.get("id") == item_id:
                if not is_admin and item.get("reporter_id") != actor_id:
                    raise PermissionError("僅原通報人或管理員可更新狀態")
                item["status"] = new_status
                if new_status == "open":
                    item["claimed_by"] = None
                    item["claimed_by_name"] = None
                    item["claimed_at"] = None
                    item["resolved_by"] = None
                    item["resolved_at"] = None
                elif new_status in {"returned", "closed"}:
                    item["resolved_by"] = actor_id
                    item["resolved_at"] = _now_iso()
                _write_all_unlocked(items)
                return dict(item)
    raise LookupError("找不到該筆失物招領紀錄")
