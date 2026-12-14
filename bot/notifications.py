import asyncio
import logging

from aiogram.exceptions import TelegramAPIError, TelegramForbiddenError, TelegramRetryAfter

from .handlers.admin import send_lead

log = logging.getLogger(__name__)

MAX_ATTEMPTS = 8
PERMANENT_ERROR_MARKERS = (
    "bot was blocked",
    "bot was kicked",
    "chat not found",
    "user is deactivated",
    "bot can't initiate conversation",
    "peer_id_invalid",
)


def _is_permanent_error(error: TelegramAPIError) -> bool:
    if isinstance(error, TelegramForbiddenError):
        return True
    message = str(error).lower()
    return any(marker in message for marker in PERMANENT_ERROR_MARKERS)


async def deliver_pending(bot, db, admin_ids):
    for lead in db.due_notifications(admin_ids):
        lead_id = lead["id"]
        admin_id = lead["admin_id"]
        event = lead["event"]
        current = db.lead(lead_id)
        if current is None or (event == "new" and current["cancelled_at"]):
            continue
        heading = "❌ Клиент отменил заявку" if event == "cancelled" else "🔔 Новая заявка на детейлинг"
        try:
            await send_lead(bot, admin_id, current, db, heading + "\n\n")
        except TelegramRetryAfter as error:
            log.warning(
                "Лимит Telegram для администратора %s, повтор через %s с",
                admin_id,
                error.retry_after,
            )
            db.notification_retry(lead_id, admin_id, error.retry_after, event)
        except TelegramAPIError as error:
            attempts = lead["attempts"] + 1
            if _is_permanent_error(error) or attempts >= MAX_ATTEMPTS:
                log.warning(
                    "Уведомление о заявке №%s для администратора %s не будет доставлено (%s)",
                    lead_id,
                    admin_id,
                    type(error).__name__,
                )
                db.notification_failed(lead_id, admin_id, event)
            else:
                delay = min(3600, 30 * 2 ** min(lead["attempts"], 7))
                log.warning(
                    "Не отправлено уведомление о заявке №%s для администратора %s "
                    "(%s), повтор через %s с",
                    lead_id,
                    admin_id,
                    type(error).__name__,
                    delay,
                )
                db.notification_retry(lead_id, admin_id, delay, event)
        else:
            db.notification_sent(lead_id, admin_id, event)


async def run_notifications(bot, db, admin_ids):
    while True:
        try:
            await deliver_pending(bot, db, admin_ids)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("Ошибка в обработчике уведомлений")
        await asyncio.sleep(2)
