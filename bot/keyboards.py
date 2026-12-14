from aiogram.filters.callback_data import CallbackData
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo

from .catalog import SERVICES

INSTAGRAM_URL = "https://www.instagram.com/onyx.detail.orsk?avpt=MTBmbHFuaXhoMGJoOQ=="


class ServiceButton(CallbackData, prefix="service"):
    action: str
    service_id: int


class LeadButton(CallbackData, prefix="lead"):
    action: str
    lead_id: int


def button(label, data):
    return InlineKeyboardButton(
        text=label, callback_data=data.pack() if isinstance(data, CallbackData) else data
    )


def keyboard(*rows):
    return InlineKeyboardMarkup(inline_keyboard=list(rows))


def works_link():
    return InlineKeyboardButton(text="📸 Наши работы", url=INSTAGRAM_URL)


def main_menu_button():
    return button("🏠 В главное меню", "menu")


def main_menu(mini_app_url=""):
    rows = [
        [button("📝 Оставить заявку", "catalog:apply")],
        [button("🧽 Услуги", "catalog:view"), works_link()],
        [button("📍 Мы на карте", "location"), button("📞 Контакты", "contacts")],
    ]
    if mini_app_url:
        rows.insert(0, [InlineKeyboardButton(text="Открыть Onyx Detail", web_app=WebAppInfo(url=mini_app_url))])
    return keyboard(*rows)


def service_menu(action, back="menu"):
    items = [
        button(name, ServiceButton(action=action, service_id=service_id))
        for service_id, name in SERVICES.items()
    ]
    rows = [items[index:index + 2] for index in range(0, len(items), 2)]
    rows.append([button("Назад", back)])
    return keyboard(*rows)
