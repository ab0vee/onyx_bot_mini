import asyncio
import time

from aiogram.exceptions import (
    TelegramBadRequest,
    TelegramForbiddenError,
    TelegramRetryAfter,
)

from bot.db import Database
from bot.notifications import deliver_pending


class FakeBot:
    def __init__(self, error=None):
        self.error = error
        self.sent = []

    async def send_message(self, chat_id, text, reply_markup=None, parse_mode=None):
        if self.error:
            raise self.error
        self.sent.append(chat_id)


def make_db(tmp_path, admins=(10,)):
    db = Database(tmp_path / "onyx.sqlite3")
    db.initialize()
    db.create_lead(
        "submission-key",
        100,
        "Иван Петров",
        "+79001234567",
        "Toyota Camry",
        "Полировка",
        admins,
        username="ivan",
    )
    return db


def deliver(bot, db):
    asyncio.run(deliver_pending(bot, db, (10,)))


def notification_row(db):
    with db.connect() as connection:
        return connection.execute("SELECT * FROM notifications").fetchone()


def test_successful_delivery_marks_notification_sent(tmp_path):
    db = make_db(tmp_path)
    bot = FakeBot()

    deliver(bot, db)

    assert bot.sent == [10]
    assert notification_row(db)["sent_at"] is not None
    assert db.due_notifications((10,)) == []


def test_forbidden_error_marks_notification_failed(tmp_path):
    db = make_db(tmp_path)
    bot = FakeBot(
        TelegramForbiddenError(object(), "Forbidden: bot was blocked by the user")
    )

    deliver(bot, db)

    row = notification_row(db)
    assert row["failed_at"] is not None
    assert db.due_notifications((10,)) == []


def test_transient_error_schedules_retry(tmp_path):
    db = make_db(tmp_path)
    bot = FakeBot(TelegramBadRequest(object(), "Bad Request: internal error"))

    deliver(bot, db)

    row = notification_row(db)
    assert row["failed_at"] is None
    assert row["attempts"] == 1
    assert db.due_notifications((10,)) == []


def test_flood_control_schedules_retry_after_delay(tmp_path):
    db = make_db(tmp_path)
    bot = FakeBot(TelegramRetryAfter(object(), "Too Many Requests", retry_after=42))

    deliver(bot, db)

    row = notification_row(db)
    assert row["failed_at"] is None
    assert row["attempts"] == 1
    assert row["next_attempt"] >= int(time.time()) + 40
    assert db.due_notifications((10,)) == []
