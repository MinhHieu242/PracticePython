"""Đọc và hiển thị tiền Việt. Trong app, tiền luôn là số nguyên, đơn vị đồng."""

import re
import unicodedata

UNITS = {
    "k": 1_000, "nghin": 1_000, "ngan": 1_000,
    "tr": 1_000_000, "trieu": 1_000_000,
    "ty": 1_000_000_000,
}
MAX_AMOUNT = 1_000_000_000_000  # 1.000 tỷ, đủ chặn trường hợp gõ dư số 0

_PATTERN = re.compile(
    r"(?P<number>[0-9]+(?:[.,][0-9]+)*)"
    r"(?:(?P<unit>k|nghin|ngan|trieu|tr|ty)(?P<tail>[0-9]{1,3})?)?"
    r"(?:d|dong|vnd)?"
)


def fold(text):
    """Bỏ dấu và viết thường, để tìm "an sang" ra được "Ăn sáng"."""
    decomposed = unicodedata.normalize("NFD", text.lower().replace("đ", "d"))
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def parse_vnd(text):
    """Đổi chữ người dùng gõ thành số đồng.

    Hiểu được: 50000, 50.000, 50k, 1.5tr, 1,5 triệu, 1tr5, 2 tỷ.
    Sau dấu chấm/phẩy mà có đúng 3 chữ số thì đó là dấu ngăn hàng nghìn.
    Không hiểu thì báo ValueError, không đoán.
    """
    cleaned = re.sub(r"\s", "", fold(text)).replace("₫", "d")
    match = _PATTERN.fullmatch(cleaned)
    if not match:
        raise ValueError("Không đọc được số tiền. Thử nhập như 50k, 1tr5 hoặc 50.000.")

    unit = UNITS.get(match["unit"], 1)
    whole, fraction = _split_number(match["number"], has_unit=bool(match["unit"]))
    if match["tail"]:  # kiểu "1tr5": phần sau đơn vị là số lẻ
        if fraction:
            raise ValueError("Số tiền bị thừa phần lẻ. Thử nhập như 1tr5 hoặc 1,5tr.")
        fraction = match["tail"]

    amount, remainder = divmod(int(whole + fraction) * unit, 10 ** len(fraction))
    if remainder:
        raise ValueError("Số tiền phải chẵn đến 1 đồng.")
    if amount <= 0:
        raise ValueError("Số tiền phải lớn hơn 0.")
    if amount > MAX_AMOUNT:
        raise ValueError("Số tiền quá lớn, bạn kiểm tra lại số 0 nhé.")
    return amount


def _split_number(number, has_unit):
    """Tách thành (phần nguyên, phần lẻ), đều là chuỗi chữ số."""
    groups = re.split(r"[.,]", number)
    separators = set(re.findall(r"[.,]", number))
    if len(groups) == 1:
        return number, ""
    is_thousands = (
        len(separators) == 1
        and len(groups[0]) <= 3
        and groups[0].strip("0")
        and all(len(g) == 3 for g in groups[1:])
    )
    if is_thousands:
        return "".join(groups), ""
    if len(groups) == 2 and has_unit:
        return groups[0], groups[1]
    raise ValueError("Không rõ dấu chấm/phẩy trong số tiền. Thử nhập như 50.000 hoặc 1,5tr.")


def format_vnd(amount):
    """1500000 -> '1.500.000 ₫'"""
    sign = "−" if amount < 0 else ""
    return f"{sign}{abs(amount):,}".replace(",", ".") + "\u00a0₫"


def format_short(amount):
    """1500000 -> '1,5tr', dùng cho nhãn biểu đồ và chỗ chật."""
    sign, n = ("−" if amount < 0 else ""), abs(amount)
    if n < 1_000:
        return f"{sign}{n}đ"
    if n < 999_500:
        value, suffix = n / 1_000, "k"
        digits = 0
    elif n < 999_500_000:
        value, suffix = n / 1_000_000, "tr"
        digits = 2 if n < 10_000_000 else 1
    else:
        value, suffix = n / 1_000_000_000, "\u00a0tỷ"
        digits = 2
    number = f"{value:.{digits}f}"
    if "." in number:
        number = number.rstrip("0").rstrip(".")
    return sign + number.replace(".", ",") + suffix
