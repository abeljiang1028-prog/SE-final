import csv
from db import get_db

failed_codes = {
    "管443",
    "管312",
    "管226",
    "管210"
}


def import_room_images():

    updated = 0
    skipped = 0
    missing = 0

    with open(
        "room_images.csv",
        encoding="utf-8-sig",
        newline=""
    ) as file:
        rooms = list(csv.DictReader(file))

    with get_db() as conn:
        with conn.cursor() as cur:

            for room in rooms:

                code = room["code"].strip()
                image_url = room["image_url"].strip()

                if code in failed_codes:
                    skipped += 1
                    print(f"[略過失效照片] {code}")
                    continue

                cur.execute(
                    """
                    UPDATE rooms
                    SET image_url = %s
                    WHERE code = %s
                    """,
                    (image_url, code)
                )

                if cur.rowcount == 1:
                    updated += 1
                    print(f"[更新成功] {code}")
                else:
                    missing += 1
                    print(f"[找不到教室] {code}")

        conn.commit()

    print("==========================")
    print(f"更新成功：{updated} 間")
    print(f"略過失效照片：{skipped} 間")
    print(f"找不到教室：{missing} 間")
    print("==========================")


if __name__ == "__main__":
    import_room_images()