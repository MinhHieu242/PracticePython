import sqlite3
import sys
from datetime import date, datetime, timezone

import pytest

import app as app_module
import auth
from app import create_app

PASSWORD = "mat-khau-that-dai"
SITE = "https://toi.example.com"
PAGES = ["/", "/giao-dich", "/giao-dich.csv", "/giao-dich/them", "/giao-dich/1", "/ke-hoach",
         "/danh-muc/1", "/sao-luu", "/doc-tien?q=50k", "/khong-co-trang-nay"]


@pytest.fixture
def login_path(tmp_path):
    return tmp_path / "login.db"


@pytest.fixture
def online(tmp_path, login_path):
    """Hàm tạo một trình duyệt mới. Máy chủ nhận http từ proxy, còn người dùng mở bằng https."""
    app = create_app(tmp_path / "test.db", today=date(2026, 3, 11), online=True, login_path=login_path)
    return lambda: app.test_client()


def get(client, url):
    return client.get(url, base_url=SITE)


def post(client, url, data=None, origin=SITE):
    return client.post(url, data=data, base_url=SITE, headers={"Origin": origin})


def log_in(client, password=PASSWORD):
    return post(client, "/dang-nhap", {"password": password})


def test_nothing_works_before_password_is_set(online):
    client = online()
    for url in [*PAGES, "/dang-nhap"]:
        assert get(client, url).status_code == 503, url
    assert log_in(client, "").status_code == 503


def test_every_page_needs_login(online, login_path):
    auth.set_password(login_path, PASSWORD)
    client = online()
    for url in PAGES:
        response = get(client, url)
        assert (response.status_code, response.location) == (302, "/dang-nhap"), url
    response = post(client, "/giao-dich/them", {"amount": "50k", "category_id": "1", "day": "2026-03-10"})
    assert response.location == "/dang-nhap"
    assert get(client, "/dang-nhap").status_code == 200
    assert get(client, "/static/style.css").status_code == 200


def test_login_then_use_then_logout(online, login_path):
    auth.set_password(login_path, PASSWORD)
    client = online()
    assert log_in(client, "sai-mat-khau").status_code == 403
    assert get(client, "/").status_code == 302

    response = log_in(client)
    assert response.location == "/"
    cookie = response.headers["Set-Cookie"]
    assert all(flag in cookie for flag in ("Secure", "HttpOnly", "SameSite=Lax", "Expires="))
    assert get(client, "/").status_code == 200
    post(client, "/giao-dich/them", {"amount": "50k", "category_id": "1", "day": "2026-03-10", "note": "Đi chợ sáng"})
    page = get(client, "/giao-dich")
    assert "Đi chợ sáng" in page.get_data(as_text=True)
    assert page.headers["Cache-Control"] == "no-store"

    post(client, "/dang-xuat")
    assert get(client, "/").status_code == 302


def test_changing_password_logs_out_other_devices(online, login_path):
    auth.set_password(login_path, PASSWORD)
    phone = online()
    log_in(phone)
    auth.set_password(login_path, "mot-mat-khau-khac")
    assert get(phone, "/").status_code == 302
    assert log_in(phone).status_code == 403
    assert log_in(phone, "mot-mat-khau-khac").status_code == 302


def test_login_survives_server_restart(tmp_path, online, login_path):
    auth.set_password(login_path, PASSWORD)
    client = online()
    cookie = log_in(client).headers["Set-Cookie"].split(";")[0]
    restarted = create_app(tmp_path / "test.db", online=True, login_path=login_path).test_client(use_cookies=False)
    assert restarted.get("/", base_url=SITE, headers={"Cookie": cookie}).status_code == 200


def test_too_many_wrong_passwords(online, login_path):
    auth.set_password(login_path, PASSWORD)
    for _ in range(auth.MAX_ATTEMPTS):
        assert log_in(online(), "sai").status_code == 403
    assert log_in(online()).status_code == 429  # đúng mật khẩu cũng phải đợi
    auth.set_password(login_path, PASSWORD)     # chủ app đặt lại thì mở khóa ngay
    assert log_in(online()).status_code == 302


def test_lock_ends_after_a_while(login_path):
    auth.set_password(login_path, PASSWORD)
    for _ in range(auth.MAX_ATTEMPTS):
        assert auth.check_password(login_path, "sai", now=1000) == "wrong"
    assert auth.check_password(login_path, PASSWORD, now=1000 + auth.WINDOW_SECONDS - 1) == "locked"
    assert auth.check_password(login_path, PASSWORD, now=1000 + auth.WINDOW_SECONDS) == "ok"


def test_success_clears_wrong_attempts(login_path):
    auth.set_password(login_path, PASSWORD)
    for _ in range(3):
        for _ in range(auth.MAX_ATTEMPTS - 1):
            assert auth.check_password(login_path, "sai", now=1000) == "wrong"
        assert auth.check_password(login_path, PASSWORD, now=1000) == "ok"


def test_other_sites_cannot_post(online, login_path):
    auth.set_password(login_path, PASSWORD)
    client = online()
    log_in(client)
    for origin in ("https://evil.example", "http://toi.example.com", "null"):
        assert post(client, "/dang-xuat", origin=origin).status_code == 403
    assert get(client, "/").status_code == 200


def test_password_file(login_path):
    with pytest.raises(ValueError):
        auth.set_password(login_path, "ngan")
    auth.set_password(login_path, PASSWORD)
    assert PASSWORD.encode() not in login_path.read_bytes()
    if sys.platform != "win32":
        assert login_path.stat().st_mode & 0o077 == 0


def test_backup_is_a_working_copy_without_password(tmp_path, online, login_path):
    auth.set_password(login_path, PASSWORD)
    client = online()
    log_in(client)
    post(client, "/giao-dich/them", {"amount": "50k", "category_id": "1", "day": "2026-03-10"})
    response = get(client, "/sao-luu")
    assert "thuchi-2026-03-11.db" in response.headers["Content-Disposition"]
    copy_path = tmp_path / "copy.db"
    copy_path.write_bytes(response.data)
    copy = sqlite3.connect(copy_path)
    assert copy.execute("SELECT amount FROM transactions").fetchall() == [(50_000,)]
    assert {row[0] for row in copy.execute("SELECT name FROM sqlite_master WHERE type = 'table'")} == {
        "categories", "transactions", "plan"}
    copy.close()


def test_online_today_is_vietnam_date(tmp_path, login_path, monkeypatch):
    class FakeDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 1, 31, 18, 0, tzinfo=timezone.utc).astimezone(tz)  # 1 giờ sáng 1/2 ở Việt Nam

    monkeypatch.setattr(app_module, "datetime", FakeDatetime)
    auth.set_password(login_path, PASSWORD)
    client = create_app(tmp_path / "test.db", online=True, login_path=login_path).test_client()
    log_in(client)
    page = get(client, "/").get_data(as_text=True)
    assert "Tháng 2/2026" in page and 'value="2026-02-01"' in page


def test_local_app_has_no_login(tmp_path):
    client = create_app(tmp_path / "test.db").test_client()
    assert client.get("/").status_code == 200
    assert client.get("/dang-nhap").status_code == 404
    assert "Đăng xuất" not in client.get("/ke-hoach").get_data(as_text=True)
