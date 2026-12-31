"""App quản lý thu chi cá nhân.

Chạy trên máy mình: python app.py
Đưa lên mạng: xem LEN-MANG.md, máy chủ sẽ gọi create_app(online=True).
"""

import argparse
import csv
import io
import secrets
import sqlite3
import tempfile
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from flask import (
    Flask, Response, abort, flash, g, jsonify, redirect, render_template, request, session, url_for,
)

import auth
import db
import report
from money import fold, format_short, format_vnd, parse_vnd

DATA_DIR = Path(__file__).parent / "data"
KIND_LABELS = {"need": "Thiết yếu", "want": "Mong muốn", "income": "Thu nhập"}
VIETNAM_TIME = timezone(timedelta(hours=7))
WEEKDAYS = ["Thứ hai", "Thứ ba", "Thứ tư", "Thứ năm", "Thứ sáu", "Thứ bảy", "Chủ nhật"]


def create_app(db_path=DATA_DIR / "thuchi.db", today=None, online=False, login_path=auth.LOGIN_DB):
    """`online=True` khi app nằm trên mạng: bắt buộc đăng nhập và dùng HTTPS.

    `today` chỉ dùng khi chạy thử, để cố định ngày hôm nay.
    """
    app = Flask(__name__)
    app.config.update(SESSION_COOKIE_SAMESITE="Lax", MAX_CONTENT_LENGTH=256 * 1024)
    if online:
        app.config.update(
            SECRET_KEY=auth.secret_key(login_path),
            SESSION_COOKIE_SECURE=True,
            PERMANENT_SESSION_LIFETIME=timedelta(days=90),  # tính từ lần mở app gần nhất
        )
    else:
        app.config.update(
            SECRET_KEY=secrets.token_hex(),  # chỉ dùng cho dòng thông báo sau khi lưu
            # Chạy trên máy mình thì không có mật khẩu, nên chỉ trả lời khi mở từ chính máy này.
            TRUSTED_HOSTS=["127.0.0.1", "localhost"],
        )
    db.connect(db_path).close()  # tạo file dữ liệu ngay từ đầu

    def get_today():
        # Máy chủ thường chạy giờ quốc tế, chậm hơn Việt Nam 7 tiếng.
        return today or (datetime.now(VIETNAM_TIME).date() if online else date.today())

    def get_conn():
        if "conn" not in g:
            g.conn = db.connect(db_path)
        return g.conn

    @app.teardown_appcontext
    def close_conn(_error):
        conn = g.pop("conn", None)
        if conn is not None:
            conn.close()

    @app.before_request
    def block_other_sites():
        """Không cho trang web khác lén gửi form vào app."""
        origin = request.headers.get("Origin")
        own_origin = f"{'https' if online else 'http'}://{request.host}"
        if request.method == "POST" and origin and origin != own_origin:
            abort(403, f"Form này không được gửi từ {own_origin}. Bạn mở app bằng đúng địa chỉ đó rồi thử lại nhé.")

    @app.before_request
    def require_login():
        """Khi ở trên mạng, chưa đăng nhập thì chỉ thấy trang đăng nhập."""
        if not online or request.endpoint == "static":
            return None
        version = auth.current_version(login_path)
        if version is None:
            return render_template("no_password.html"), 503
        if session.get("login") == version or request.endpoint == "login":
            return None
        return redirect(url_for("login"))

    @app.after_request
    def add_security_headers(response):
        response.headers.update({
            "Content-Security-Policy":
                "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline';"
                " base-uri 'none'; form-action 'self'; frame-ancestors 'none'",
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "same-origin",
        })
        if request.endpoint != "static":
            response.headers["Cache-Control"] = "no-store"  # đăng xuất rồi thì bấm Back không xem lại được
        if online:
            response.headers["Strict-Transport-Security"] = "max-age=31536000"
            response.headers["X-Robots-Tag"] = "noindex"
        return response

    app.jinja_env.filters.update(
        vnd=format_vnd,
        short=format_short,
        dmy=lambda d: f"{d.day}/{d.month}/{d.year}",
        ym=lambda d: d.strftime("%Y-%m"),
        month_name=lambda d: f"tháng {d.month}/{d.year}",
        weekday=lambda d: WEEKDAYS[d.weekday()],
    )
    app.jinja_env.globals.update(KIND_LABELS=KIND_LABELS, online=online)

    # ---------- Hàm dùng chung ----------

    def read_month(text):
        """'2026-01' -> ngày 1/1/2026. Để trống thì lấy tháng này."""
        if not text:
            return report.month_start(get_today())
        try:
            month = date.fromisoformat(f"{text}-01")
        except ValueError:
            abort(404)
        if not 2000 <= month.year <= 2100:
            abort(404)
        return month

    def grouped_categories():
        """Danh mục xếp theo nhóm, dùng cho ô chọn."""
        groups = {kind: [] for kind in KIND_LABELS}
        for cat in get_conn().execute("SELECT * FROM categories ORDER BY id"):
            groups[cat["kind"]].append(cat)
        return groups

    def get_or_404(table, row_id):
        row = get_conn().execute(f"SELECT * FROM {table} WHERE id = ?", (row_id,)).fetchone()
        return row or abort(404)

    def read_transaction_form():
        """Trả về (dữ liệu sạch, danh sách lỗi)."""
        errors, data = [], {"note": request.form.get("note", "").strip()[:200]}
        try:
            data["amount"] = parse_vnd(request.form.get("amount", ""))
        except ValueError as error:
            errors.append(str(error))
        try:
            day = date.fromisoformat(request.form.get("day", ""))
            if not 2000 <= day.year <= 2100:
                raise ValueError
            data["day"] = day.isoformat()
        except ValueError:
            errors.append("Ngày chưa đúng.")
        category = get_conn().execute(
            "SELECT id FROM categories WHERE id = ?", (request.form.get("category_id"),)
        ).fetchone()
        if category:
            data["category_id"] = category["id"]
        else:
            errors.append("Bạn chưa chọn danh mục.")
        return data, errors

    # ---------- Đăng nhập (chỉ có khi ở trên mạng) ----------

    if online:
        @app.route("/dang-nhap", methods=["GET", "POST"])
        def login():
            if request.method == "GET":
                return render_template("login.html")
            result = auth.check_password(login_path, request.form.get("password", ""))
            if result == "ok":
                session.clear()
                session.permanent = True
                session["login"] = auth.current_version(login_path)
                return redirect(url_for("overview"))
            if result == "locked":
                flash("Đã thử sai quá nhiều lần. Bạn đợi 15 phút rồi thử lại.", "error")
                return render_template("login.html"), 429
            flash("Mật khẩu chưa đúng.", "error")
            return render_template("login.html"), 403

        @app.post("/dang-xuat")
        def logout():
            session.clear()
            return redirect(url_for("login"))

    # ---------- Tổng quan ----------

    @app.get("/")
    def overview():
        month = read_month(request.args.get("thang"))
        conn, now = get_conn(), get_today()
        recent = conn.execute(
            "SELECT t.*, c.name AS category, c.kind FROM transactions t"
            " JOIN categories c ON c.id = t.category_id"
            " WHERE t.day BETWEEN ? AND ? ORDER BY t.day DESC, t.id DESC LIMIT 4",
            (month.isoformat(), report.month_end(month).isoformat()),
        ).fetchall()
        return render_template(
            "overview.html",
            o=report.month_overview(conn, month, now),
            history=report.monthly_history(conn, month),
            recent=[dict(row, day=date.fromisoformat(row["day"])) for row in recent],
            prev_month=report.add_months(month, -1),
            next_month=report.add_months(month, 1) if month < report.month_start(now) else None,
            groups=grouped_categories(),
            form={"day": now.isoformat()},
        )

    @app.get("/doc-tien")
    def read_amount():
        """Cho ô nhập tiền xem trước: gõ '1tr5' thì hiện '1.500.000 ₫'."""
        try:
            return jsonify(ok=True, text=format_vnd(parse_vnd(request.args.get("q", ""))))
        except ValueError as error:
            return jsonify(ok=False, text=str(error))

    # ---------- Giao dịch ----------

    def find_transactions():
        """Lọc giao dịch theo tháng, danh mục và từ khóa trên thanh địa chỉ."""
        args = request.args
        filters = {
            "thang": args.get("thang") or f"{get_today():%Y-%m}",
            "danh_muc": args.get("danh_muc", ""),
            "q": args.get("q", "").strip(),
        }
        where, params = ["1 = 1"], []
        if filters["thang"] != "tat-ca":
            month = read_month(filters["thang"])
            where.append("t.day BETWEEN ? AND ?")
            params += [month.isoformat(), report.month_end(month).isoformat()]
        if filters["danh_muc"]:
            where.append("t.category_id = ?")
            params.append(filters["danh_muc"])
        if filters["q"]:
            where.append("instr(fold(t.note || ' ' || c.name), ?) > 0")
            params.append(fold(filters["q"]))
        rows = get_conn().execute(
            "SELECT t.*, c.name AS category, c.kind FROM transactions t"
            " JOIN categories c ON c.id = t.category_id"
            f" WHERE {' AND '.join(where)} ORDER BY t.day DESC, t.id DESC",
            params,
        ).fetchall()
        return rows, filters

    @app.get("/giao-dich")
    def transactions():
        rows, filters = find_transactions()
        days = {}
        for row in rows:
            days.setdefault(date.fromisoformat(row["day"]), []).append(row)
        months = [row[0] for row in get_conn().execute(
            "SELECT DISTINCT substr(day, 1, 7) FROM transactions ORDER BY 1 DESC")]
        if filters["thang"] != "tat-ca" and filters["thang"] not in months:
            months = sorted([*months, filters["thang"]], reverse=True)
        return render_template(
            "transactions.html",
            days=days, count=len(rows), filters=filters, groups=grouped_categories(),
            months=[date.fromisoformat(f"{m}-01") for m in months],
            income=sum(r["amount"] for r in rows if r["kind"] == "income"),
            spent=sum(r["amount"] for r in rows if r["kind"] != "income"),
        )

    @app.get("/giao-dich.csv")
    def export_csv():
        rows, filters = find_transactions()
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow(["Ngày", "Nhóm", "Danh mục", "Số tiền", "Ghi chú"])
        for row in rows:
            signed = row["amount"] if row["kind"] == "income" else -row["amount"]
            writer.writerow([row["day"], KIND_LABELS[row["kind"]], row["category"], signed, row["note"]])
        return Response(
            out.getvalue().encode("utf-8-sig"),  # để Excel đọc đúng tiếng Việt
            mimetype="text/csv",
            headers={"Content-Disposition": f'attachment; filename="thu-chi-{filters["thang"]}.csv"'},
        )

    @app.route("/giao-dich/them", methods=["GET", "POST"])
    def add_transaction():
        form = {"day": get_today().isoformat()}
        if request.method == "POST":
            data, errors = read_transaction_form()
            if not errors:
                with get_conn() as conn:
                    conn.execute(
                        "INSERT INTO transactions (day, amount, category_id, note)"
                        " VALUES (:day, :amount, :category_id, :note)", data)
                flash(f"Đã ghi {format_vnd(data['amount'])}.")
                return redirect(url_for("overview", thang=data["day"][:7]))
            form = request.form
            for error in errors:
                flash(error, "error")
        return render_template(
            "transaction_form.html", form=form, groups=grouped_categories(), editing=None,
        ), 400 if request.method == "POST" else 200

    @app.route("/giao-dich/<int:row_id>", methods=["GET", "POST"])
    def edit_transaction(row_id):
        row = get_or_404("transactions", row_id)
        form = dict(row, amount=format_vnd(row["amount"]))
        if request.method == "POST":
            data, errors = read_transaction_form()
            if not errors:
                with get_conn() as conn:
                    conn.execute(
                        "UPDATE transactions SET day = :day, amount = :amount,"
                        " category_id = :category_id, note = :note WHERE id = :id",
                        dict(data, id=row_id))
                flash("Đã lưu thay đổi.")
                return redirect(url_for("transactions", thang=data["day"][:7]))
            form = request.form
            for error in errors:
                flash(error, "error")
        return render_template(
            "transaction_form.html", form=form, groups=grouped_categories(), editing=row,
        ), 400 if request.method == "POST" else 200

    @app.post("/giao-dich/<int:row_id>/xoa")
    def delete_transaction(row_id):
        row = get_or_404("transactions", row_id)
        with get_conn() as conn:
            conn.execute("DELETE FROM transactions WHERE id = ?", (row_id,))
        flash(f"Đã xóa giao dịch {format_vnd(row['amount'])}.")
        return redirect(url_for("transactions", thang=row["day"][:7]))

    # ---------- Kế hoạch và danh mục ----------

    def show_plan(form=None, status=200):
        plan_row = get_conn().execute("SELECT * FROM plan").fetchone()
        return render_template(
            "plan.html",
            plan=plan_row, groups=grouped_categories(), form=form or {},
            averages=report.average_by_category(get_conn(), get_today()),
        ), status

    @app.get("/ke-hoach")
    def plan():
        return show_plan()

    @app.post("/ke-hoach")
    def save_plan():
        errors = []
        income = 0
        if request.form.get("expected_income", "").strip():
            try:
                income = parse_vnd(request.form["expected_income"])
            except ValueError as error:
                errors.append(f"Thu nhập dự kiến: {error}")
        try:
            need, want = (int(request.form.get(f"{k}_percent", "")) for k in ("need", "want"))
            if need < 0 or want < 0 or need + want > 100:
                raise ValueError
        except ValueError:
            errors.append("Tỷ lệ phải từ 0 đến 100, cộng hai nhóm lại không quá 100.")
        if errors:
            for error in errors:
                flash(error, "error")
            return show_plan(request.form, 400)
        with get_conn() as conn:
            conn.execute(
                "UPDATE plan SET expected_income = ?, need_percent = ?, want_percent = ?",
                (income, need, want))
        flash("Đã lưu kế hoạch.")
        return redirect(url_for("plan"))

    @app.post("/ke-hoach/han-muc")
    def save_limits():
        limits, failed = [], False
        for cat in get_conn().execute("SELECT * FROM categories WHERE kind != 'income'"):
            text = request.form.get(f"limit_{cat['id']}")
            if text is None:
                continue
            try:
                limits.append((parse_vnd(text) if text.strip() else None, cat["id"]))
            except ValueError as error:
                failed = True
                flash(f"{cat['name']}: {error}", "error")
        if failed:
            return show_plan(request.form, 400)
        with get_conn() as conn:
            conn.executemany("UPDATE categories SET monthly_limit = ? WHERE id = ?", limits)
        flash("Đã lưu hạn mức.")
        return redirect(url_for("plan"))

    @app.post("/danh-muc/them")
    def add_category():
        name, kind = request.form.get("name", "").strip()[:60], request.form.get("kind")
        error = None
        if not name or kind not in KIND_LABELS:
            error = "Danh mục mới cần có tên và nhóm."
        else:
            try:
                with get_conn() as conn:
                    conn.execute("INSERT INTO categories (name, kind) VALUES (?, ?)", (name, kind))
            except sqlite3.IntegrityError:
                error = f"Đã có danh mục tên “{name}”."
        if error:
            flash(error, "error")
            return show_plan(request.form, 400)
        flash(f"Đã thêm danh mục “{name}”.")
        return redirect(url_for("plan"))

    @app.route("/danh-muc/<int:cat_id>", methods=["GET", "POST"])
    def edit_category(cat_id):
        cat = get_or_404("categories", cat_id)
        # Chi không đổi thành thu được, vì như vậy số liệu các tháng cũ sẽ sai.
        kinds = ["income"] if cat["kind"] == "income" else ["need", "want"]
        form = cat
        if request.method == "POST":
            form = request.form
            name, kind = form.get("name", "").strip()[:60], form.get("kind")
            if not name or kind not in kinds:
                flash("Danh mục cần có tên và nhóm.", "error")
            else:
                try:
                    with get_conn() as conn:
                        conn.execute(
                            "UPDATE categories SET name = ?, kind = ? WHERE id = ?", (name, kind, cat_id))
                    flash("Đã lưu danh mục.")
                    return redirect(url_for("plan"))
                except sqlite3.IntegrityError:
                    flash(f"Đã có danh mục tên “{name}”.", "error")
        used = get_conn().execute(
            "SELECT COUNT(*) FROM transactions WHERE category_id = ?", (cat_id,)).fetchone()[0]
        return render_template(
            "category_form.html", cat=cat, form=form, kinds=kinds, used=used,
            others=[c for k in kinds for c in grouped_categories()[k] if c["id"] != cat_id],
        ), 400 if request.method == "POST" else 200

    @app.post("/danh-muc/<int:cat_id>/xoa")
    def delete_category(cat_id):
        """Xóa danh mục; giao dịch cũ được chuyển sang danh mục khác chứ không mất."""
        cat = get_or_404("categories", cat_id)
        conn = get_conn()
        target = conn.execute(
            "SELECT * FROM categories WHERE id = ? AND id != ?"
            " AND (kind = 'income') = (? = 'income')",
            (request.form.get("move_to"), cat_id, cat["kind"]),
        ).fetchone()
        try:
            with conn:
                if target:
                    conn.execute("UPDATE transactions SET category_id = ? WHERE category_id = ?",
                                 (target["id"], cat_id))
                conn.execute("DELETE FROM categories WHERE id = ?", (cat_id,))
        except sqlite3.IntegrityError:
            flash("Danh mục này còn giao dịch, bạn chọn nơi chuyển chúng sang trước đã.", "error")
            return redirect(url_for("edit_category", cat_id=cat_id))
        flash(f"Đã xóa danh mục “{cat['name']}”.")
        return redirect(url_for("plan"))

    @app.get("/sao-luu")
    def backup():
        """Tải về một bản chép nguyên vẹn của file dữ liệu."""
        with tempfile.TemporaryDirectory() as folder:
            copy_path = Path(folder) / "copy.db"
            with closing(sqlite3.connect(copy_path)) as copy:
                get_conn().backup(copy)
            content = copy_path.read_bytes()
        return Response(content, mimetype="application/octet-stream", headers={
            "Content-Disposition": f'attachment; filename="thuchi-{get_today()}.db"'})

    return app


def main():
    parser = argparse.ArgumentParser(description="App quản lý thu chi cá nhân")
    parser.add_argument("--port", type=int, default=5050)
    parser.add_argument("--demo", action="store_true",
                        help="mở với số liệu mẫu, không đụng đến dữ liệu thật")
    args = parser.parse_args()

    db_path = DATA_DIR / "thuchi.db"
    if args.demo:
        import demo
        db_path = DATA_DIR / "demo.db"
        demo.build(db_path, date.today())
    app = create_app(db_path)
    print(f"\n  Mở trình duyệt vào: http://127.0.0.1:{args.port}\n  Bấm Ctrl+C để tắt.\n")
    app.run(host="127.0.0.1", port=args.port)


if __name__ == "__main__":
    main()
