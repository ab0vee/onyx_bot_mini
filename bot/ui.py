from aiogram.fsm.context import FSMContext
from aiogram.types import Message, ReplyKeyboardRemove


async def close_form(message: Message, state: FSMContext) -> None:
    """Close an active form and remove a reply keyboard if one was shown."""
    if await state.get_state() is None:
        return
    await state.clear()
    await message.answer("Форма закрыта.", reply_markup=ReplyKeyboardRemove())
