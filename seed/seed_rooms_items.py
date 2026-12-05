
from db import get_db


# =========================================================
# 測試教室
# 欄位：code, name, floor, capacity, equipment, description, map_x, map_y
# map_x / map_y 是平面圖上的座標（模組二先亂塞不影響）
# =========================================================
ROOMS = [
    ("R101", "管院 101 教室",     "1F", 60, "單槍、白板",       "一般教室",     10.0, 10.0),
    ("R102", "管院 102 教室",     "1F", 60, "單槍、白板",       "一般教室",     20.0, 10.0),
    ("R201", "管院 201 電腦教室", "2F", 40, "電腦 40 台、單槍", "電腦教室",     10.0, 30.0),
    ("R202", "管院 202 會議室",   "2F", 20, "電視、白板",       "小型會議室",   20.0, 30.0),
    ("R301", "管院 301 階梯教室", "3F", 120, "雙投影、麥克風",  "大教室",       10.0, 50.0),
]


# =========================================================
# 可借物品
# 欄位：item_code, name, category, total_qty
# category 建議值：key / projector / laptop / cable / audio
# =========================================================
ITEMS = [
    ("KEY",    "教室鑰匙",   "key",       10),
    ("PROJ",   "投影筆",     "projector",  5),
    ("LAPTOP", "筆記型電腦", "laptop",     3),
    ("HDMI",   "HDMI 線",    "cable",      5),
    ("MIC",    "無線麥克風", "audio",      4),
]


def seed_rooms(cur):
    """塞教室；已存在的 code 跳過。"""
    inserted = 0
    for r in ROOMS:
        cur.execute(
            """
            INSERT INTO rooms
                (code, name, floor, capacity, equipment, description, map_x, map_y)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (code) DO NOTHING
            RETURNING id
            """,
            r,
        )
        if cur.fetchone():
            inserted += 1
    return inserted


def seed_items(cur):
    """塞物品；已存在的 item_code 跳过。"""
    inserted = 0
    for it in ITEMS:
        cur.execute(
            """
            INSERT INTO items (item_code, name, category, total_qty)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (item_code) DO NOTHING
            RETURNING id
            """,
            it,
        )
        if cur.fetchone():
            inserted += 1
    return inserted


def show_summary(cur):
    """列出目前所有教室與物品，方便確認。"""
    print("\n=== 目前教室（rooms） ===")
    cur.execute("SELECT id, code, name, floor, capacity FROM rooms ORDER BY id")
    for r in cur.fetchall():
        print(f"  [{r['id']}] {r['code']} {r['name']}（{r['floor']}，{r['capacity']} 人）")

    print("\n=== 目前物品（items） ===")
    cur.execute("SELECT id, item_code, name, total_qty FROM items ORDER BY id")
    for it in cur.fetchall():
        print(f"  [{it['id']}] {it['item_code']} {it['name']}（共 {it['total_qty']} 個）")


def main():
    print("=== 開始塞入測試資料 ===")

    with get_db() as conn:
        with conn.cursor() as cur:
            rooms_added = seed_rooms(cur)
            items_added = seed_items(cur)
            show_summary(cur)

        # ⚠️ 一定要 commit，否則資料不會真的寫入
        conn.commit()

    print(f"\n✅ 完成！")
    print(f"   教室新增 {rooms_added} 筆 / 共 {len(ROOMS)} 筆")
    print(f"   物品新增 {items_added} 筆 / 共 {len(ITEMS)} 筆")
    print(f"   （已存在的資料會自動跳過，不會重複塞）")


if __name__ == "__main__":
    main()