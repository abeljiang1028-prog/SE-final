# announcements_store.py
import json
import threading
from datetime import date, datetime
from pathlib import Path
from typing import Optional

DATA_DIR = Path(__file__).with_name("data")
DATA_DIR.mkdir(exist_ok=True)
STORE_PATH = DATA_DIR / "announcements.json"

# 只保護單一 process 的併發；若未來 uvicorn 用多 worker，需改用檔案鎖
_lock = threading.Lock()


# 初始 seed（跟你 schema.sql 裡的 4 筆一致；只會在 JSON 不存在時寫入一次）
_SEED = [
    {
        "id": 1,
        "category": "booking",
        "badge_text": "節次表",
        "badge_style": "warning",
        "title": "【重要】管理學院第 1 至第 13 節上課與借用時間對照表 (含午休開放說明)",
        "content": "每日 08:10 起至 21:20 共 13 節；第 5 節 (12:10–13:00) 為午休時間，系統仍開放教室借用。點擊後檢視完整節次表。",
        "link_url": None,
        "open_periods_modal": True,
        "is_pinned": True,
        "published_on": "2026-12-01",
        "created_by": None,
        "created_at": "2026-12-01T00:00:00",
    },
    {
        "id": 2,
        "category": "booking",
        "badge_text": "審核機制",
        "badge_style": "info",
        "title": "同教室同時段「雙申請單並存送審」與自動退件規則說明",
        "content": "同一教室與時段允許最多 2 張申請單同時送審；當管理員核准其中一張申請單時，系統將自動退件其餘重疊時段之申請單。點擊前往借用系統。",
        "link_url": "/borrows-page",
        "open_periods_modal": False,
        "is_pinned": True,
        "published_on": "2026-12-01",
        "created_by": None,
        "created_at": "2026-12-01T00:00:00",
    },
    {
        "id": 3,
        "category": "booking",
        "badge_text": "物品領還",
        "badge_style": "success",
        "title": "教室鑰匙、投影筆、筆記型電腦領用與歸還標準流程",
        "content": "預約核准後，請於借用時段前至管理學院系辦領取鑰匙與設備，由管理員於系統註記「已借出」；使用完畢後須歸還並經管理員確認歸還。",
        "link_url": "/borrows-page",
        "open_periods_modal": False,
        "is_pinned": False,
        "published_on": "2026-12-01",
        "created_by": None,
        "created_at": "2026-12-01T00:00:00",
    },
    {
        "id": 4,
        "category": "scheduling",
        "badge_text": "排課系統",
        "badge_style": "primary",
        "title": "115 學年度第 2 學期教師志願排課系統開放登記通知",
        "content": "教師可登記每週排課志願，管理員可查閱與調整共同課表。",
        "link_url": "/scheduling-page",
        "open_periods_modal": False,
        "is_pinned": False,
        "published_on": "2026-11-28",
        "created_by": None,
        "created_at": "2026-11-28T00:00:00",
    },
]


def ensure_initialized() -> None:
    """檔案不存在時寫入 seed；已存在就完全不動它。"""
    if STORE_PATH.exists():
        return
    _save(_SEED)


def _load() -> list[dict]:
    if not STORE_PATH.exists():
        return []
    try:
        return json.loads(STORE_PATH.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        # 檔案壞了就當作空，避免整個首頁 500
        return []


def _save(items: list[dict]) -> None:
    """原子寫入：先寫 tmp 再 rename，避免半寫入損壞。"""
    tmp = STORE_PATH.with_suffix(".json.tmp")
    tmp.write_text(
        json.dumps(items, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    tmp.replace(STORE_PATH)


def list_announcements(category: Optional[str] = None) -> list[dict]:
    items = _load()
    if category:
        items = [x for x in items if x.get("category") == category]
    # 對齊 SQL：ORDER BY is_pinned DESC, published_on DESC, id DESC
    # Python sort 是 stable，所以由次要到主要依序 sort
    items.sort(key=lambda x: x.get("id", 0), reverse=True)
    items.sort(key=lambda x: x.get("published_on", ""), reverse=True)
    items.sort(key=lambda x: 0 if x.get("is_pinned") else 1)
    return items


def create_announcement(payload: dict, created_by: Optional[int]) -> dict:
    """payload 需已包含 category / badge_text / badge_style / title /
    content / link_url / open_periods_modal / is_pinned / published_on。"""
    with _lock:
        items = _load()
        new_id = max((x.get("id", 0) for x in items), default=0) + 1
        item = {
            "id": new_id,
            "category": payload["category"],
            "badge_text": payload["badge_text"],
            "badge_style": payload["badge_style"],
            "title": payload["title"],
            "content": payload["content"],
            "link_url": payload.get("link_url"),
            "open_periods_modal": bool(payload.get("open_periods_modal", False)),
            "is_pinned": bool(payload.get("is_pinned", False)),
            "published_on": payload.get("published_on") or date.today().isoformat(),
            "created_by": created_by,
            "created_at": datetime.now().isoformat(timespec="seconds"),
        }
        items.append(item)
        _save(items)
        return item


def delete_announcement(ann_id: int) -> bool:
    with _lock:
        items = _load()
        new_items = [x for x in items if x.get("id") != ann_id]
        if len(new_items) == len(items):
            return False
        _save(new_items)
        return True