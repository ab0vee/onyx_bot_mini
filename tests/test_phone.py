import pytest

from bot.handlers.client import normalize_contact_phone, normalize_phone


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("8 (900) 123-45-67", "+79001234567"),
        ("+8 (900) 123-45-67", "+79001234567"),
        ("+7 900 123-45-67", "+79001234567"),
        ("9001234567", "+79001234567"),
        ("+375 29 123-45-67", "+375291234567"),
        ("abc", None),
        ("", None),
        ("()", None),
    ],
)
def test_normalize_phone(raw, expected):
    assert normalize_phone(raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("89001234567", "+79001234567"),
        ("79001234567", "+79001234567"),
        ("+79001234567", "+79001234567"),
        ("9001234567", "+79001234567"),
        ("375291234567", "+375291234567"),
        ("0123456789", None),
        ("", None),
    ],
)
def test_normalize_contact_phone(raw, expected):
    assert normalize_contact_phone(raw) == expected
