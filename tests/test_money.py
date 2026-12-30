import pytest

from money import fold, format_short, format_vnd, parse_vnd


@pytest.mark.parametrize("text, expected", [
    ("50000", 50_000),
    ("50.000", 50_000),
    ("1,500,000", 1_500_000),
    ("50k", 50_000),
    ("50 K", 50_000),
    ("35 nghìn", 35_000),
    ("35 ngàn", 35_000),
    ("1.5tr", 1_500_000),
    ("1,5 triệu", 1_500_000),
    ("0.500tr", 500_000),
    ("1tr5", 1_500_000),
    ("1tr250", 1_250_000),
    ("1tr05", 1_050_000),
    ("2k5", 2_500),
    ("2 tỷ", 2_000_000_000),
    ("1.500k", 1_500_000),
    ("1.500.000 ₫", 1_500_000),
    ("20.000đ", 20_000),
])
def test_parse_vnd(text, expected):
    assert parse_vnd(text) == expected


@pytest.mark.parametrize("text", [
    "", "abc", "-50k", "0", "0k", "1.5", "50.00", "1.5tr5", "1.234,5",
    "0.0001k", "99999999999999", "50k 20k", "1e5", "٥٠",
])
def test_parse_vnd_rejects(text):
    with pytest.raises(ValueError):
        parse_vnd(text)


@pytest.mark.parametrize("amount", [1, 999, 1_500_000, 12_345_678])
def test_formatted_amount_can_be_read_back(amount):
    assert parse_vnd(format_vnd(amount)) == amount


def test_format():
    assert format_vnd(-1_500_000) == "−1.500.000\u00a0₫"
    assert [format_short(n) for n in (500, 85_000, 999_600, 1_250_000, 15_000_000, 2_000_000_000)] == [
        "500đ", "85k", "1tr", "1,25tr", "15tr", "2\u00a0tỷ"]


def test_fold():
    assert fold("Đi chợ, Ăn uống") == "di cho, an uong"
