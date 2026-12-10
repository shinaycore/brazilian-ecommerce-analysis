"""Shared MySQL connection helpers. Every script and notebook connects through this module.

Usage:
    from src.db import get_engine, read_sql
    df = read_sql("SELECT * FROM orders LIMIT 5")

Run `python -m src.db` from the repo root to test the connection.
"""
import os
from functools import lru_cache
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL, Engine

# Load .env from the repo root, so this works whatever folder a notebook runs from.
REPO_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(REPO_ROOT / ".env")


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    """Return one shared SQLAlchemy engine (created on first call, then reused)."""
    # URL.create escapes special characters in the password (e.g. '@' or '/'),
    # which would break a URL built with an f-string.
    url = URL.create(
        "mysql+pymysql",
        username=os.environ["MYSQL_USER"],
        password=os.environ["MYSQL_PASSWORD"],
        host=os.getenv("MYSQL_HOST", "localhost"),
        port=int(os.getenv("MYSQL_PORT", "3306")),
        database=os.getenv("MYSQL_DB", "olist"),
        query={"charset": "utf8mb4"},
    )
    # pool_pre_ping checks a connection is still alive before using it, so a notebook
    # left open for hours doesn't fail with "MySQL server has gone away".
    return create_engine(url, pool_pre_ping=True)


def read_sql(query: str, params: dict | None = None) -> pd.DataFrame:
    """Run a SELECT and return the result as a DataFrame.

    Pass values through `params` (e.g. "WHERE state = :state", {"state": "SP"}) rather than
    putting them into the string, so they are escaped safely (no SQL injection).
    """
    with get_engine().connect() as conn:
        return pd.read_sql(text(query), conn, params=params)


if __name__ == "__main__":
    info = read_sql("SELECT VERSION() AS mysql_version, DATABASE() AS db, CURRENT_USER() AS user_name")
    print(info.to_string(index=False))
    tables = read_sql(
        "SELECT TABLE_NAME AS table_name FROM information_schema.TABLES "
        "WHERE TABLE_SCHEMA = :db ORDER BY TABLE_NAME",
        {"db": info.loc[0, "db"]},
    )
    print(f"{len(tables)} tables:", ", ".join(tables["table_name"]))
