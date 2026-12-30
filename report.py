"""Các phép tính cho trang Tổng quan. Không dính tới web nên dễ kiểm tra."""

from datetime import date, timedelta

from money import format_short, format_vnd

NEAR_LIMIT = 0.8            # dùng từ 80% hạn mức thì nhắc
JUMP_RATIO = 1.3            # tăng từ 30% so với tháng trước...
JUMP_MIN_AMOUNT = 200_000   # ...và ít nhất 200k thì mới đáng nhắc


# ---------- Tháng ----------

def month_start(day):
    return day.replace(day=1)


def add_months(first, count):
    years, month = divmod(first.month - 1 + count, 12)
    return date(first.year + years, month + 1, 1)


def month_end(first):
    return add_months(first, 1) - timedelta(days=1)


# ---------- Truy vấn ----------

def totals_by_category(conn, start, end):
    """{category_id: tổng tiền} trong khoảng [start, end]."""
    rows = conn.execute(
        "SELECT category_id, SUM(amount) AS total FROM transactions"
        " WHERE day BETWEEN ? AND ? GROUP BY category_id",
        (start.isoformat(), end.isoformat()),
    )
    return {row["category_id"]: row["total"] for row in rows}


def totals_by_kind(conn, start, end):
    """{'income': ..., 'need': ..., 'want': ...} trong khoảng [start, end]."""
    totals = {"income": 0, "need": 0, "want": 0}
    rows = conn.execute(
        "SELECT c.kind, SUM(t.amount) AS total FROM transactions t"
        " JOIN categories c ON c.id = t.category_id"
        " WHERE t.day BETWEEN ? AND ? GROUP BY c.kind",
        (start.isoformat(), end.isoformat()),
    )
    totals.update({row["kind"]: row["total"] for row in rows})
    return totals


def average_by_category(conn, today, months=3):
    """Trung bình mỗi tháng của các tháng đã trọn, chỉ tính từ tháng đầu tiên có ghi chép."""
    current = month_start(today)
    first_day = conn.execute("SELECT MIN(day) FROM transactions").fetchone()[0]
    if first_day is None:
        return {}
    start = max(add_months(current, -months), month_start(date.fromisoformat(first_day)))
    count = (current.year - start.year) * 12 + current.month - start.month
    if count <= 0:
        return {}
    totals = totals_by_category(conn, start, current - timedelta(days=1))
    return {key: total // count for key, total in totals.items()}


# ---------- Tổng quan một tháng ----------

def month_overview(conn, first, today):
    last = month_end(first)
    is_current = first == month_start(today)
    plan = conn.execute("SELECT * FROM plan").fetchone()
    kinds = totals_by_kind(conn, first, last)
    income, spent = kinds["income"], kinds["need"] + kinds["want"]

    # Đầu tháng lương chưa về thì tạm tính theo thu nhập dự kiến.
    base = max(income, plan["expected_income"]) if is_current else income
    caps = {kind: base * plan[f"{kind}_percent"] // 100 for kind in ("need", "want")}
    spendable = sum(caps.values())

    overview = {
        "first": first, "last": last, "is_current": is_current,
        "income": income, "spent": spent, "balance": income - spent,
        "need": kinds["need"], "want": kinds["want"],
        "base": base, "uses_expected": base > income,
        "caps": caps, "spendable": spendable, "saving_goal": base - spendable,
        "saving_percent": 100 - plan["need_percent"] - plan["want_percent"],
        "spendable_left": spendable - spent,
    }
    if is_current:
        overview["days_left"] = (last - today).days + 1  # tính cả hôm nay
        overview["per_day"] = max(overview["spendable_left"], 0) // overview["days_left"]

    # So với tháng trước: tháng đang chạy thì chỉ so cùng số ngày cho công bằng.
    prev_first = add_months(first, -1)
    prev_end = month_end(prev_first)
    this_end = last
    if is_current:
        this_end = today
        prev_end = min(prev_end, prev_first + timedelta(days=today.day - 1))
    now = totals_by_kind(conn, first, this_end)
    before = totals_by_kind(conn, prev_first, prev_end)
    overview["income_change"] = _change(now["income"], before["income"])
    overview["spent_change"] = _change(
        now["need"] + now["want"], before["need"] + before["want"]
    )

    overview["categories"] = _category_rows(conn, first, last, (first, this_end), (prev_first, prev_end))
    overview["alerts"] = _alerts(overview)
    return overview


def _change(now, before):
    """Phần trăm thay đổi, hoặc None nếu kỳ trước không có gì để so."""
    return round((now - before) * 100 / before) if before else None


def _category_rows(conn, first, last, this_period, prev_period):
    """Các danh mục chi có phát sinh hoặc có hạn mức, xếp từ nhiều đến ít."""
    totals = totals_by_category(conn, first, last)
    now = totals_by_category(conn, *this_period)
    before = totals_by_category(conn, *prev_period)
    rows = []
    for cat in conn.execute("SELECT * FROM categories WHERE kind != 'income'"):
        spent, limit = totals.get(cat["id"], 0), cat["monthly_limit"]
        if not spent and not limit:
            continue
        status = None
        if limit and spent > limit:
            status = "over"
        elif limit and spent >= limit * NEAR_LIMIT:
            status = "near"
        rows.append({
            "id": cat["id"], "name": cat["name"], "spent": spent, "limit": limit,
            "status": status,
            "now": now.get(cat["id"], 0), "before": before.get(cat["id"], 0),
        })
    rows.sort(key=lambda r: (-r["spent"], r["name"]))
    scale = max((max(r["spent"], r["limit"] or 0) for r in rows), default=0)
    for row in rows:
        row["width"] = row["spent"] * 100 / scale
        row["limit_at"] = row["limit"] * 100 / scale if row["limit"] else None
    return rows


def _alerts(o):
    """Những điều đáng để ý trong tháng, việc gấp đứng trước."""
    alerts = []
    if o["income"] and o["spent"] > o["income"]:
        alerts.append(("bad", f"Chi đang vượt thu {format_vnd(o['spent'] - o['income'])}."))
    for row in o["categories"]:
        if row["status"] == "over":
            alerts.append(("bad", f"{row['name']}: vượt hạn mức {format_vnd(row['spent'] - row['limit'])}."))
    for row in o["categories"]:
        if row["status"] == "near":
            alerts.append(("warn", f"{row['name']}: còn {format_vnd(row['limit'] - row['spent'])}"
                                   f" là hết hạn mức {format_short(row['limit'])}."))
    if o["base"]:
        for kind, label in (("need", "thiết yếu"), ("want", "mong muốn")):
            over = o[kind] - o["caps"][kind]
            if over > 0:
                alerts.append(("warn", f"Nhóm {label} đã quá kế hoạch {format_vnd(over)}."))
    for row in o["categories"]:
        rise = row["now"] - row["before"]
        if row["before"] and rise >= JUMP_MIN_AMOUNT and row["now"] >= row["before"] * JUMP_RATIO:
            period = "cùng kỳ tháng trước" if o["is_current"] else "tháng trước"
            alerts.append(("info", f"{row['name']}: tăng {format_vnd(rise)} so với {period}."))
    return alerts


# ---------- Biểu đồ nhiều tháng ----------

def monthly_history(conn, first, months=6):
    """Thu, chi của `months` tháng tính đến tháng `first`, kèm các mốc trục đứng."""
    bars = []
    for back in range(months - 1, -1, -1):
        start = add_months(first, -back)
        kinds = totals_by_kind(conn, start, month_end(start))
        bars.append({"first": start, "income": kinds["income"], "spent": kinds["need"] + kinds["want"]})
    ticks = nice_ticks(max(max(b["income"], b["spent"]) for b in bars))
    return {"bars": bars, "ticks": ticks, "top": ticks[-1]}


def nice_ticks(highest):
    """Các mốc tròn từ 0 đến quá giá trị cao nhất, khoảng 3 đến 5 mốc."""
    if highest <= 0:
        return [0, 1_000_000]
    magnitude = 10 ** (len(str(highest)) - 1)
    steps = (magnitude * factor // 10 for factor in (1, 2, 5, 10, 20, 50))
    step = next(s for s in steps if s and highest <= s * 4)
    count = -(-highest // step)
    return [step * i for i in range(count + 1)]
