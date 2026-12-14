import asyncio
import logging
import sys
from pathlib import Path

from aiogram import Bot, Dispatcher, F, Router
from aiogram.exceptions import (
    TelegramAPIError,
    TelegramConflictError,
    TelegramUnauthorizedError,
)
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.memory import SimpleEventIsolation
from aiogram.types import BotCommand, BotCommandScopeAllPrivateChats, MenuButtonCommands, MenuButtonWebApp, WebAppInfo
from aiogram.utils.token import TokenValidationError

if __name__ == "__main__" and not __package__:
    # Give relative imports their package context when an editor runs this file directly.
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    __package__ = "bot"

from .config import Config
from .db import Database
from .handlers import admin, client
from .keyboards import main_menu
from .miniapp import serve_miniapp
from .notifications import run_notifications

logger = logging.getLogger(__name__)

PRIVATE_COMMANDS = [
    BotCommand(command="start", description="🏠 Главное меню"),
    BotCommand(command="apply", description="📝 Оставить заявку"),
    BotCommand(command="services", description="🧽 Услуги"),
    BotCommand(command="works", description="📸 Наши работы"),
    BotCommand(command="map", description="📍 Мы на карте"),
    BotCommand(command="contacts", description="📞 Контакты"),
    BotCommand(command="cancel", description="✖️ Отменить форму"),
]


async def configure_menu(bot: Bot, config: Config):
    try:
        await bot.set_my_commands(PRIVATE_COMMANDS, scope=BotCommandScopeAllPrivateChats())
    except TelegramAPIError as error:
        logger.warning("Не удалось настроить команды бота: %s", error)
    try:
        menu = MenuButtonCommands()
        if config.mini_app_url:
            menu = MenuButtonWebApp(text="Открыть", web_app=WebAppInfo(url=config.mini_app_url))
        await bot.set_chat_menu_button(menu_button=menu)
    except TelegramAPIError as error:
        logger.warning("Не удалось настроить кнопку меню: %s", error)


def create_dispatcher():
    dispatcher = Dispatcher(events_isolation=SimpleEventIsolation())
    dispatcher.startup.register(configure_menu)
    fallback = Router()
    fallback.message.filter(F.chat.type == "private")

    @fallback.message()
    async def unknown_message(message, state: FSMContext, config: Config):
        if await state.get_state() is not None:
            await message.answer("Форма ещё активна. Завершите её или отправьте /cancel.")
        else:
            await message.answer(
                "Не понял сообщение. Воспользуйтесь меню:", reply_markup=main_menu(config.mini_app_url)
            )

    @fallback.callback_query()
    async def unavailable(callback):
        await callback.answer("Действие недоступно.", show_alert=True)

    dispatcher.include_routers(admin.router, client.router, fallback)
    return dispatcher


async def main():
    try:
        config = Config.load()
        bot = Bot(config.token)
    except TokenValidationError:
        raise SystemExit("Проверьте BOT_TOKEN в .env.") from None
    except ValueError as error:
        raise SystemExit(str(error)) from None
    if not config.admin_ids:
        logger.warning("ADMIN_IDS пуст. Настройте получателей, чтобы открыть приём заявок.")
    db = Database(config.db_path)
    db.initialize()
    dispatcher = create_dispatcher()
    async with bot, serve_miniapp(config, db):
        async with asyncio.TaskGroup() as tasks:
            worker = tasks.create_task(run_notifications(bot, db, config.admin_ids))
            try:
                await dispatcher.start_polling(
                    bot, config=config, db=db, close_bot_session=False, handle_as_tasks=False
                )
            except TelegramUnauthorizedError:
                raise SystemExit("BOT_TOKEN недействителен. Получите новый токен у @BotFather.") from None
            except TelegramConflictError:
                raise SystemExit("Похоже, бот уже запущен в другом экземпляре. Остановите его.") from None
            finally:
                worker.cancel()


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    asyncio.run(main())
