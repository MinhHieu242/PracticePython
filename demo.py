"""Tạo số liệu mẫu cho `python app.py --demo`. Người và số tiền đều là bịa."""

import random
from datetime import timedelta
from pathlib import Path

import db
import report

# (danh mục, ghi chú, số tiền, vào ngày)
MONTHLY = [
    ("Lương", "Lương tháng", 15_000_000, 5),
    ("Tiền nhà", "Thuê phòng", 3_500_000, 3),
    ("Điện, nước, internet", "Điện nước", 620_000, 12),
    ("Điện, nước, internet", "Wifi", 200_000, 15),
    ("Học tập", "Khóa tiếng Anh", 800_000, 8),
]
# (danh mục, các ghi chú, thấp nhất, cao nhất, xác suất mỗi ngày)
DAILY = [
    ("Đi chợ, ăn uống", ["Đi chợ", "Cơm trưa", "Siêu thị"], 35_000, 160_000, 0.85),
    ("Đi lại", ["Đổ xăng", "Grab", "Gửi xe"], 10_000, 90_000, 0.4),
    ("Ăn ngoài, cà phê", ["Cà phê", "Ăn tối với bạn", "Trà sữa"], 35_000, 260_000, 0.4),
    ("Mua sắm", ["Áo khoác", "Đồ gia dụng", "Shopee"], 90_000, 600_000, 0.12),
    ("Giải trí", ["Xem phim", "Spotify", "Cầu lông"], 59_000, 220_000, 0.12),
    ("Quà cáp, hiếu hỉ", ["Mừng cưới", "Quà sinh nhật"], 200_000, 500_000, 0.04),
    ("Làm thêm", ["Dạy kèm"], 300_000, 600_000, 0.07),
]
LIMITS = {
    "Đi chợ, ăn uống": 2_800_000, "Ăn ngoài, cà phê": 1_500_000,
    "Mua sắm": 1_000_000, "Đi lại": 900_000,
}


def build(path, today, months=6):
    Path(path).unlink(missing_ok=True)
    conn = db.connect(path)
    rng = random.Random(7)
    ids = {row["name"]: row["id"] for row in conn.execute("SELECT id, name FROM categories")}
    rows = []
    day = report.add_months(report.month_start(today), 1 - months)
    while day <= today:
        for name, note, amount, due in MONTHLY:
            if day.day == due:
                rows.append((day.isoformat(), amount, ids[name], note))
        for name, notes, low, high, chance in DAILY:
            if rng.random() < chance:
                amount = rng.randrange(low, high, 1_000)
                rows.append((day.isoformat(), amount, ids[name], rng.choice(notes)))
        day += timedelta(days=1)
    with conn:
        conn.executemany(
            "INSERT INTO transactions (day, amount, category_id, note) VALUES (?, ?, ?, ?)", rows)
        conn.executemany(
            "UPDATE categories SET monthly_limit = ? WHERE name = ?",
            [(limit, name) for name, limit in LIMITS.items()])
        conn.execute("UPDATE plan SET expected_income = 15000000")
    conn.close()
