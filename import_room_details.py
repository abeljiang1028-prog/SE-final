import csv
from db import get_db


def import_room_details():

    updated = 0
    skipped = 0

    with open(
        "room_details.csv",
        encoding="utf-8-sig",
        newline=""
    ) as file:

        rooms = list(csv.DictReader(file))

    with get_db() as conn:
        with conn.cursor() as cur:

            for room in rooms:

                code = room["code"].strip()
                equipment = room["equipment"].strip()
                manager = room["manager"].strip()
                location = room["location"].strip()
                usage = room["usage"].strip()

                # 修正疑似文字錯誤
                equipment = equipment.replace(
                    "移動是白板", "移動式白板"
                )

                # 避免顯示不完整的借用資訊
                if usage == "需先向":
                    usage = ""

                description = "\n".join([
                    f"空間名稱：{room['space']}",
                    f"管理單位：{manager or '待確認'}",
                    f"所在位置：{location or '待確認'}",
                    f"使用方式：{usage or '待確認'}",
                    f"資料來源：{room['source_url']}"
                ])

                cur.execute(
                    """
                    UPDATE rooms
                    SET equipment = %s,
                        description = %s
                    WHERE code = %s
                    """,
                    (
                        equipment,
                        description,
                        code
                    )
                )

                if cur.rowcount == 1:
                    updated += 1
                    print(f"[更新成功] {code}")
                else:
                    skipped += 1
                    print(f"[找不到教室] {code}")

        conn.commit()

    print("==========================")
    print(f"更新成功：{updated} 間")
    print(f"略過資料：{skipped} 間")
    print("==========================")


if __name__ == "__main__":
    import_room_details()