# bot.py (aiogram 2.25.1)
import logging
from pathlib import Path

from aiogram import Bot, Dispatcher, executor, types
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, InputFile

from config import BOT_TOKEN
from sizing import estimate_measurements, recommend_yasneg, format_size_display

logging.basicConfig(level=logging.INFO)

bot = Bot(token=BOT_TOKEN, parse_mode="HTML")
dp = Dispatcher(bot)

MEDIA_DIR = Path("media")
MEDIA_DIR.mkdir(exist_ok=True)

# Простое состояние в памяти
user_photo_paths = {}
user_waits_height = set()


@dp.message_handler(commands=["start"])
async def cmd_start(message: types.Message):
    await message.answer(
        "Привет! Пришли фото в полный рост (человек целиком спереди), "
        "а затем напиши рост в сантиметрах, например: 175."
    )


@dp.message_handler(content_types=["photo"])
async def handle_photo(message: types.Message):
    user_id = message.from_user.id

    photo = message.photo[-1]
    file = await bot.get_file(photo.file_id)

    photo_path = MEDIA_DIR / f"user_{user_id}.jpg"
    await bot.download_file(file.file_path, destination=photo_path)

    user_photo_paths[user_id] = photo_path
    user_waits_height.add(user_id)

    await message.answer(
        "Фото получил ✅\nТеперь напиши свой рост в сантиметрах, например: 175."
    )


@dp.message_handler(content_types=["text"])
async def handle_height(message: types.Message):
    user_id = message.from_user.id

    if user_id not in user_waits_height:
        await message.answer(
            "Сначала пришли фото в полный рост, потом напиши рост в сантиметрах."
        )
        return

    text = message.text.strip().lower()
    digits = "".join(ch for ch in text if ch.isdigit())
    if not digits:
        await message.answer("Не нашёл число в сообщении. Напиши только рост, например: 175.")
        return

    height_cm = int(digits)
    if not (130 <= height_cm <= 220):
        await message.answer("Рост выглядит странно. Напиши рост в диапазоне 130–220 см.")
        return

    photo_path = user_photo_paths.get(user_id)
    if not photo_path or not photo_path.exists():
        await message.answer("Не могу найти твоё фото, пришли его ещё раз.")
        user_waits_height.discard(user_id)
        return

    await message.answer("Секунду, подбираю размер…")

    try:
        meas = estimate_measurements(photo_path, height_cm)
    except Exception as e:
        await message.answer(f"Не удалось распознать позу: {e}")
        user_waits_height.discard(user_id)
        return

    raw_size = recommend_yasneg(meas, height_cm)
    size_text = format_size_display(raw_size)

    reply_text = (
        f"Рост: {height_cm} см\n"
        f"Пояс (D) ≈ {meas.waist_girth:.1f} см\n"
        f"Бёдра (E) ≈ {meas.hip_girth:.1f} см\n"
        f"Длина брюк (F) ≈ {meas.pants_length:.1f} см\n\n"
        f"Рекомендуемый размер: <b>{size_text}</b>"
    )

    # инлайн‑кнопка "Купить"
    kb = InlineKeyboardMarkup()
    kb.add(InlineKeyboardButton(text=f"Купить {size_text}", url="https://ya.ru/"))

    await message.answer(reply_text, reply_markup=kb)

    if meas.debug_path and meas.debug_path.exists():
        await message.answer_photo(InputFile(meas.debug_path), caption="Точки позы")

    user_waits_height.discard(user_id)


if __name__ == "__main__":
    executor.start_polling(dp, skip_updates=True)
