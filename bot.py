import asyncio
import os
from dotenv import load_dotenv
from datetime import datetime, timedelta
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    Message,
    ReplyKeyboardMarkup,
    KeyboardButton,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    CallbackQuery,
    ReplyKeyboardRemove,
)
from aiogram_calendar import SimpleCalendar, SimpleCalendarCallback
from database import init_db, add_booking, get_user_bookings, get_all_bookings, get_booked_times


load_dotenv()
BOT_TOKEN = os.getenv("BOT_TOKEN")


bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()


SERVICES = {
    "haircut": {"name": "✂️ Стрижка", "price": "1500 ₽"},
    "beard": {"name": "🧔 Борода", "price": "1000 ₽"},
    "combo": {"name": "💈 Стрижка + борода", "price": "2200 ₽"},
}


class BookingForm(StatesGroup):
    name = State()
    phone = State()
    service = State()
    date = State()
    time = State()
    confirmation = State()


def get_main_menu() -> ReplyKeyboardMarkup:
    keyboard = ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📝 Записаться")],
            [KeyboardButton(text="📋 Мои записи")],
        ],
        resize_keyboard=True,
    )
    return keyboard


def get_cancel_menu() -> ReplyKeyboardMarkup:
    keyboard = ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="❌ Отмена")],
        ],
        resize_keyboard=True,
    )
    return keyboard


def get_services_menu() -> InlineKeyboardMarkup:
    buttons = []
    for service_id, service in SERVICES.items():
        button = InlineKeyboardButton(
            text=f"{service['name']} — {service['price']}",
            callback_data=f"service_{service_id}",
        )
        buttons.append([button])
 
    buttons.append([InlineKeyboardButton(text="❌ Отмена", callback_data="cancel_booking")])
    
    return InlineKeyboardMarkup(inline_keyboard=buttons)


async def get_times_menu(date_iso: str) -> InlineKeyboardMarkup:
    all_slots = ["10:00", "11:00", "12:00", "14:00", "15:00", "16:00", "17:00", "18:00"]
    
    booked = await get_booked_times(date_iso)
    
    available_slots = [slot for slot in all_slots if slot not in booked]
    
    if not available_slots:
        return InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="❌ Отмена", callback_data="cancel_booking")],
        ])
    
    buttons = []
    for i in range(0, len(available_slots), 2):
        row = [
            InlineKeyboardButton(text=available_slots[i], callback_data=f"time_{available_slots[i]}")
        ]
        if i + 1 < len(available_slots):
            row.append(
                InlineKeyboardButton(text=available_slots[i + 1], callback_data=f"time_{available_slots[i + 1]}")
            )
        buttons.append(row)
    
    buttons.append([InlineKeyboardButton(text="❌ Отмена", callback_data="cancel_booking")])
    
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def format_date(date_iso: str) -> str:
    return datetime.fromisoformat(date_iso).date().strftime("%d.%m.%Y")


def get_confirmation_menu() -> InlineKeyboardMarkup:
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="✅ Подтвердить", callback_data="confirm_booking"),
                InlineKeyboardButton(text="❌ Отмена", callback_data="cancel_booking"),
            ]
        ]
    )
    return keyboard


@dp.message(CommandStart())
async def handle_start(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(
        f"Привет, {message.from_user.full_name}!\n"
        f"Я бот барбершопа. Нажми кнопку чтобы записаться.",
        reply_markup=get_main_menu(),
    )


@dp.message(Command("cancel"))
@dp.message(F.text == "❌ Отмена")
async def handle_cancel(message: Message, state: FSMContext):
    current = await state.get_state()
    if current is None:
        await message.answer("Нечего отменять.")
        return
    await state.clear()
    await message.answer(
        "Запись отменена. Можешь начать заново.",
        reply_markup=get_main_menu(),
    )


@dp.callback_query(F.data == "cancel_booking")
async def handle_cancel_callback(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.edit_text("Запись отменена.")
    await callback.message.answer(
        "Можешь начать заново.",
        reply_markup=get_main_menu(),
    )
    await callback.answer()


@dp.message(Command("my_bookings"))
@dp.message(F.text == "📋 Мои записи")
async def handle_my_bookings(message: Message):
    bookings = await get_user_bookings(message.from_user.id)
    
    if not bookings:
        await message.answer("У тебя пока нет записей. Жми кнопку записаться.")
        return
    
    text_parts = ["<b>Твои записи:</b>\n"]
    
    for booking in bookings:
        service = SERVICES.get(booking["service_id"], {})
        service_name = service.get("name", booking["service_id"])
        service_price = service.get("price", booking["service_id"])
        
        date_obj = datetime.fromisoformat(booking["date"]).date()
        date_display = date_obj.strftime("%d.%m.%Y")
        
        text_parts.append(
            f"\n📋 <b>Запись #{booking['id']}</b>\n"
            f"{service_name}\n"
            f"📅 {date_display} в {booking['time']}\n"
            f"💰 {service_price}"
        )
    
    text = "\n".join(text_parts)
    await message.answer(text, parse_mode="HTML")


@dp.message(F.text == "📝 Записаться")
async def start_booking(message: Message, state: FSMContext):
    await state.set_state(BookingForm.name)
    await message.answer(
        "Как тебя зовут?",
        reply_markup=get_cancel_menu(),
    )


@dp.message(BookingForm.name)
async def process_name(message: Message, state: FSMContext):
    name = message.text.strip()
    if len(name) < 2:
        await message.answer("Имя слишком короткое. Попробуй ещё раз.")
        return
    
    await state.update_data(name=name)
    await state.set_state(BookingForm.phone)
    await message.answer(f"Приятно, {name}!\nТеперь напиши свой телефон.")


@dp.message(BookingForm.phone)
async def process_phone(message: Message, state: FSMContext):
    phone = message.text.strip()
    
    cleaned = "".join(c for c in phone if c.isdigit())
    if len(cleaned) < 10:
        await message.answer(
            "Похоже это не телефон. Введи номер ещё раз.\n"
            "Например: +7 999 123 4567"
        )
        return
    
    await state.update_data(phone=phone)
    await state.set_state(BookingForm.service)
    await message.answer(
        "Какую услугу хочешь?",
        reply_markup=get_services_menu(),
    )


@dp.callback_query(BookingForm.date, SimpleCalendarCallback.filter())
async def process_calendar(callback: CallbackQuery, callback_data: SimpleCalendarCallback, state: FSMContext):
    calendar = SimpleCalendar(locale="ru_RU", show_alerts=True)
    calendar.set_dates_range(
        datetime.now(),
        datetime.now() + timedelta(days=30),
    )
    selected, date = await calendar.process_selection(callback, callback_data)
    
    if selected:
        await state.update_data(date=date.isoformat())
        await state.set_state(BookingForm.time)
        await callback.message.edit_text(
            f"Дата: {date.strftime('%d.%m.%Y')}\n\nВыбери время:",
            reply_markup=await get_times_menu(date.isoformat()),
        )


@dp.callback_query(BookingForm.service, F.data.startswith("service_"))
async def process_service(callback: CallbackQuery, state: FSMContext):
    service_id = callback.data.removeprefix("service_")
    service = SERVICES.get(service_id)
    
    if not service:
        await callback.answer("Услуга не найдена.", show_alert=True)
        return
    
    await state.update_data(service_id=service_id)
    await state.set_state(BookingForm.date)
    
    calendar = SimpleCalendar(locale="ru_RU", show_alerts=True)
    calendar.set_dates_range(
        datetime.now(),
        datetime.now() + timedelta(days=30),
    )
    markup = await calendar.start_calendar()
    
    await callback.message.edit_text(
        f"Услуга: {service['name']}\n\nВыбери дату:",
        reply_markup=markup,
    )
    await callback.answer()


@dp.callback_query(BookingForm.time, F.data.startswith("time_"))
async def process_time(callback: CallbackQuery, state: FSMContext):
    time_str = callback.data.removeprefix("time_")
    
    await state.update_data(time=time_str)
    await state.set_state(BookingForm.confirmation)
    
    data = await state.get_data()
    service = SERVICES[data["service_id"]]
    
    date_display = format_date(data["date"])
    
    text = (
        "<b>Проверь данные заявки:</b>\n\n"
        f"👤 Имя: {data['name']}\n"
        f"📞 Телефон: {data['phone']}\n"
        f"💈 Услуга: {service['name']}\n"
        f"💰 Стоимость: {service['price']}\n"
        f"📅 Дата: {date_display}\n"
        f"🕒 Время: {data['time']}\n\n"
        "Всё верно?"
    )
    
    await callback.message.edit_text(
        text,
        reply_markup=get_confirmation_menu(),
        parse_mode="HTML",
    )
    await callback.answer()


@dp.callback_query(BookingForm.confirmation, F.data == "confirm_booking")
async def process_confirmation(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    service = SERVICES[data["service_id"]]
    
    booking_id = await add_booking(
        user_id=callback.from_user.id,
        username=callback.from_user.username,
        name=data["name"],
        phone=data["phone"],
        service_id=data["service_id"],
        date=data["date"],
        time=data["time"],
    )
    
    date_obj = datetime.fromisoformat(data["date"]).date()
    date_display = date_obj.strftime("%d.%m.%Y")
    
    print(f"Новая заявка #{booking_id} от @{callback.from_user.username}: {data['name']}, {data['phone']}")
    
    await state.clear()
    
    await callback.message.edit_text(
        f"✅ <b>Заявка #{booking_id} принята!</b>\n\n"
        f"💈 Услуга: {service['name']}\n"
        f"📅 Дата: {date_display}\n"
        f"🕒 Время: {data['time']}\n\n"
        "Мы свяжемся с тобой в ближайшее время.",
        parse_mode="HTML",
    )
    await callback.message.answer(
        "Если захочешь записаться ещё — нажми кнопку. Свои записи: /my_bookings",
        reply_markup=get_main_menu(),
    )
    await callback.answer("Заявка отправлена!")


async def main():
    await init_db()
    print("База данных готова.")
    print("Бот запущен. Ctrl+C для остановки.")
    await dp.start_polling(bot)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nБот остановлен.")