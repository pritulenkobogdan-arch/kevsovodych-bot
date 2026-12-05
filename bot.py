import asyncio
import os
import random
import sqlite3
import time

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandStart
from aiogram.types import (
    Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
)
from aiogram.exceptions import TelegramBadRequest

TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))
CHANNEL = os.getenv("CHANNEL", "@Kevsovodych82").strip()
print("Имя сервиса:", os.getenv("RAILWAY_SERVICE_NAME"))
print("Окружение:", os.getenv("RAILWAY_ENVIRONMENT_NAME"))
print("Найденные переменные:", [
    key for key in os.environ
    if key in ("BOT_TOKEN", "ADMIN_ID", "CHANNEL")
])
print("BOT_TOKEN заполнен:", bool(TOKEN))
print("ADMIN_ID заполнен:", bool(ADMIN_ID))
if not TOKEN:
    raise RuntimeError("Set BOT_TOKEN in environment variables.")
if not ADMIN_ID:
    raise RuntimeError("Set ADMIN_ID (your numeric Telegram user ID).")

bot = Bot(TOKEN)
dp = Dispatcher()
DB = "bot.db"


def db():
    con = sqlite3.connect(DB)
    con.execute("""CREATE TABLE IF NOT EXISTS users (
        user_id INTEGER PRIMARY KEY,
        username TEXT,
        first_name TEXT,
        joined_at INTEGER,
        bonus_used INTEGER DEFAULT 0
    )""")
    con.execute("""CREATE TABLE IF NOT EXISTS giveaway_entries (
        giveaway_id INTEGER,
        user_id INTEGER,
        PRIMARY KEY (giveaway_id, user_id)
    )""")
    con.execute("""CREATE TABLE IF NOT EXISTS giveaways (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        prize TEXT,
        ends_at INTEGER,
        active INTEGER DEFAULT 1
    )""")
    con.commit()
    return con


def is_admin(user_id: int) -> bool:
    return user_id == ADMIN_ID


async def subscribed(user_id: int) -> bool:
    try:
        member = await bot.get_chat_member(CHANNEL, user_id)
        return member.status in ("member", "administrator", "creator")
    except TelegramBadRequest:
        return False


def main_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📢 Перейти в канал", url="https://t.me/Kevsovodych82")],
        [InlineKeyboardButton(text="✅ Проверить подписку", callback_data="check_sub")],
        [InlineKeyboardButton(text="🎁 Получить бонус", callback_data="bonus")],
        [InlineKeyboardButton(text="🎉 Активные розыгрыши", callback_data="giveaways")]
    ])


@dp.message(CommandStart())
async def start(message: Message):
    con = db()
    con.execute(
        "INSERT OR IGNORE INTO users(user_id, username, first_name, joined_at) VALUES(?,?,?,?)",
        (message.from_user.id, message.from_user.username, message.from_user.first_name, int(time.time()))
    )
    con.commit()
    con.close()
    await message.answer(
        f"Привет, {message.from_user.first_name}! 👋\n\n"
        "Добро пожаловать в бота канала «Кевсоводыч»!\n"
        "Подпишись на канал, чтобы открыть бонусы и розыгрыши.",
        reply_markup=main_keyboard()
    )


@dp.callback_query(F.data == "check_sub")
async def check_sub(call: CallbackQuery):
    if await subscribed(call.from_user.id):
        await call.message.answer("✅ Подписка подтверждена! Теперь доступны бонусы и розыгрыши.")
    else:
        await call.message.answer(
            "Пока не вижу подписку. Подпишись на канал и нажми «Проверить подписку» ещё раз.",
            reply_markup=main_keyboard()
        )
    await call.answer()


@dp.callback_query(F.data == "bonus")
async def bonus(call: CallbackQuery):
    if not await subscribed(call.from_user.id):
        await call.message.answer("🔒 Сначала подпишись на канал и проверь подписку.", reply_markup=main_keyboard())
        await call.answer()
        return
    con = db()
    row = con.execute("SELECT bonus_used FROM users WHERE user_id=?", (call.from_user.id,)).fetchone()
    if row is None:
        con.execute(
            "INSERT OR IGNORE INTO users(user_id, username, first_name, joined_at) VALUES(?,?,?,?)",
            (call.from_user.id, call.from_user.username, call.from_user.first_name, int(time.time()))
        )
        row = (0,)
    if row[0]:
        await call.message.answer("🎁 Ты уже получил бонус. Спасибо за участие!")
    else:
        con.execute("UPDATE users SET bonus_used=1 WHERE user_id=?", (call.from_user.id,))
        await call.message.answer("🎁 Твой бонус: спасибо за подписку на «Кевсоводыч»! Следи за новыми бонусами в канале.")
    con.commit()
    con.close()
    await call.answer()


@dp.callback_query(F.data == "giveaways")
async def show_giveaways(call: CallbackQuery):
    con = db()
    rows = con.execute("SELECT id, prize, ends_at FROM giveaways WHERE active=1 ORDER BY ends_at").fetchall()
    con.close()
    if not rows:
        await call.message.answer("Сейчас активных розыгрышей нет. Следи за новостями канала!")
    else:
        for gid, prize, ends_at in rows:
            kb = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="🎉 Участвовать", callback_data=f"enter:{gid}")]
            ])
            await call.message.answer(
                f"🎁 Розыгрыш: {prize}\n"
                f"Завершение: {time.strftime('%d.%m.%Y %H:%M UTC', time.gmtime(ends_at))}",
                reply_markup=kb
            )
    await call.answer()


@dp.callback_query(F.data.startswith("enter:"))
async def enter_giveaway(call: CallbackQuery):
    if not await subscribed(call.from_user.id):
        await call.message.answer("🔒 Для участия подпишись на канал и проверь подписку.", reply_markup=main_keyboard())
        await call.answer()
        return
    gid = int(call.data.split(":")[1])
    con = db()
    active = con.execute("SELECT 1 FROM giveaways WHERE id=? AND active=1 AND ends_at>?",
                         (gid, int(time.time()))).fetchone()
    if not active:
        await call.answer("Этот розыгрыш уже завершён.", show_alert=True)
    else:
        con.execute("INSERT OR IGNORE INTO giveaway_entries(giveaway_id,user_id) VALUES(?,?)",
                    (gid, call.from_user.id))
        con.commit()
        await call.answer("Ты участвуешь! Удачи 🍀", show_alert=True)
    con.close()


@dp.message(Command("help"))
async def help_cmd(message: Message):
    await message.answer(
        "Команды:\n/start — открыть меню\n"
        "/help — помощь\n\n"
        "Команды администратора:\n"
        "/stats — статистика\n"
        "/broadcast текст — рассылка\n"
        "/giveaway минуты | приз — создать розыгрыш"
    )


@dp.message(Command("stats"))
async def stats(message: Message):
    if not is_admin(message.from_user.id):
        return
    con = db()
    users = con.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    bonuses = con.execute("SELECT COUNT(*) FROM users WHERE bonus_used=1").fetchone()[0]
    active = con.execute("SELECT COUNT(*) FROM giveaways WHERE active=1").fetchone()[0]
    con.close()
    await message.answer(f"📊 Пользователей: {users}\n🎁 Получили бонус: {bonuses}\n🎉 Активных розыгрышей: {active}")


@dp.message(Command("broadcast"))
async def broadcast(message: Message):
    if not is_admin(message.from_user.id):
        return
    text = message.text.partition(" ")[2].strip()
    if not text:
        await message.answer("Использование: /broadcast Текст сообщения")
        return
    con = db()
    ids = [r[0] for r in con.execute("SELECT user_id FROM users").fetchall()]
    con.close()
    sent = 0
    failed = 0
    for uid in ids:
        try:
            await bot.send_message(uid, text)
            sent += 1
            await asyncio.sleep(0.04)
        except Exception:
            failed += 1
    await message.answer(f"Рассылка завершена.\nОтправлено: {sent}\nНе доставлено: {failed}")


@dp.message(Command("giveaway"))
async def create_giveaway(message: Message):
    if not is_admin(message.from_user.id):
        return
    raw = message.text.partition(" ")[2]
    try:
        minutes_text, prize = raw.split("|", 1)
        minutes = int(minutes_text.strip())
        prize = prize.strip()
        if minutes < 1 or not prize:
            raise ValueError()
    except ValueError:
        await message.answer("Использование: /giveaway 60 | Наушники (60 — минут до завершения)")
        return
    ends = int(time.time()) + minutes * 60
    con = db()
    cur = con.execute("INSERT INTO giveaways(prize, ends_at, active) VALUES(?,?,1)", (prize, ends))
    gid = cur.lastrowid
    con.commit()
    con.close()
    await message.answer(f"🎉 Розыгрыш #{gid} создан: {prize}\nЗавершится через {minutes} мин.")
    asyncio.create_task(finish_giveaway(gid, ends))


async def finish_giveaway(gid: int, ends: int):
    await asyncio.sleep(max(0, ends - int(time.time())))
    con = db()
    row = con.execute("SELECT prize, active FROM giveaways WHERE id=?", (gid,)).fetchone()
    if not row or not row[1]:
        con.close()
        return
    prize = row[0]
    participants = [r[0] for r in con.execute(
        "SELECT user_id FROM giveaway_entries WHERE giveaway_id=?", (gid,)
    ).fetchall()]
    con.execute("UPDATE giveaways SET active=0 WHERE id=?", (gid,))
    con.commit()
    con.close()
    if participants:
        winner = random.choice(participants)
        await bot.send_message(ADMIN_ID, f"🏆 Розыгрыш #{gid} завершён!\nПриз: {prize}\nПобедитель ID: {winner}")
        try:
            await bot.send_message(winner, f"🏆 Поздравляем! Ты выиграл(а): {prize}\nСвяжись с администратором канала.")
        except Exception:
            pass
        announcement = f"🏆 Розыгрыш завершён!\nПриз: {prize}\nПобедитель: пользователь с ID {winner}"
    else:
        announcement = f"Розыгрыш завершён: {prize}. Участников не было."
    # Notify users who started the bot
    con = db()
    ids = [r[0] for r in con.execute("SELECT user_id FROM users").fetchall()]
    con.close()
    for uid in ids:
        try:
            await bot.send_message(uid, announcement)
            await asyncio.sleep(0.04)
        except Exception:
            pass


async def main():
    # Resume giveaway timers after a restart
    con = db()
    pending = con.execute("SELECT id, ends_at FROM giveaways WHERE active=1").fetchall()
    con.close()
    for gid, ends in pending:
        asyncio.create_task(finish_giveaway(gid, ends))
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
