# Thu chi

App web quản lý thu chi cá nhân, viết bằng Python (Flask + SQLite). Có hai cách dùng:

- **Trên máy tính của bạn:** làm theo phần dưới. Số liệu nằm trong một file trên máy, không gửi đi đâu, không cần mật khẩu.
- **Trên mạng, để ghi bằng điện thoại:** làm theo [LEN-MANG.md](LEN-MANG.md). Số liệu nằm trên máy chủ, phải đăng nhập mới xem được.

## Cài đặt trên máy tính

Cần Python 3.10 trở lên.

**Windows**

```
py -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

**macOS, Linux**

```
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

Mở trình duyệt vào <http://127.0.0.1:5050>. Những lần sau chỉ cần bật lại `.venv` (dòng `activate`) rồi chạy `python app.py`.

Muốn xem thử với số liệu mẫu thì chạy `python app.py --demo`. Lệnh này dùng file riêng, không đụng đến dữ liệu thật, và tạo lại số liệu mẫu mỗi lần chạy.

## Cách dùng

1. Vào **Kế hoạch**, điền thu nhập dự kiến và chỉnh tỷ lệ thiết yếu / mong muốn / để dành.
2. Ghi mỗi khoản thu, chi ở **Tổng quan**. Ô số tiền hiểu `50k`, `1tr5`, `1,5 triệu`, `50.000`.
3. Xem ô xanh ở **Tổng quan** để biết mỗi ngày còn tiêu được bao nhiêu.
4. Sau một tháng, quay lại **Kế hoạch** đặt hạn mức cho từng danh mục, dựa vào mức chi trung bình app đã tính.

Tiền chuyển vào sổ tiết kiệm không cần ghi là khoản chi: phần thu chưa tiêu được tính là để dành.

### Số "mỗi ngày còn được tiêu" tính thế nào

```
(thu nhập × (% thiết yếu + % mong muốn) − đã chi trong tháng) ÷ số ngày còn lại, tính cả hôm nay
```

Thu nhập là tiền đã ghi trong tháng. Nếu số đó còn thấp hơn thu nhập dự kiến thì app dùng số dự kiến.

## Sao lưu

Vào **Kế hoạch**, bấm **Tải bản sao lưu**. Toàn bộ dữ liệu nằm trong file `data/thuchi.db`: muốn khôi phục thì tắt app, đổi tên bản sao lưu thành `thuchi.db` rồi chép đè vào đó. Thư mục `data/` đã nằm trong `.gitignore` nên không bị đưa lên GitHub.

## Mã nguồn

| File | Việc |
|---|---|
| `app.py` | Các trang web và form |
| `auth.py` | Mật khẩu và đăng nhập khi ở trên mạng |
| `report.py` | Tính toán cho trang Tổng quan |
| `money.py` | Đọc và hiển thị số tiền |
| `db.py` | Bảng dữ liệu và danh mục có sẵn |
| `demo.py` | Số liệu mẫu |

Chạy kiểm thử:

```
pip install -r requirements-dev.txt
python -m pytest
```
