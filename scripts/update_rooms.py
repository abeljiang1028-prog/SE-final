import requests
import re
import time
import csv
from bs4 import BeautifulSoup
from urllib.parse import urljoin

BASE_URL = (
    "https://www.ibs.ncnu.edu.tw/"
    "index.php/resources/space-classroom"
)

HEADERS = {
    "User-Agent": "NCNU Student Classroom Project"
}


def get_room_links():
    rooms = {}

    for start in [0, 18, 36]:

        url = f"{BASE_URL}?start={start}"

        print(f"\n正在讀取第 {start // 18 + 1} 頁")

        response = requests.get(
            url,
            headers=HEADERS,
            timeout=30
        )

        response.raise_for_status()

        soup = BeautifulSoup(
            response.content,
            "html.parser"
        )

        for link in soup.find_all("a", href=True):

            title = link.get_text(" ", strip=True)

            match = re.match(
                r"^管\s*(B?\d+)\s*/.*?/\s*\d+\s*人",
                title
            )

            if not match:
                continue

            code = "管" + match.group(1)

            detail_url = urljoin(
                response.url,
                link["href"]
            )

            rooms[code] = {
                "title": title,
                "url": detail_url
            }

            print(f"[找到] {code} - {title}")

        time.sleep(1)

    return rooms

def get_room_detail(url):

    response = requests.get(
        url,
        headers=HEADERS,
        timeout=30
    )

    response.raise_for_status()

    soup = BeautifulSoup(
        response.content,
        "html.parser"
    )

    text = soup.get_text("\n", strip=True)

    def extract_field(label):
        pattern = (
            re.escape(label)
            + r"\s*[:：]\s*([^\n]+)"
        )

        match = re.search(pattern, text)

        if match:
            return match.group(1).strip()

        return None

    detail = {
        "space": extract_field("空間"),
        "capacity": extract_field("可容納人數"),
        "manager": extract_field("管理單位"),
        "location": extract_field("所在位置"),
        "equipment": extract_field("設備與配備"),
        "usage": extract_field("使用方式"),
        "source_url": url
    }

    return detail

def export_room_details():

    rooms = get_room_links()
    results = []
    failed = []

    for index, (code, room) in enumerate(
        rooms.items(), start=1
    ):

        print(f"[{index}/{len(rooms)}] 正在擷取 {code}")

        try:
            detail = get_room_detail(room["url"])

            detail["code"] = code
            detail["title"] = room["title"]

            results.append(detail)

            if detail["equipment"]:
                print(f"設備：{detail['equipment']}")
            else:
                print("警告：未取得設備資訊")

        except Exception as e:
            print(f"[失敗] {code}: {e}")
            failed.append(code)

        time.sleep(1)

    fields = [
        "code",
        "title",
        "space",
        "capacity",
        "manager",
        "location",
        "equipment",
        "usage",
        "source_url"
    ]

    with open(
        "room_details.csv",
        "w",
        newline="",
        encoding="utf-8-sig"
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=fields
        )

        writer.writeheader()
        writer.writerows(results)

    print("\n==========================")
    print(f"成功擷取：{len(results)} 間")
    print(f"請求或解析異常：{len(failed)} 間")
    print(f"失敗清單：{failed}")
    print("已輸出 room_details.csv")
    print("==========================")

if __name__ == "__main__":
    export_room_details()