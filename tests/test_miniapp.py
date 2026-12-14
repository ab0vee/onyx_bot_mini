import asyncio
import base64
import hashlib
import hmac
import io
import json
import time
from unittest.mock import AsyncMock
from urllib.parse import urlencode

from aiohttp.test_utils import TestClient, TestServer
from PIL import Image

from bot.__main__ import configure_menu
from bot.config import Config
from bot.db import Database
from bot.handlers.admin import lead_buttons, status_label
from bot.keyboards import main_menu
from bot.miniapp import create_web_app
from bot.notifications import deliver_pending

TOKEN = "test-token"
ADMINS = (10, 11)


def headers(client_id, age=0):
    fields = {
        "auth_date": str(int(time.time()) - age),
        "user": json.dumps({"id": client_id, "first_name": "Иван", "username": "ivan"}),
        "query_id": "test",
    }
    data = "\n".join(f"{key}={value}" for key, value in sorted(fields.items()))
    secret = hmac.digest(b"WebAppData", TOKEN.encode(), hashlib.sha256)
    fields["hash"] = hmac.digest(secret, data.encode(), hashlib.sha256).hex()
    return {"X-Telegram-Init-Data": urlencode(fields)}


def test_miniapp_and_notifications(tmp_path):
    async def scenario():
        db = Database(tmp_path / "test.sqlite3")
        db.initialize()
        config = Config(TOKEN, ADMINS, db.path, "https://studio.example")
        bot = AsyncMock()
        await configure_menu(bot, config)
        assert bot.set_chat_menu_button.call_args.kwargs["menu_button"].web_app.url == config.mini_app_url
        assert main_menu(config.mini_app_url).inline_keyboard[0][0].web_app.url == config.mini_app_url
        photo = io.BytesIO()
        Image.new("RGB", (200, 150)).save(photo, "JPEG")
        order = {
            "key": "1" * 32, "service": 1, "name": "Иван Петров",
            "car": "BMW X5", "phone": "89001234567", "client_id": 999,
            "photo": base64.b64encode(photo.getvalue()).decode(),
        }
        async with TestClient(TestServer(create_web_app(config, db))) as web:
            path = "/api/orders"
            for invalid in ({}, headers(100, 3700), headers(100, -500), {"X-Telegram-Init-Data": "bad"}):
                assert (await web.get(path, headers=invalid)).status == 401
            assert (await web.get("/.env")).status == 404
            assert (await web.get("/assets/app.js")).status == 200
            assert (await web.post(path, headers=headers(100), json={**order, "photo": "broken"})).status == 400
            for _ in range(2):
                response = await web.post(path, headers=headers(100), json=order)
                assert response.status == 200
                assert (await response.json())["id"] == 1
            assert (await web.post(path, headers=headers(100), json={**order, "key": "2"*32})).status == 429
            assert db.lead(1)["client_id"] == 100
            assert db.lead(1)["phone"] == "+79001234567"
            assert await (await web.get(path, headers=headers(999))).json() == []
            cancel = path + "/1/cancel"
            assert (await web.post(cancel, headers=headers(999))).status == 404
            await deliver_pending(bot, db, ADMINS)
            assert bot.send_photo.await_count == 2
            assert db.claim(1, 10, "Мария")
            for _ in range(2):
                assert (await web.post(cancel, headers=headers(100))).status == 200
                db.initialize()
                await deliver_pending(bot, db, ADMINS)
            assert [call.args[0] for call in bot.send_message.await_args_list] == list(ADMINS)
            for call in bot.send_message.await_args_list:
                assert "Клиент отменил заявку" in call.args[1] and "BMW X5" in call.args[1]
                assert "Иван Петров" in call.args[1] and "Полировка" in call.args[1]
            assert not db.resolve(1, 10, "agreed")
            assert not db.claim(1, 10, "Мария")
            assert len(lead_buttons(db.lead(1), 10).inline_keyboard) == 2
            results = await (await web.get(path, headers=headers(100))).json()
            assert len(results) == 1 and results[0]["cancelled"]
            assert "assignee_name" not in results[0]
            assert db.delete_lead(1) and db.photo(1) is None

    asyncio.run(scenario())


def test_cancellation_race_and_completed_order(tmp_path):
    db = Database(tmp_path / "test.sqlite3")
    db.initialize()
    for key in ("first", "second"):
        lead_id = db.create_lead(key, 123, "Лев Тестов", "+79001234567", "BMW", "Полировка", ADMINS)
        assert db.claim(lead_id, 10, "Мария")
        assert db.resolve(lead_id, 10, "agreed")
    assert db.complete_lead(2, 10)
    assert status_label(db.cancel_lead(2, 123, ADMINS)) == "Завершена"
    assert status_label(db.cancel_lead(1, 123, ADMINS)) == "Отменена клиентом"
    assert not db.complete_lead(1, 10)
    db.notification_sent(1, 10, "new")
    db.notification_retry(1, 11, 3600, "new")
    db.notification_failed(1, 11, "new")
    assert sorted((row["id"], row["event"]) for row in db.due_notifications(ADMINS)) == [
        (1, "cancelled"), (1, "cancelled"), (2, "new"), (2, "new"),
    ]
