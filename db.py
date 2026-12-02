import os
import psycopg
from dotenv import load_dotenv
from psycopg.rows import dict_row

load_dotenv()

def get_db():
    database_url = os.getenv("DATABASE_URL")

    if not database_url:
        raise ValueError("找不到 DATABASE_URL")

    return psycopg.connect(
        database_url,
        row_factory=dict_row
    )