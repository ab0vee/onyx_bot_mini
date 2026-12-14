from datetime import datetime, timedelta, timezone
from html import escape

from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, Filter
from aiogram.fsm.context import FSMContext
from aiogram.types import BufferedInputFile

from ..config import Config
from ..db import Database
from ..keyboards import LeadButton, button, keyboard
from ..ui import close_form

router = Router()
router.message.filter(F.chat.type == "private")
router.callback_query.filter(F.message.chat.type == "private")

STATUS = {
    "new": "Новая",
    "working": "В работе",
    "agreed": "Визит согласован",
    "unreachable": "Не дозвонились",
}

LEAD_TIMEZONE = timezone(timedelta(hours=5))

ADMIN_INTRO = (
    "Краткая инструкция\n\n"
    "1. Откройте «Заявки» или уведомление о новой заявке и нажмите «Взять в работу».\n"
    "2. Позвоните клиенту по номеру из заявки. Отметьте «Визит согласован» "
    "или «Не дозвонились».\n"
    "3. После визита откройте согласованную заявку и нажмите «Завершить заявку». "
    "Любой администратор может удалить заявку в любом статусе. Для этого нажмите "
    "«Удалить заявку» и подтвердите.\n"
    "Если клиент отменит заявку, бот пришлёт отдельное уведомление."
)


class IsAdmin(Filter):
    async def __call__(self, event, config: Config) -> bool:
        return event.from_user.id in config.admin_ids


def admin_menu():
    return keyboard(
        [button("📋 Заявки", LeadButton(action="list", lead_id=0))],
        [button("❔ Краткая справка", "admin:help")],
    )


@router.message(Command("admin"))
async def open_admin(message, state: FSMContext, config: Config, db: Database):
    admin_id = message.from_user.id
    if admin_id not in config.admin_ids:
        await message.answer("У вас нет доступа к админке.")
        return
    await close_form(message, state)
    if db.admin_has_seen_intro(admin_id):
        await message.answer("🛠 Панель Onyx Detail", reply_markup=admin_menu())
        return
    await message.answer(ADMIN_INTRO, reply_markup=admin_menu())
    db.mark_admin_intro_seen(admin_id)


@router.callback_query(F.data == "admin:menu", IsAdmin())
async def back_to_admin(callback, state: FSMContext):
    await callback.answer()
    await close_form(callback.message, state)
    await callback.message.answer("🛠 Панель Onyx Detail", reply_markup=admin_menu())


@router.callback_query(F.data == "admin:help", IsAdmin())
async def admin_help(callback):
    await callback.answer()
    await callback.message.answer(ADMIN_INTRO, reply_markup=admin_menu())


def status_label(lead):
    if "cancelled_at" in lead.keys() and lead["cancelled_at"]:
        return "Отменена клиентом"
    return "Завершена" if lead["completed_at"] else STATUS[lead["status"]]


def format_created_at(value):
    if not value:
        return "—"
    try:
        created = datetime.strptime(value, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return escape(str(value))
    return created.astimezone(LEAD_TIMEZONE).strftime("%d.%m.%Y %H:%M")


def lead_text(lead):
    username = lead["client_username"]
    telegram = f"@{escape(username)}" if username else "юзернейм не указан"
    telegram += f' · <a href="tg://user?id={int(lead["client_id"])}">открыть чат</a>'
    phone = escape(lead["phone"])
    text = (
        f"Заявка №{lead['id']}\n"
        f"Статус — {status_label(lead)}\n"
        f"Создана — {format_created_at(lead['created_at'])}\n"
        f"Клиент — {escape(lead['client_name'])}\n"
        f"Telegram — {telegram}\n"
        f"Телефон — <a href=\"tel:{phone}\">{phone}</a>\n"
        f"Автомобиль — {escape(lead['car'])}\n"
        f"Услуга — {escape(lead['service'])}"
    )
    if lead["assignee_name"]:
        text += f"\nОтветственный — {escape(lead['assignee_name'])}"
    if "cancelled_at" in lead.keys() and lead["cancelled_at"]:
        text += f"\nОтменена — {format_created_at(lead['cancelled_at'])}"
    return text


def lead_buttons(lead, admin_id):
    lead_id = lead["id"]
    rows = []
    active = not lead["completed_at"] and not lead["cancelled_at"]
    if active and lead["status"] == "agreed" and lead["assignee_id"] == admin_id:
        rows.append([button("Завершить заявку", LeadButton(action="complete", lead_id=lead_id))])
    if active and lead["status"] in {"new", "unreachable"}:
        rows.append([button("Взять в работу", LeadButton(action="claim", lead_id=lead_id))])
    if active and lead["status"] == "working" and lead["assignee_id"] == admin_id:
        rows.extend([
            [button("Визит согласован", LeadButton(action="agreed", lead_id=lead_id))],
            [button("Не дозвонились", LeadButton(action="unreachable", lead_id=lead_id))],
        ])
    rows.append([button("Удалить заявку", LeadButton(action="delete", lead_id=lead_id))])
    rows.append([button("📋 Заявки", LeadButton(action="list", lead_id=0))])
    return keyboard(*rows)


async def send_lead(bot, admin_id, lead, db, heading=""):
    text = heading + lead_text(lead)
    options = {"reply_markup": lead_buttons(lead, admin_id), "parse_mode": "HTML"}
    photo = db.photo(lead["id"]) if lead["has_photo"] and not lead["cancelled_at"] else None
    if photo:
        await bot.send_photo(admin_id, BufferedInputFile(photo, filename="car.jpg"), caption=text, **options)
    else:
        await bot.send_message(admin_id, text, **options)


async def edit_card(message, text, **options):
    if message.photo:
        await message.edit_caption(caption=text, **options)
    else:
        await message.edit_text(text, **options)


@router.callback_query(LeadButton.filter(F.action == "list"), IsAdmin())
async def list_leads(callback, callback_data: LeadButton, state: FSMContext, db: Database):
    await callback.answer()
    await close_form(callback.message, state)
    leads = db.leads(callback_data.lead_id or None)
    rows = [
        [button(
            f"№{lead['id']} · {status_label(lead)} · {lead['car'][:28]}",
            LeadButton(action="open", lead_id=lead["id"]),
        )]
        for lead in leads[:8]
    ]
    if len(leads) > 8:
        rows.append([button("Ещё заявки", LeadButton(action="list", lead_id=leads[7]["id"]))])
    if callback_data.lead_id:
        rows.append([button("К новым заявкам", LeadButton(action="list", lead_id=0))])
    rows.append([button("В админку", "admin:menu")])
    await callback.message.answer(
        "Заявки" if leads else "Заявок пока нет.", reply_markup=keyboard(*rows)
    )


@router.callback_query(LeadButton.filter(F.action.in_({"delete", "confirm_delete"})), IsAdmin())
async def delete_lead(callback, callback_data: LeadButton, db: Database):
    lead_id = callback_data.lead_id
    if callback_data.action == "delete":
        if db.lead(lead_id) is None:
            await callback.answer("Заявка уже удалена.", show_alert=True)
            return
        await callback.answer()
        await edit_card(
            callback.message,
            f"Удалить заявку №{lead_id} из базы? Восстановить её через бота нельзя.",
            reply_markup=keyboard(
                [button("Да, удалить", LeadButton(action="confirm_delete", lead_id=lead_id))],
                [button("Отмена", LeadButton(action="cancel_delete", lead_id=lead_id))],
            ),
        )
        return
    deleted = db.delete_lead(lead_id)
    await callback.answer()
    await edit_card(
        callback.message,
        f"Заявка №{lead_id} удалена." if deleted else "Заявка уже удалена.",
        reply_markup=keyboard([button("📋 Заявки", LeadButton(action="list", lead_id=0))]),
    )


@router.callback_query(LeadButton.filter(F.action.in_({"open", "claim", "agreed", "unreachable", "complete", "cancel_delete"})), IsAdmin())
async def manage_lead(callback, callback_data: LeadButton, db: Database):
    action = callback_data.action
    lead_id = callback_data.lead_id
    admin = callback.from_user
    answer = None
    if action == "complete" and not db.complete_lead(lead_id, admin.id):
        answer = "Завершить согласованную заявку может её ответственный."
    if action == "claim":
        if not db.claim(lead_id, admin.id, admin.full_name):
            answer = "Заявка уже обработана или у неё есть ответственный."
    elif action in {"agreed", "unreachable"}:
        if not db.resolve(lead_id, admin.id, action):
            answer = "Статус может изменить ответственный по заявке в работе."
    lead = db.lead(lead_id)
    if lead is None:
        await callback.answer("Заявка не найдена.", show_alert=True)
        return
    if lead["cancelled_at"] and action in {"complete", "claim", "agreed", "unreachable"}:
        answer = "Клиент отменил эту заявку."
    await callback.answer(answer, show_alert=bool(answer))
    if action == "open":
        await send_lead(callback.bot, admin.id, lead, db)
        return
    try:
        await edit_card(
            callback.message, lead_text(lead), reply_markup=lead_buttons(lead, admin.id), parse_mode="HTML"
        )
    except TelegramBadRequest as error:
        if "message is not modified" not in str(error).lower():
            raise
