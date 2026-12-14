import re
from uuid import uuid4

from aiogram import F, Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import KeyboardButton, Message, ReplyKeyboardMarkup, ReplyKeyboardRemove

from ..catalog import PRICE, SERVICES
from ..config import Config
from ..db import Database, RecentLeadError
from ..keyboards import (
    ServiceButton,
    button,
    keyboard,
    main_menu,
    main_menu_button,
    service_menu,
    works_link,
)
from ..ui import close_form

router = Router()
router.message.filter(F.chat.type == "private")
router.callback_query.filter(F.message.chat.type == "private")


class LeadForm(StatesGroup):
    car = State()
    full_name = State()
    phone = State()
    confirm = State()


@router.message(CommandStart())
@router.message(Command("cancel"))
async def start(message: Message, state: FSMContext, config: Config):
    await close_form(message, state)
    await message.answer(
        "🚘 Onyx Detail · детейлинг в Орске\n\n"
        "Посмотрите наши работы в Instagram или оставьте заявку на свой автомобиль.",
        reply_markup=main_menu(config.mini_app_url),
    )


@router.message(Command("id"))
async def show_id(message: Message, state: FSMContext):
    text = f"Ваш Telegram ID — {message.from_user.id}"
    if await state.get_state() is not None:
        text += "\n\nФорма остаётся активной. Чтобы выйти, отправьте /cancel."
    await message.answer(text)


@router.callback_query(F.data == "menu")
async def show_menu(callback, state: FSMContext, config: Config):
    await callback.answer()
    await start(callback.message, state, config)


@router.callback_query(F.data == "location")
async def show_location(callback, state: FSMContext):
    await callback.answer()
    await send_location(callback.message, state)


@router.callback_query(F.data == "contacts")
async def show_contacts(callback, state: FSMContext):
    await callback.answer()
    await send_contacts(callback.message, state)


@router.message(Command("contacts"))
async def send_contacts(message: Message, state: FSMContext):
    await close_form(message, state)
    await message.answer(
        "📞 Контакты Onyx Detail\nТелефон — +7 905 846 6014\nTelegram — @logicx_0",
        reply_markup=keyboard([main_menu_button()]),
    )


@router.message(Command("map"))
async def send_location(message: Message, state: FSMContext):
    await close_form(message, state)
    # https://www.openstreetmap.org/way/95631122
    await message.answer_venue(
        latitude=51.2284045,
        longitude=58.5038702,
        title="Onyx Detail",
        address="Оренбургская область, г. Орск, проспект Мира, 11",
        reply_markup=keyboard([main_menu_button()]),
    )


@router.callback_query(F.data.in_({"catalog:view", "catalog:apply"}))
async def show_catalog(callback, state: FSMContext):
    await callback.answer()
    action = callback.data.split(":")[1]
    await send_catalog(callback.message, state, action)


@router.message(Command("apply", "services"))
async def open_catalog(message: Message, state: FSMContext, command: CommandObject):
    await send_catalog(message, state, "apply" if command.command == "apply" else "view")


async def send_catalog(message: Message, state: FSMContext, action: str):
    await close_form(message, state)
    await message.answer("Выберите услугу:", reply_markup=service_menu(action))


@router.message(Command("works"))
async def open_works(message: Message, state: FSMContext):
    await close_form(message, state)
    await message.answer(
        "Наши работы в Instagram",
        reply_markup=keyboard([works_link()], [main_menu_button()]),
    )


@router.callback_query(ServiceButton.filter(F.action.in_({"view", "apply"})))
async def choose_service(callback, callback_data: ServiceButton, state: FSMContext, config: Config):
    service_id = callback_data.service_id
    service = SERVICES.get(service_id)
    if service is None:
        await callback.answer("Услуга недоступна.", show_alert=True)
        return
    if callback_data.action == "apply" and not config.admin_ids:
        await callback.answer("Приём заявок пока недоступен. Попробуйте позже.", show_alert=True)
        return
    await callback.answer()
    await close_form(callback.message, state)
    if callback_data.action == "view":
        await callback.message.answer(
            f"{service}\n{PRICE}",
            reply_markup=keyboard(
                [button("📝 Оставить заявку", ServiceButton(action="apply", service_id=service_id))],
                [button("К услугам", "catalog:view")],
            ),
        )
        return
    await state.set_data({"service": service, "key": uuid4().hex})
    await state.set_state(LeadForm.car)
    await callback.message.answer(
        f"{service}\n{PRICE}\n\nУкажите марку и модель автомобиля, например Toyota Camry.\n"
        "Чтобы выйти из формы, отправьте /cancel.",
        reply_markup=ReplyKeyboardRemove(),
    )


@router.message(LeadForm.car)
async def collect_car(message: Message, state: FSMContext):
    car = " ".join((message.text or "").split())
    if not 2 <= len(car) <= 100:
        await message.answer("Введите марку и модель автомобиля текстом (от 2 до 100 символов).")
        return
    await state.update_data(car=car)
    await state.set_state(LeadForm.full_name)
    await message.answer("Введите имя и фамилию, например Иван Петров.")


def valid_name(name):
    return len(name) <= 120 and len(name.split()) >= 2 and all(
        re.fullmatch(r"[^\W\d_]+(?:[-’'][^\W\d_]+)*", part) for part in name.split()
    )


@router.message(LeadForm.full_name)
async def collect_name(message: Message, state: FSMContext):
    name = " ".join((message.text or "").split())
    if not valid_name(name):
        await message.answer("Укажите и имя, и фамилию, например Анна Петрова-Соколова.")
        return
    await state.update_data(full_name=name)
    await state.set_state(LeadForm.phone)
    await message.answer(
        "Поделитесь своим номером или введите его, например +7 900 000-00-00.",
        reply_markup=ReplyKeyboardMarkup(
            keyboard=[[KeyboardButton(text="Поделиться номером", request_contact=True)]],
            resize_keyboard=True,
            one_time_keyboard=True,
        ),
    )


def normalize_phone(value):
    value = value.strip()
    if not re.fullmatch(r"\+?[0-9() .\-]+", value):
        return None
    digits = re.sub(r"[^0-9]", "", value)
    if not digits or digits.startswith("0"):
        return None
    if len(digits) == 11 and digits[0] == "8":
        return f"+7{digits[1:]}"
    if value.startswith("+"):
        return f"+{digits}" if 8 <= len(digits) <= 15 else None
    if len(digits) == 10:
        return f"+7{digits}"
    if len(digits) == 11 and digits[0] == "7":
        return f"+7{digits[1:]}"
    return None


def normalize_contact_phone(value):
    """Normalize a Telegram contact number that may omit the plus sign."""
    digits = re.sub(r"[^0-9]", "", value or "")
    if not digits or digits.startswith("0"):
        return None
    if len(digits) == 10:
        return f"+7{digits}"
    if len(digits) == 11 and digits[0] in "78":
        return f"+7{digits[1:]}"
    if 8 <= len(digits) <= 15:
        return f"+{digits}"
    return None


@router.message(LeadForm.phone)
async def collect_phone(message: Message, state: FSMContext):
    contact = message.contact
    if contact and contact.user_id != message.from_user.id:
        await message.answer("Поделитесь своим контактом или введите номер вручную.")
        return
    if contact:
        phone = normalize_contact_phone(contact.phone_number)
    else:
        phone = normalize_phone(message.text or "")
    if not phone:
        await message.answer("Проверьте номер и введите его в формате +7 900 000-00-00.")
        return
    data = await state.update_data(phone=phone)
    await state.set_state(LeadForm.confirm)
    await message.answer(
        f"Имя и фамилия — {data['full_name']}\nУслуга — {data['service']}\n"
        f"Автомобиль — {data['car']}\nТелефон — {phone}",
        reply_markup=ReplyKeyboardRemove(),
    )
    await message.answer(
        "Всё верно? Отправьте заявку, и администратор свяжется с вами.",
        reply_markup=keyboard(
            [button("📨 Отправить", f"send:{data['key']}")],
            [button("Отменить", "menu")],
        ),
    )


@router.callback_query(F.data.startswith("send:"))
async def submit(callback, state: FSMContext, db: Database, config: Config):
    data = await state.get_data()
    if await state.get_state() != LeadForm.confirm.state or callback.data != f"send:{data.get('key')}":
        await callback.answer("Эта форма уже закрыта.", show_alert=True)
        return
    if not config.admin_ids:
        await callback.answer("Приём заявок пока недоступен. Попробуйте позже.", show_alert=True)
        return
    try:
        lead_id = db.create_lead(
            data["key"], callback.from_user.id, data["full_name"],
            data["phone"], data["car"], data["service"], config.admin_ids,
            username=callback.from_user.username, limit_frequency=True,
        )
    except RecentLeadError:
        await callback.answer(
            "Заявка уже отправлена недавно. Подождите минуту и попробуйте снова.",
            show_alert=True,
        )
        return
    await state.clear()
    await callback.answer()
    await callback.message.answer(
        f"✅ Заявка №{lead_id} принята. Администратор позвонит вам, чтобы согласовать визит.",
        reply_markup=main_menu(config.mini_app_url),
    )
    await callback.message.edit_reply_markup()
