import pytest

from bot.config import parse_admin_ids


def test_parse_admin_ids_deduplicates_and_ignores_spaces():
    assert parse_admin_ids(" 1, 2,2, 3 ") == (1, 2, 3)


@pytest.mark.parametrize("raw", ["", "   ", ","])
def test_parse_admin_ids_allows_empty_value(raw):
    assert parse_admin_ids(raw) == ()


@pytest.mark.parametrize("raw", ["1, x", "0", "-1"])
def test_parse_admin_ids_rejects_invalid_values(raw):
    with pytest.raises(ValueError):
        parse_admin_ids(raw)
