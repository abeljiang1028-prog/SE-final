import requests
import csv
import time
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse, unquote
from update_rooms import get_room_links

HEADERS = {
    "User-Agent": "NCNU Student Classroom Project"
}


def get_room_images(url):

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

    images = []

    for img in soup.find_all("img"):

        src = (
            img.get("data-src")
            or img.get("data-lazy-src")
            or img.get("src")
        )

        if not src:
            continue

        image_url = urljoin(response.url, src)
        path = unquote(urlparse(image_url).path)

        # 只保留教室照片
        if not any(p in path for p in [
        "/images/resource/rooms/",
        "/images/about_us/space/"
        ]):
            continue

        if image_url not in images:
            images.append(image_url)

    return images


def export_room_images():

    rooms = get_room_links()
    results = []

    found = 0
    missing = 0
    failed = 0

    for index, (code, room) in enumerate(
        rooms.items(), start=1
    ):

        print(f"\n[{index}/{len(rooms)}] {code}")

        try:
            images = get_room_images(room["url"])

            if images:
                found += 1

                for image_url in images:
                    print(f"[找到照片] {image_url}")

                    results.append({
                        "code": code,
                        "image_url": image_url,
                        "source_url": room["url"]
                    })

            else:
                missing += 1
                print("[未找到符合條件的照片]")

        except Exception as e:
            failed += 1
            print(f"[失敗] {e}")

        time.sleep(1)

    with open(
        "room_images.csv",
        "w",
        newline="",
        encoding="utf-8-sig"
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=[
                "code",
                "image_url",
                "source_url"
            ]
        )

        writer.writeheader()
        writer.writerows(results)
    print("\n==========================")
    print(f"有照片的教室：{found} 間")
    print(f"未找到照片：{missing} 間")
    print(f"擷取失敗：{failed} 間")
    print(f"照片總數：{len(results)} 張")
    print("已輸出 room_images.csv")
    print("==========================")


if __name__ == "__main__":
    export_room_images()