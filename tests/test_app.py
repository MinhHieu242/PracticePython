from datetime import date

import pytest

import db
import demo
from app import create_app

TODAY = date(2026, 3, 11)


@pytest.fixture
def path(tmp_path):
    return tmp_path / "test.db"


@pytest.fixture
def client(path):
    return create_app(path, today=TODAY).test_client()


def query(path, sql):
    conn = db.connect(path)
    try:
        return [tuple(row) for row in conn.execute(sql)]
    finally:
        conn.close()


def category_id(path, name):
    return next(i for i, n in query(path, "SELECT id, name FROM categories") if n == name)


def add(client, path, amount="50k", category="Đi lại", day="2026-03-10", note=""):
    return client.post("/giao-dich/them", data={
        "amount": amount, "category_id": category_id(path, category), "day": day, "note": note})


def test_empty_app_opens(client):
    for url in ("/", "/?thang=2026-02", "/giao-dich", "/giao-dich?thang=tat-ca", "/giao-dich/them", "/ke-hoach"):
        assert client.get(url).status_code == 200, url


def test_demo_data_opens(path):
    demo.build(path, TODAY)
    client = create_app(path, today=TODAY).test_client()
    for url in ("/", "/?thang=2026-02", "/giao-dich?thang=tat-ca", "/ke-hoach", "/giao-dich.csv"):
        assert client.get(url).status_code == 200, url


def test_add_edit_delete(client, path):
    assert add(client, path, "1tr5", note="Xăng").location == "/?thang=2026-03"
    assert query(path, "SELECT day, amount, note FROM transactions") == [("2026-03-10", 1_500_000, "Xăng")]

    page = client.get("/giao-dich/1").get_data(as_text=True)
    assert "1.500.000\u00a0₫" in page
    client.post("/giao-dich/1", data={
        "amount": "1.500.000 ₫", "category_id": category_id(path, "Lương"), "day": "2026-02-01", "note": ""})
    assert query(path, "SELECT day, amount, note FROM transactions") == [("2026-02-01", 1_500_000, "")]

    client.post("/giao-dich/1/xoa")
    assert query(path, "SELECT * FROM transactions") == []


@pytest.mark.parametrize("bad", [
    {"amount": "abc"}, {"amount": "-5k"}, {"day": "2026-02-30"}, {"day": ""}, {"category_id": "999"}, {"category_id": ""},
])
def test_bad_transaction_is_not_saved_and_keeps_input(client, path, bad):
    data = {"amount": "50k", "category_id": "1", "day": "2026-03-10", "note": "ghi chú của tôi", **bad}
    response = client.post("/giao-dich/them", data=data)
    assert response.status_code == 400
    assert "ghi chú của tôi" in response.get_data(as_text=True)
    assert query(path, "SELECT * FROM transactions") == []


def test_search_ignores_accents_and_case(client, path):
    add(client, path, note="Đổ xăng")
    add(client, path, note="Gửi xe")
    page = client.get("/giao-dich?q=do+XANG").get_data(as_text=True)
    assert "Đổ xăng" in page and "Gửi xe" not in page


def test_note_is_escaped(client, path):
    add(client, path, note="<script>alert(1)</script>")
    for url in ("/", "/giao-dich"):
        assert "<script>alert(1)" not in client.get(url).get_data(as_text=True)


def test_csv(client, path):
    add(client, path, "50k", note="Xe, buýt")
    add(client, path, "10tr", category="Lương")
    raw = client.get("/giao-dich.csv?thang=2026-03").data
    assert raw.startswith(b"\xef\xbb\xbf")
    assert raw.decode("utf-8-sig").splitlines()[1:] == [
        "2026-03-10,Thu nhập,Lương,10000000,",
        '2026-03-10,Thiết yếu,Đi lại,-50000,"Xe, buýt"',
    ]


def test_plan(client, path):
    client.post("/ke-hoach", data={"expected_income": "15tr", "need_percent": "60", "want_percent": "20"})
    assert query(path, "SELECT expected_income, need_percent, want_percent FROM plan") == [(15_000_000, 60, 20)]
    for need, want in (("80", "30"), ("-1", "20"), ("", "20"), ("1.5", "20")):
        bad = client.post("/ke-hoach", data={"expected_income": "", "need_percent": need, "want_percent": want})
        assert bad.status_code == 400
    assert query(path, "SELECT need_percent FROM plan") == [(60,)]


def test_limits_save_all_or_nothing(client, path):
    travel, shopping = category_id(path, "Đi lại"), category_id(path, "Mua sắm")
    client.post("/ke-hoach/han-muc", data={f"limit_{travel}": "900k"})
    bad = client.post("/ke-hoach/han-muc", data={f"limit_{travel}": "1tr", f"limit_{shopping}": "abc"})
    assert bad.status_code == 400
    limits = "SELECT monthly_limit FROM categories WHERE monthly_limit IS NOT NULL"
    assert query(path, limits) == [(900_000,)]
    client.post("/ke-hoach/han-muc", data={f"limit_{travel}": ""})
    assert query(path, limits) == []


def test_deleting_category_keeps_transactions(client, path):
    add(client, path, category="Đi lại")
    travel, shopping, salary = (category_id(path, n) for n in ("Đi lại", "Mua sắm", "Lương"))

    for move_to in ("", salary, travel):  # chưa chọn, khác loại, hoặc chọn chính nó
        client.post(f"/danh-muc/{travel}/xoa", data={"move_to": move_to})
        assert query(path, "SELECT category_id FROM transactions") == [(travel,)]

    client.post(f"/danh-muc/{travel}/xoa", data={"move_to": shopping})
    assert query(path, "SELECT category_id FROM transactions") == [(shopping,)]
    assert client.get(f"/danh-muc/{travel}").status_code == 404


def test_categories(client, path):
    client.post("/danh-muc/them", data={"name": "Thú cưng", "kind": "want"})
    pet = category_id(path, "Thú cưng")
    assert client.post("/danh-muc/them", data={"name": "Thú cưng", "kind": "need"}).status_code == 400
    assert client.post(f"/danh-muc/{pet}", data={"name": "Mèo", "kind": "income"}).status_code == 400
    assert client.post(f"/danh-muc/{pet}", data={"name": "Mua sắm", "kind": "want"}).status_code == 400
    client.post(f"/danh-muc/{pet}", data={"name": "Mèo", "kind": "need"})
    assert query(path, f"SELECT name, kind FROM categories WHERE id = {pet}") == [("Mèo", "need")]


def test_other_sites_cannot_use_the_app(client, path):
    data = {"amount": "50k", "category_id": "1", "day": "2026-03-10"}
    for origin in ("https://evil.example", "null"):
        assert client.post("/giao-dich/them", data=data, headers={"Origin": origin}).status_code == 403
    assert client.get("/", headers={"Host": "evil.example"}).status_code == 400
    assert query(path, "SELECT * FROM transactions") == []
    assert client.post("/giao-dich/them", data=data, headers={"Origin": "http://localhost"}).status_code == 302


@pytest.mark.parametrize("url", ["/?thang=abc", "/?thang=2026-13", "/?thang=0001-01", "/giao-dich?thang=9999-12", "/giao-dich/5"])
def test_bad_links_are_404(client, url):
    assert client.get(url).status_code == 404
