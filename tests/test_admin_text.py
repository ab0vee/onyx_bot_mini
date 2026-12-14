from bot.handlers.admin import format_created_at, lead_text


def make_lead(**overrides):
    lead = {
        "id": 7,
        "client_id": 100,
        "client_name": "Иван Петров",
        "client_username": "ivan",
        "phone": "+79001234567",
        "car": "Toyota Camry",
        "service": "Полировка",
        "status": "new",
        "assignee_name": None,
        "created_at": "2026-12-11 10:00:00",
        "completed_at": None,
    }
    lead.update(overrides)
    return lead


def test_lead_text_escapes_user_data_and_adds_links():
    text = lead_text(make_lead(client_name="<Иван>", car="Toyota & Co"))

    assert "&lt;Иван&gt;" in text
    assert "Toyota &amp; Co" in text
    assert 'href="tel:+79001234567"' in text
    assert 'href="tg://user?id=100"' in text
    assert "Создана — 11.12.2026 15:00" in text


def test_format_created_at_handles_missing_and_bad_values():
    assert format_created_at(None) == "—"
    assert format_created_at("не дата") == "не дата"
