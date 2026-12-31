# Đưa app lên mạng để dùng trên điện thoại

Hướng dẫn này dùng [PythonAnywhere](https://www.pythonanywhere.com) vì gói miễn phí của họ giữ được file dữ liệu. Nhiều nơi miễn phí khác (như Render) xóa file mỗi lần khởi động lại, nên sẽ mất hết số liệu.

Cần biết trước khi làm:

- Số liệu sẽ nằm trên máy chủ của PythonAnywhere, được bảo vệ bằng mật khẩu bạn đặt ở bước 2.
- Gói miễn phí cho một trang web và 512 MB, thừa sức chứa sổ thu chi nhiều năm.
- **Mỗi tháng phải vào bấm gia hạn một lần** (xem mục Gia hạn). Quên thì trang tạm ngừng chạy, bấm lại là chạy tiếp.

Tên nút có thể khác đôi chút nếu PythonAnywhere đổi giao diện.

## 1. Tạo tài khoản

Vào PythonAnywhere, đăng ký gói miễn phí (Beginner). Tên đăng nhập sẽ thành địa chỉ app: chọn `tenban` thì địa chỉ là `https://tenban.pythonanywhere.com`.

## 2. Tải app về máy chủ và đặt mật khẩu

Vào thẻ **Consoles**, mở **Bash**, rồi chạy lần lượt:

```
git clone https://github.com/MinhHieu242/PracticePython
cd PracticePython
mkvirtualenv thuchi --python=python3.13
pip install -r requirements.txt
python auth.py
```

Lệnh cuối hỏi mật khẩu cho app, ít nhất 10 ký tự. Ai biết địa chỉ cũng mở được trang đăng nhập, nên hãy đặt mật khẩu dài và không dùng lại từ chỗ khác. Lúc gõ màn hình không hiện gì là bình thường.

## 3. Tạo trang web

1. Vào thẻ **Web**, bấm **Add a new web app**.
2. Chọn **Manual configuration** (không chọn Flask), rồi chọn **Python 3.13** cho khớp với bước 2.
3. Ở mục **Virtualenv**, điền `thuchi`.
4. Ở mục **Code**, bấm vào đường dẫn **WSGI configuration file**. Xóa hết nội dung có sẵn, dán đoạn dưới đây, đổi `tenban` thành tên đăng nhập của bạn rồi bấm **Save**:

```python
import sys

sys.path.insert(0, "/home/tenban/PracticePython")

from app import create_app

application = create_app(online=True)
```

5. Quay lại thẻ **Web**, ở mục **Security** bật **Force HTTPS**. Thiếu bước này thì đăng nhập có thể báo lỗi.
6. Bấm nút **Reload** màu xanh ở đầu trang.

Mở `https://tenban.pythonanywhere.com`, bạn sẽ thấy trang đăng nhập.

## 4. Thêm vào màn hình điện thoại

Mở địa chỉ trên bằng điện thoại và đăng nhập, sau đó:

- **iPhone (Safari):** bấm nút Chia sẻ, chọn **Thêm vào MH chính**. Lần đầu mở từ biểu tượng này có thể phải đăng nhập lại.
- **Android (Chrome):** bấm menu ba chấm, chọn **Thêm vào màn hình chính**.

App nhớ đăng nhập 90 ngày kể từ lần mở gần nhất.

## Chuyển số liệu đã ghi trên máy tính

Nếu trước đó bạn đã dùng app trên máy tính, làm việc này ngay sau khi cài, trước khi ghi gì trên mạng, vì file mới sẽ đè lên file cũ:

1. Trên máy tính, tắt app rồi tìm file `data/thuchi.db`.
2. Trên PythonAnywhere, vào thẻ **Files**, mở thư mục `PracticePython/data` và tải file đó lên.
3. Vào thẻ **Web**, bấm **Reload**.

Từ đó chỉ nên ghi trên mạng. Bản trên máy tính và bản trên mạng là hai sổ riêng, không tự đồng bộ.

## Gia hạn và sao lưu mỗi tháng

1. Vào thẻ **Web** của PythonAnywhere, bấm nút gia hạn (**Run until 1 month from today**).
2. Trong app, vào **Kế hoạch**, bấm **Tải bản sao lưu**.

Khi cần khôi phục, đổi tên file sao lưu thành `thuchi.db` rồi tải lên như mục trên.

## Đổi mật khẩu, quên mật khẩu, mất điện thoại

Mở Bash và chạy:

```
workon thuchi
cd ~/PracticePython
python auth.py
```

Đổi xong thì mọi thiết bị đều bị đăng xuất. Lệnh này cũng mở khóa ngay nếu app đang chặn do thử sai nhiều lần (10 lần trong 15 phút).

## Cập nhật khi code có thay đổi

```
workon thuchi
cd ~/PracticePython
git pull
pip install -r requirements.txt
```

Rồi vào thẻ **Web** bấm **Reload**. Số liệu nằm trong thư mục `data/` nên không bị ảnh hưởng.

## Khi trang báo lỗi

- **"Chưa đặt mật khẩu":** chạy lại `python auth.py` như trên.
- **"Forbidden" khi đăng nhập:** bạn đang mở bằng `http://`. Bật Force HTTPS rồi mở lại bằng `https://`.
- **"Something went wrong":** vào thẻ **Web**, mở **Error log** và đọc các dòng cuối. Hay gặp nhất là chưa đổi `tenban` trong file WSGI, hoặc chưa điền `thuchi` ở mục Virtualenv.
