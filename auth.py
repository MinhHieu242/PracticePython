"""Đăng nhập bằng một mật khẩu, dùng khi đưa app lên mạng.

Đặt hoặc đổi mật khẩu: python auth.py
Mật khẩu nằm ở file riêng (data/login.db) dưới dạng đã băm, không lẫn vào số liệu thu chi.
"""

import secrets
import sqlite3
import sys
import time
from contextlib import closing
from getpass import getpass
from pathlib import Path

from werkzeug.security import check_password_hash, generate_password_hash

LOGIN_DB = Path(__file__).parent / "data" / "login.db"
MIN_LENGTH = 10
MAX_ATTEMPTS = 10          # thử sai 10 lần...
WINDOW_SECONDS = 15 * 60   # ...trong 15 phút thì tạm khóa

SCHEMA = """
BEGIN IMMEDIATE;
CREATE TABLE IF NOT EXISTS login (
    id            INTEGER PRIMARY KEY CHECK (id = 1),
    secret_key    TEXT NOT NULL,    -- khóa ký cookie đăng nhập
    password_hash TEXT,             -- NULL: chưa đặt mật khẩu
    version       TEXT              -- đổi theo mật khẩu, để cookie cũ hết hiệu lực
);
CREATE TABLE IF NOT EXISTS attempts (at REAL NOT NULL);
COMMIT;
"""


def _connect(path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.touch(mode=0o600)  # chỉ chủ máy đọc được; file có sẵn thì giữ nguyên
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    if conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'attempts'").fetchone() is None:
        conn.executescript(SCHEMA)
    if conn.execute("SELECT 1 FROM login").fetchone() is None:
        with conn:
            conn.execute("INSERT OR IGNORE INTO login (id, secret_key) VALUES (1, ?)", (secrets.token_hex(),))
    return conn


def _read(path):
    with closing(_connect(path)) as conn:
        return conn.execute("SELECT * FROM login").fetchone()


def secret_key(path):
    return _read(path)["secret_key"]


def current_version(path):
    """Mã của mật khẩu hiện tại, hoặc None nếu chưa đặt mật khẩu."""
    return _read(path)["version"]


def set_password(path, password):
    """Đặt mật khẩu mới. Mọi thiết bị đang đăng nhập sẽ phải đăng nhập lại."""
    if len(password) < MIN_LENGTH:
        raise ValueError(f"Mật khẩu cần ít nhất {MIN_LENGTH} ký tự.")
    with closing(_connect(path)) as conn, conn:
        conn.execute("UPDATE login SET password_hash = ?, version = ?",
                     (generate_password_hash(password), secrets.token_hex(16)))
        conn.execute("DELETE FROM attempts")


def check_password(path, password, now=None):
    """Trả về 'ok', 'wrong' hoặc 'locked'."""
    now = time.time() if now is None else now
    with closing(_connect(path)) as conn:
        # Ghi lượt thử trước khi kiểm tra, để gửi dồn nhiều lượt cùng lúc cũng không lách được.
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute("DELETE FROM attempts WHERE at <= ?", (now - WINDOW_SECONDS,))
            if conn.execute("SELECT COUNT(*) FROM attempts").fetchone()[0] >= MAX_ATTEMPTS:
                return "locked"
            conn.execute("INSERT INTO attempts (at) VALUES (?)", (now,))
        saved = conn.execute("SELECT password_hash FROM login").fetchone()[0]
        if not saved or not check_password_hash(saved, password):
            return "wrong"
        with conn:
            conn.execute("DELETE FROM attempts")
        return "ok"


def main():
    print(f"Đặt mật khẩu cho app (ít nhất {MIN_LENGTH} ký tự). Khi gõ, màn hình không hiện gì là bình thường.")
    password = getpass("Mật khẩu mới: ")
    if password != getpass("Gõ lại lần nữa: "):
        sys.exit("Hai lần gõ không giống nhau, chưa đổi gì cả.")
    try:
        set_password(LOGIN_DB, password)
    except ValueError as error:
        sys.exit(str(error))
    print("Đã đặt mật khẩu.")


if __name__ == "__main__":
    main()
