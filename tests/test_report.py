from datetime import date

import pytest

import db
import report

TODAY = date(2026, 3, 11)  # tháng 3 còn 21 ngày, tính cả hôm nay
MARCH = date(2026, 3, 1)


@pytest.fixture
def conn(tmp_path):
    conn = db.connect(tmp_path / "test.db")
    yield conn
    conn.close()


def add(conn, day, amount, category):
    conn.execute(
        "INSERT INTO transactions (day, amount, category_id)"
        " SELECT ?, ?, id FROM categories WHERE name = ?", (day, amount, category))


def test_months():
    assert report.add_months(date(2026, 1, 1), -1) == date(2025, 12, 1)
    assert report.add_months(date(2025, 12, 1), 1) == date(2026, 1, 1)
    assert report.month_end(date(2028, 2, 1)) == date(2028, 2, 29)


def test_money_left_per_day(conn):
    add(conn, "2026-03-05", 10_000_000, "Lương")
    add(conn, "2026-03-06", 3_000_000, "Tiền nhà")
    add(conn, "2026-03-07", 800_000, "Mua sắm")
    o = report.month_overview(conn, MARCH, TODAY)
    assert o["spendable"] == 8_000_000           # 50% + 30%
    assert o["days_left"] == 21
    assert o["per_day"] == 4_200_000 // 21
    assert o["saving_goal"] == 2_000_000


def test_uses_expected_income_until_salary_arrives(conn):
    conn.execute("UPDATE plan SET expected_income = 10000000")
    o = report.month_overview(conn, MARCH, TODAY)
    assert (o["base"], o["uses_expected"]) == (10_000_000, True)

    add(conn, "2026-03-05", 12_000_000, "Lương")
    o = report.month_overview(conn, MARCH, TODAY)
    assert (o["base"], o["uses_expected"]) == (12_000_000, False)

    # Tháng đã qua thì chỉ tính tiền thu thật.
    assert report.month_overview(conn, date(2026, 2, 1), TODAY)["base"] == 0


def test_current_month_compares_same_number_of_days(conn):
    add(conn, "2026-02-10", 1_000_000, "Mua sắm")
    add(conn, "2026-02-25", 9_000_000, "Mua sắm")  # sau ngày 11 nên không đem ra so
    add(conn, "2026-03-10", 1_500_000, "Mua sắm")
    assert report.month_overview(conn, MARCH, TODAY)["spent_change"] == 50


def test_comparison_survives_shorter_previous_month(conn):
    add(conn, "2026-02-28", 1_000_000, "Mua sắm")
    add(conn, "2026-03-31", 1_000_000, "Mua sắm")
    assert report.month_overview(conn, MARCH, date(2026, 3, 31))["spent_change"] == 0


def test_limits_and_alerts(conn):
    conn.execute("UPDATE categories SET monthly_limit = 1000000 WHERE name IN ('Mua sắm', 'Đi lại', 'Giải trí')")
    add(conn, "2026-03-02", 1_200_000, "Mua sắm")
    add(conn, "2026-03-02", 850_000, "Đi lại")
    add(conn, "2026-03-02", 100_000, "Giải trí")
    o = report.month_overview(conn, MARCH, TODAY)
    assert {r["name"]: r["status"] for r in o["categories"]} == {
        "Mua sắm": "over", "Đi lại": "near", "Giải trí": None}
    assert [level for level, _ in o["alerts"]] == ["bad", "warn"]


def test_average_counts_only_months_with_records(conn):
    add(conn, "2026-01-20", 1_000_000, "Đi lại")
    add(conn, "2026-02-20", 2_000_000, "Đi lại")
    add(conn, "2026-03-02", 9_000_000, "Đi lại")  # tháng này chưa trọn, không tính
    assert list(report.average_by_category(conn, TODAY).values()) == [1_500_000]


def test_average_without_full_month(conn):
    assert report.average_by_category(conn, TODAY) == {}
    add(conn, "2026-03-02", 9_000_000, "Đi lại")
    assert report.average_by_category(conn, TODAY) == {}


@pytest.mark.parametrize("highest", [0, 1, 7, 99, 100, 101, 4_000_001, 15_000_000, 999_999_999])
def test_ticks_cover_data(highest):
    ticks = report.nice_ticks(highest)
    assert ticks[0] == 0 and ticks[-1] >= highest and 2 <= len(ticks) <= 5
