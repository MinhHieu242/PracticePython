"""Cơ sở dữ liệu SQLite: một file duy nhất, mặc định là data/thuchi.db."""

import sqlite3
from pathlib import Path

from money import fold

SCHEMA = """
CREATE TABLE categories (
    id            INTEGER PRIMARY KEY,
    name          TEXT NOT NULL UNIQUE,
    kind          TEXT NOT NULL CHECK (kind IN ('income', 'need', 'want')),
    monthly_limit INTEGER CHECK (monthly_limit > 0)      -- NULL: không đặt hạn mức
);

CREATE TABLE transactions (
    id          INTEGER PRIMARY KEY,
    day         TEXT NOT NULL,                           -- dạng 2026-01-31
    amount      INTEGER NOT NULL CHECK (amount > 0),     -- đơn vị đồng
    category_id INTEGER NOT NULL REFERENCES categories (id),
    note        TEXT NOT NULL DEFAULT ''
);
CREATE INDEX transactions_day ON transactions (day);

-- Kế hoạch chi tiêu, luôn chỉ có một dòng. Phần còn lại (100 - need - want) là để dành.
CREATE TABLE plan (
    id              INTEGER PRIMARY KEY CHECK (id = 1),
    expected_income INTEGER NOT NULL DEFAULT 0 CHECK (expected_income >= 0),
    need_percent    INTEGER NOT NULL DEFAULT 50 CHECK (need_percent >= 0),
    want_percent    INTEGER NOT NULL DEFAULT 30 CHECK (want_percent >= 0),
    CHECK (need_percent + want_percent <= 100)
);
INSERT INTO plan (id) VALUES (1);

PRAGMA user_version = 1;
"""

DEFAULT_CATEGORIES = [
    ("Đi chợ, ăn uống", "need"),
    ("Tiền nhà", "need"),
    ("Điện, nước, internet", "need"),
    ("Đi lại", "need"),
    ("Sức khỏe", "need"),
    ("Học tập", "need"),
    ("Ăn ngoài, cà phê", "want"),
    ("Mua sắm", "want"),
    ("Giải trí", "want"),
    ("Quà cáp, hiếu hỉ", "want"),
    ("Chi khác", "want"),
    ("Lương", "income"),
    ("Thưởng", "income"),
    ("Làm thêm", "income"),
    ("Thu khác", "income"),
]


def connect(path):
    """Mở database; lần đầu chạy thì tạo bảng và các danh mục có sẵn."""
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.create_function("fold", 1, fold, deterministic=True)
    if conn.execute("PRAGMA user_version").fetchone()[0] == 0:
        conn.executescript("BEGIN IMMEDIATE;" + SCHEMA + "COMMIT;")
        with conn:
            conn.executemany(
                "INSERT INTO categories (name, kind) VALUES (?, ?)", DEFAULT_CATEGORIES
            )
    return conn
