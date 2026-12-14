import asyncio
import base64
import io
import logging
import re
import time
from contextlib import asynccontextmanager
from pathlib import Path

from aiogram.utils.web_app import safe_parse_webapp_init_data
from aiohttp import web
from PIL import Image

from .catalog import SERVICES
from .config import Config
from .db import Database, RecentLeadError
from .handlers.admin import status_label
from .handlers.client import normalize_phone, valid_name

ASSETS = Path(__file__).with_name("web")
MAX_SESSION_AGE = 3600
log = logging.getLogger(__name__)


def telegram_user(request, token):
    raw = request.headers.get("X-Telegram-Init-Data", "")
    try:
        data = safe_parse_webapp_init_data(token, raw)
        age = time.time() - data.auth_date.timestamp()
        if data.user and data.user.id > 0 and not data.user.is_bot and -30 <= age <= MAX_SESSION_AGE:
            return data.user
    except (ValueError, TypeError, OverflowError):
        pass
    raise web.HTTPUnauthorized(text="Откройте приложение заново через бота в Telegram.")


def prepare_photo(encoded):
    try:
        raw = base64.b64decode(encoded, validate=True)
        with Image.open(io.BytesIO(raw), formats=["JPEG"]) as image:
            if max(image.size) > 2000 or max(image.size) > 20 * min(image.size):
                raise ValueError
            output = io.BytesIO()
            image.convert("RGB").save(output, "JPEG", quality=86)
            return output.getvalue()
    except (OSError, ValueError, Image.DecompressionBombError):
        raise web.HTTPBadRequest(text="Выберите другое фото автомобиля.") from None


def client_card(lead):
    return {
        "id": lead["id"],
        "service": lead["service"],
        "car": lead["car"],
        "name": lead["client_name"],
        "phone": lead["phone"],
        "status": status_label(lead),
        "cancelled": bool(lead["cancelled_at"]),
        "completed": bool(lead["completed_at"]),
        "image": bool(lead["has_photo"]),
    }


def create_web_app(config: Config, db: Database):
    @web.middleware
    async def protect_api(request, handler):
        if request.path.startswith("/api/"):
            try:
                response = await handler(request)
            except web.HTTPException as error:
                response = web.json_response({"error": error.text}, status=error.status)
            response.headers["Cache-Control"] = "no-store"
        else:
            response = await handler(request)
            response.headers["Cache-Control"] = "no-cache"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    app = web.Application(client_max_size=3 * 1024 * 1024, middlewares=[protect_api])

    async def index(request):
        return web.FileResponse(ASSETS / "index.html")

    async def list_orders(request):
        user = telegram_user(request, config.token)
        leads = db.client_leads(user.id)
        return web.json_response([client_card(lead) for lead in leads])

    async def submit_order(request):
        user = telegram_user(request, config.token)
        if not config.admin_ids:
            raise web.HTTPServiceUnavailable(text="Приём заявок временно закрыт.")
        if request.content_type != "application/json":
            raise web.HTTPBadRequest(text="Ожидается заявка в формате JSON.")
        try:
            payload = await request.json()
        except ValueError:
            raise web.HTTPBadRequest(text="Не удалось прочитать заявку.") from None
        if not isinstance(payload, dict) or not all(
            isinstance(payload.get(key, ""), str) for key in ("key", "name", "phone", "car", "photo")
        ):
            raise web.HTTPBadRequest(text="Проверьте данные заявки.")
        key = payload.get("key", "")
        service_id = payload.get("service")
        if type(service_id) is not int or service_id not in SERVICES or not re.fullmatch("[a-f0-9]{32}", key):
            raise web.HTTPBadRequest(text="Выберите услугу заново.")
        name = " ".join(payload.get("name", "").split())
        car = " ".join(payload.get("car", "").split())
        phone = normalize_phone(payload.get("phone", ""))
        if not valid_name(name) or not phone or not 2 <= len(car) <= 100 or not car.isprintable():
            raise web.HTTPBadRequest(text="Проверьте имя, фамилию, автомобиль и телефон.")
        photo = None
        if payload.get("photo"):
            photo = await asyncio.to_thread(prepare_photo, payload["photo"])
        try:
            lead_id = db.create_lead(
                f"app:{user.id}:{key}", user.id, name, phone, car, SERVICES[service_id],
                config.admin_ids, username=user.username, photo=photo, limit_frequency=True,
            )
        except RecentLeadError:
            raise web.HTTPTooManyRequests(text="Заявка уже отправлена. Подождите минуту или откройте «Мои заявки».") from None
        lead = db.lead(lead_id)
        if lead is None:
            raise web.HTTPNotFound(text="Заявка была удалена. Обновите список заявок.")
        return web.json_response(client_card(lead))

    async def cancel_order(request):
        user = telegram_user(request, config.token)
        number = request.match_info["number"]
        if not re.fullmatch("[1-9][0-9]{0,17}", number):
            raise web.HTTPNotFound(text="Заявка не найдена.")
        if not config.admin_ids:
            raise web.HTTPServiceUnavailable(text="Отмена временно недоступна. Свяжитесь со студией.")
        lead = db.cancel_lead(int(number), user.id, config.admin_ids)
        if lead is None:
            raise web.HTTPNotFound(text="Заявка не найдена.")
        if lead["completed_at"]:
            raise web.HTTPConflict(text="Визит уже завершён. Обновите список заявок.")
        return web.json_response({"id": lead["id"], "status": status_label(lead)})

    app.router.add_get("/", index)
    app.router.add_static("/assets/", ASSETS / "assets")
    app.router.add_get("/api/orders", list_orders)
    app.router.add_post("/api/orders", submit_order)
    app.router.add_post("/api/orders/{number}/cancel", cancel_order)
    return app


@asynccontextmanager
async def serve_miniapp(config, db):
    if not config.mini_app_url:
        yield
        return
    runner = web.AppRunner(create_web_app(config, db), access_log=None)
    await runner.setup()
    try:
        await web.TCPSite(runner, "127.0.0.1", config.mini_app_port).start()
        log.info("Mini App слушает 127.0.0.1:%s", config.mini_app_port)
        yield
    finally:
        await runner.cleanup()
