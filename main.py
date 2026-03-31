import asyncio
import logging
import os
from typing import Dict, Any

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.exceptions import TelegramAPIError

# Настройка логирования
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Конфигурация
BOT_TOKEN = os.getenv("BOT_TOKEN", "7368962343:AAGWmcvczpA_LJ_Qb8whxsGYpzOfPc4gWJs")
CHANNEL_ID = os.getenv("CHANNEL_ID", "-1003723500649")

# Инициализация
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher(storage=MemoryStorage())
user_temp_data: Dict[int, Dict[str, Any]] = {}


class GiftStates(StatesGroup):
    waiting_for_gift_id = State()
    waiting_for_comment_choice = State()
    waiting_for_comment_text = State()
    confirm_send = State()


@dp.message(Command("start"))
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(
        "🎁 <b>Бот для отправки подарков в канал</b>\n\n"
        "• /send_gift - Отправить подарок\n"
        "• /available_gifts - Список доступных подарков\n"
        "• /check_gift [id] - Проверить ID подарка\n"
        "• /cancel - Отменить действие"
    )


@dp.message(Command("available_gifts"))
async def cmd_available_gifts(message: Message):
    """Показать доступные подарки"""
    loading_msg = await message.answer("🔄 Загружаю список...")
    
    try:
        gifts = await bot.get_available_gifts()
        if not gifts:
            await loading_msg.edit_text("❌ Нет доступных подарков.")
            return

        # Группируем по цене
        gifts_by_price = {}
        for gift in gifts:
            price = gift.star_count
            if price not in gifts_by_price:
                gifts_by_price[price] = []
            gifts_by_price[price].append(gift)

        text = f"🎁 <b>Доступно: {len(gifts)}</b>\n\n"
        for price in sorted(gifts_by_price.keys()):
            text += f"⭐ <b>{price} Stars:</b>\n"
            for gift in gifts_by_price[price][:3]:
                remaining = f" ({gift.remaining_count})" if gift.remaining_count else ""
                text += f"  • <code>{gift.id}</code>{remaining}\n"
            text += "\n"
        
        text += "💡 <code>/check_gift [ID]</code> для подробностей"
        await loading_msg.edit_text(text)
        
    except Exception as e:
        await loading_msg.edit_text(f"❌ Ошибка: {str(e)}")


@dp.message(Command("check_gift"))
async def cmd_check_gift(message: Message):
    """Проверить конкретный ID подарка"""
    args = message.text.split(maxsplit=1)
    if len(args) < 2:
        await message.answer("ℹ️ Использование: <code>/check_gift gift_id</code>")
        return

    gift_id = args[1].strip()
    checking_msg = await message.answer(f"🔍 Проверяю <code>{gift_id}</code>...")

    try:
        gifts = await bot.get_available_gifts()
        gift = next((g for g in gifts if g.id == gift_id), None)

        if gift:
            remaining = gift.remaining_count if gift.remaining_count else "∞"
            can_send = "✅ Можно отправить в канал" if not gift.remaining_count or gift.remaining_count > 0 else "❌ Закончился"
            
            text = (
                f"✅ <b>{gift.title}</b>\n"
                f"🆔 <code>{gift.id}</code>\n"
                f"⭐ {gift.star_count} Stars | 📦 {remaining}\n"
                f"{can_send}"
            )
        else:
            text = f"❌ Подарок <code>{gift_id}</code> не найден"

        await checking_msg.edit_text(text)
        
    except Exception as e:
        await checking_msg.edit_text(f"❌ Ошибка: {str(e)}")


@dp.message(Command("send_gift"))
async def cmd_send_gift(message: Message, state: FSMContext):
    """Начать отправку подарка"""
    await state.set_state(GiftStates.waiting_for_gift_id)
    user_temp_data[message.from_user.id] = {}
    
    await message.answer(
        "🎁 Введите <b>ID подарка</b>:\n\n"
        "<i>Например: gift_abc123</i>\n\n"
        "💡 Используйте /available_gifts для списка"
    )


@dp.message(GiftStates.waiting_for_gift_id)
async def process_gift_id(message: Message, state: FSMContext):
    """Проверка валидности ID подарка"""
    gift_id = message.text.strip()
    user_id = message.from_user.id
    
    checking_msg = await message.answer("🔍 Проверяю подарок...")
    
    try:
        # ✅ ПРОВЕРКА ВАЛИДНОСТИ через getAvailableGifts
        gifts = await bot.get_available_gifts()
        gift = next((g for g in gifts if g.id == gift_id), None)
        
        if not gift:
            await checking_msg.edit_text(
                f"❌ Подарок <code>{gift_id}</code> не найден.\n"
                f"Проверьте ID через /available_gifts"
            )
            return
        
        # Проверка лимитированных подарков
        if gift.remaining_count == 0:
            await checking_msg.edit_text("❌ Этот лимитированный подарок закончился")
            return
        
        # Сохраняем данные
        user_temp_data[user_id]["gift"] = gift
        
        remaining = gift.remaining_count if gift.remaining_count else "∞"
        
        await checking_msg.edit_text(
            f"✅ <b>{gift.title}</b>\n"
            f"⭐ {gift.star_count} Stars | 📦 {remaining} шт.\n\n"
            f"Добавить комментарий?",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [
                    InlineKeyboardButton(text="✏️ Да", callback_data="add_comment"),
                    InlineKeyboardButton(text="⏭️ Нет", callback_data="skip_comment")
                ],
                [InlineKeyboardButton(text="❌ Отмена", callback_data="cancel")]
            ])
        )
        await state.set_state(GiftStates.waiting_for_comment_choice)
        
    except Exception as e:
        await checking_msg.edit_text(f"❌ Ошибка: {str(e)}")
        await state.clear()


@dp.callback_query(GiftStates.waiting_for_comment_choice, F.data == "add_comment")
async def add_comment(callback: CallbackQuery, state: FSMContext):
    """Запрос комментария"""
    await callback.message.edit_text(
        "✏️ Введите комментарий (макс 128 символов):\n\n"
        "Поддерживается HTML: &lt;b&gt;жирный&lt;/b&gt;, &lt;i&gt;курсив&lt;/i&gt;\n\n"
        "Или /cancel для отмены"
    )
    await state.set_state(GiftStates.waiting_for_comment_text)
    await callback.answer()


@dp.callback_query(GiftStates.waiting_for_comment_choice, F.data == "skip_comment")
async def skip_comment(callback: CallbackQuery, state: FSMContext):
    """Пропуск комментария (отправка без него)"""
    user_id = callback.from_user.id
    user_temp_data[user_id]["comment"] = None
    await show_confirmation(callback.message, user_id, state)
    await callback.answer()


@dp.message(GiftStates.waiting_for_comment_text)
async def process_comment(message: Message, state: FSMContext):
    """Обработка комментария"""
    comment = message.text
    user_id = message.from_user.id
    
    if len(comment) > 128:
        await message.answer(f"❌ Слишком длинно ({len(comment)}/128). Попробуйте снова:")
        return
    
    user_temp_data[user_id]["comment"] = comment
    await show_confirmation(message, user_id, state)


async def show_confirmation(message: Message, user_id: int, state: FSMContext):
    """Показать подтверждение перед отправкой"""
    data = user_temp_data[user_id]
    gift = data["gift"]
    comment = data.get("comment")

    text = (
        "📋 <b>Подтвердите отправку:</b>\n\n"
        f"🎁 {gift.title}\n"
        f"⭐ {gift.star_count} Stars\n"
        f"📢 {CHANNEL_ID}\n"
    )
    
    if comment:
        text += f"💬 {comment}\n"
    else:
        text += "💬 <i>Без комментария</i>\n"

    await message.answer(
        text + "\nОтправить подарок?",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(text="✅ Да", callback_data="confirm"),
                InlineKeyboardButton(text="❌ Нет", callback_data="cancel")
            ]
        ])
    )
    await state.set_state(GiftStates.confirm_send)


@dp.callback_query(GiftStates.confirm_send, F.data == "confirm")
async def confirm_send(callback: CallbackQuery, state: FSMContext):
    """Отправка подарка в канал"""
    user_id = callback.from_user.id
    data = user_temp_data[user_id]
    gift = data["gift"]
    comment = data.get("comment")

    sending_msg = await callback.message.edit_text("📤 Отправка...")
    
    try:
        # Формируем параметры
        kwargs = {"chat_id": CHANNEL_ID, "gift_id": gift.id}
        if comment:
            kwargs["text"] = comment
        
        # Отправка
        await bot.send_gift(**kwargs)
        
        # Успех
        success_text = f"✅ Отправлено: <b>{gift.title}</b>"
        if comment:
            success_text += f"\n💬 {comment}"
        
        await sending_msg.edit_text(success_text)
        
        # Очистка
        del user_temp_data[user_id]
        await state.clear()
        
    except TelegramAPIError as e:
        error_msg = str(e).lower()
        if "not enough" in error_msg:
            error_text = "❌ Недостаточно Stars на балансе бота"
        elif "member" in error_msg:
            error_text = "❌ Бот не является участником канала"
        elif "limited" in error_msg:
            error_text = "❌ Лимитированные подарки нельзя отправлять в каналы"
        else:
            error_text = f"❌ Ошибка: {str(e)}"
        
        await sending_msg.edit_text(error_text)
        await state.clear()
    
    await callback.answer()


@dp.callback_query(F.data == "cancel")
async def cancel_handler(callback: CallbackQuery, state: FSMContext):
    """Отмена операции"""
    user_id = callback.from_user.id
    if user_id in user_temp_data:
        del user_temp_data[user_id]
    
    await callback.message.edit_text("❌ Отменено")
    await state.clear()
    await callback.answer()


@dp.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext):
    """Команда отмены"""
    user_id = message.from_user.id
    if user_id in user_temp_data:
        del user_temp_data[user_id]
    
    await state.clear()
    await message.answer("❌ Действие отменено")


async def main():
    logger.info("Бот запущен")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
