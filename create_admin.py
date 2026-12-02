
from getpass import getpass

from pwdlib import PasswordHash
from psycopg.errors import UniqueViolation

from db import get_db

password_hash = PasswordHash.recommended()


def create_admin():
    print("=== 建立管理員帳號 ===")

    username = input("管理員帳號：").strip()
    name = input("管理員姓名：").strip()
    password = getpass("管理員密碼：")
    confirm = getpass("再次輸入密碼：")

    if not username or not name:
        print("帳號和姓名不能為空")
        return

    if len(password) < 8:
        print("密碼至少需要 8 個字元")
        return

    if password != confirm:
        print("兩次密碼不一致")
        return

    hashed_password = password_hash.hash(password)

    try:
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO users
                    (username, password_hash, name, role, status,
                     reviewed_at)
                    VALUES (%s, %s, %s, 'admin', 'approved',
                            CURRENT_TIMESTAMP)
                    RETURNING id, username, role, status
                    """,
                    (username, hashed_password, name)
                )

                admin = cur.fetchone()

        print("\n管理員建立成功！")
        print(admin)

    except UniqueViolation:
        print("此帳號已經存在")


if __name__ == "__main__":
    create_admin()
