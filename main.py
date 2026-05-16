import logging
import random
import sqlite3
import asyncio
import io
from datetime import datetime
from os import getenv
from dotenv import load_dotenv
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.types import (
    ReplyKeyboardMarkup, KeyboardButton, ReplyKeyboardRemove,
    InlineKeyboardMarkup, InlineKeyboardButton, FSInputFile, BufferedInputFile
)
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage

# ReportLab — PDF yaratish uchun
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.units import cm
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable
)
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER, TA_LEFT
load_dotenv()
# ============================================================
# TOKEN
# ============================================================
API_TOKEN =getenv("BOT_TOKEN")

logging.basicConfig(level=logging.INFO)

bot = Bot(token=API_TOKEN)
storage = MemoryStorage()
dp = Dispatcher(storage=storage)

# ============================================================
# FSM STATES
# ============================================================
class QuizState(StatesGroup):
    asking_name      = State()
    asking_surname   = State()
    in_quiz          = State()

# ============================================================
# DATABASE  (avtomatik migration: eski 3-ustunli jadval → 5-ustunli)
# ============================================================
conn   = sqlite3.connect("database.db")
cursor = conn.cursor()

# Avval jadvalni yaratamiz (agar yo'q bo'lsa)
cursor.execute("""
CREATE TABLE IF NOT EXISTS users (
    user_id  INTEGER,
    name     TEXT,
    surname  TEXT,
    score    INTEGER,
    date     TEXT
)
""")
conn.commit()

# Eski jadvalda surname va date ustunlari yo'q bo'lishi mumkin — tekshirib qo'shamiz
existing_columns = [row[1] for row in cursor.execute("PRAGMA table_info(users)").fetchall()]
if "surname" not in existing_columns:
    cursor.execute("ALTER TABLE users ADD COLUMN surname TEXT DEFAULT ''")
    conn.commit()
if "date" not in existing_columns:
    cursor.execute("ALTER TABLE users ADD COLUMN date TEXT DEFAULT ''")
    conn.commit()

# ============================================================
# SAVOL BANKI  (30 ta savol)
# ============================================================
ALL_QUESTIONS = [
    # --- Python asoslari ---
    {"question": "Python kim tomonidan yaratilgan?",
     "options": ["Guido van Rossum", "Elon Musk", "Bill Gates", "Linus Torvalds"],
     "answer":  "Guido van Rossum"},
    {"question": "Python qaysi yilda yaratilgan?",
     "options": ["1991", "2005", "2015", "1980"],
     "answer":  "1991"},
    {"question": "Python qaysi toifadagi til?",
     "options": ["Interpreted / Dinamik", "Compiled / Statik", "Assembly tili", "Markup tili"],
     "answer":  "Interpreted / Dinamik"},
    {"question": "Python faylining kengaytmasi?",
     "options": [".py", ".pt", ".pyt", ".pyth"],
     "answer":  ".py"},
    {"question": "print() funksiyasi nima qiladi?",
     "options": ["Ekranga chiqaradi", "O'chiradi", "Saqlaydi", "Yuklaydi"],
     "answer":  "Ekranga chiqaradi"},
    {"question": "Python-da muloqa oynasi yaratish uchun qaysi modul ishlatiladi?",
     "options": ["tkinter", "django", "flask", "numpy"],
     "answer":  "tkinter"},


    # --- Ma'lumot turlari ---
    {"question": "Python-da butun son turi qanday nomlanadi?",
     "options": ["int", "integer", "num", "whole"],
     "answer":  "int"},
    {"question": "True va False qaysi ma'lumot turiga kiradi?",
     "options": ["bool", "str", "int", "float"],
     "answer":  "bool"},
    {"question": "Python-da ro'yxat (list) qanday yoziladi?",
     "options": ["[1, 2, 3]", "{1, 2, 3}", "(1, 2, 3)", "<1, 2, 3>"],
     "answer":  "[1, 2, 3]"},
    {"question": "Lug'at (dictionary) qanday yaratiladi?",
     "options": ['{"kalit": "qiymat"}', '["kalit", "qiymat"]', '("kalit", "qiymat")', '{"kalit", "qiymat"}'],
     "answer":  '{"kalit": "qiymat"}'},
    {"question": "len() funksiyasi nima qaytaradi?",
     "options": ["Elementlar sonini", "Birinchi elementni", "Oxirgi elementni", "O'rtacha qiymatni"],
     "answer":  "Elementlar sonini"},
    {"question": "type() funksiyasi nima qiladi?",
     "options": ["Ma'lumot turini qaytaradi", "Qiymatni o'zgartiradi", "O'chiradi", "Nusxa oladi"],
     "answer":  "Ma'lumot turini qaytaradi"},

    # --- Operatorlar ---
    {"question": "Python-da qoldiqni topish operatori qaysi?",
     "options": ["%", "//", "**", "/"],
     "answer":  "%"},
    {"question": "Python-da darajaga ko'tarish operatori?",
     "options": ["**", "^", "^^", "pow"],
     "answer":  "**"},
    {"question": "== operatori nima tekshiradi?",
     "options": ["Tenglikni", "Kattani", "Kichikni", "Belgilashni"],
     "answer":  "Tenglikni"},
    {"question": "and operatori qaysi tilda mantiqiy VA?",
     "options": ["Python", "Java", "C++", "JavaScript"],
     "answer":  "Python"},

    # --- Oqim boshqaruvi ---
    {"question": "Python-da shartli operator kalit so'zi?",
     "options": ["if", "when", "case", "check"],
     "answer":  "if"},
    {"question": "for tsikli nima uchun ishlatiladi?",
     "options": ["Takrorlash uchun", "Funksiya uchun", "Saqlash uchun", "Chiqish uchun"],
     "answer":  "Takrorlash uchun"},
    {"question": "while tsiklini to'xtatuvchi kalit so'z?",
     "options": ["break", "stop", "exit", "end"],
     "answer":  "break"},
    {"question": "range(5) qancha element beradi?",
     "options": ["5", "6", "4", "10"],
     "answer":  "5"},

    # --- Funksiyalar ---
    {"question": "Funksiya aniqlash kalit so'zi?",
     "options": ["def", "fun", "func", "function"],
     "answer":  "def"},
    {"question": "Funksiyadan qiymat qaytarish uchun?",
     "options": ["return", "give", "send", "output"],
     "answer":  "return"},
    {"question": "Lambda funksiya nima?",
     "options": ["Nomi yo'q kichik funksiya", "Katta sinf", "Tsikl turi", "Modul"],
     "answer":  "Nomi yo'q kichik funksiya"},

    # --- OOP ---
    {"question": "Sinf (class) yaratish kalit so'zi?",
     "options": ["class", "cls", "object", "type"],
     "answer":  "class"},
    {"question": "Ob'ektning birinchi parametri odatda?",
     "options": ["self", "this", "me", "obj"],
     "answer":  "self"},
    {"question": "Konstruktor metodi?",
     "options": ["__init__", "__start__", "__new__", "__build__"],
     "answer":  "__init__"},

    # --- Modullar ---
    {"question": "Python-da modul import qilish?",
     "options": ["import", "include", "require", "use"],
     "answer":  "import"},
    {"question": "Tasodifiy son beruvchi modul?",
     "options": ["random", "math", "os", "sys"],
     "answer":  "random"},
    {"question": "Sana va vaqt bilan ishlash moduli?",
     "options": ["datetime", "time_module", "calendar", "clock"],
     "answer":  "datetime"},
    {"question": "Python-da fayl ochish funksiyasi?",
     "options": ["open()", "file()", "read()", "load()"],
     "answer":  "open()"},
]

# ============================================================
# YORDAMCHI FUNKSIYALAR
# ============================================================
def build_main_menu():
    kb = [[KeyboardButton(text="🚀 Testni boshlash")],
          [KeyboardButton(text="🏆 Reyting"), KeyboardButton(text="ℹ️ Ma'lumot")]]
    return ReplyKeyboardMarkup(keyboard=kb, resize_keyboard=True)


def build_answer_keyboard(options: list[str]) -> InlineKeyboardMarkup:
    """Inline tugmalar — har bir variant alohida qatorda"""
    buttons = [[InlineKeyboardButton(text=opt, callback_data=f"ans:{opt}")]
               for opt in options]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


# ============================================================
# PDF SERTIFIKAT
# ============================================================
def create_pdf_certificate(name: str, surname: str, percent: int, rank: str) -> bytes:
    """
    Chiroyli A4 PDF sertifikat yaratadi va bytes qaytaradi.
    """
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=2*cm, leftMargin=2*cm,
        topMargin=2*cm, bottomMargin=2*cm
    )

    W, H = A4
    gold    = colors.HexColor("#C9A227")
    dark    = colors.HexColor("#1A1A2E")
    accent  = colors.HexColor("#16213E")
    light   = colors.HexColor("#F5F5F5")
    green_c = colors.HexColor("#2ECC71")
    red_c   = colors.HexColor("#E74C3C")
    blue_c  = colors.HexColor("#3498DB")

    styles = getSampleStyleSheet()

    def ps(name_s, **kw):
        return ParagraphStyle(name_s, parent=styles["Normal"], **kw)

    title_style = ps("Title2",
        fontSize=26, leading=32, textColor=gold,
        alignment=TA_CENTER, fontName="Helvetica-Bold")

    sub_style = ps("Sub",
        fontSize=13, leading=18, textColor=dark,
        alignment=TA_CENTER, fontName="Helvetica")

    label_style = ps("Label",
        fontSize=12, leading=16, textColor=accent,
        alignment=TA_CENTER, fontName="Helvetica-Bold")

    name_style = ps("Name",
        fontSize=22, leading=28, textColor=dark,
        alignment=TA_CENTER, fontName="Helvetica-Bold")

    small_style = ps("Small",
        fontSize=10, leading=14, textColor=colors.grey,
        alignment=TA_CENTER)

    # ---- qiymatga qarab rang ----
    if percent >= 90:
        score_color = green_c
    elif percent >= 70:
        score_color = blue_c
    elif percent >= 50:
        score_color = gold
    else:
        score_color = red_c

    score_style = ps("Score",
        fontSize=40, leading=48, textColor=score_color,
        alignment=TA_CENTER, fontName="Helvetica-Bold")

    rank_style = ps("Rank",
        fontSize=18, leading=24, textColor=gold,
        alignment=TA_CENTER, fontName="Helvetica-Bold")

    story = []

    # ── Sarlavha bloki ──────────────────────────────────────
    story.append(Spacer(1, 0.3*cm))
    story.append(HRFlowable(width="100%", thickness=3, color=gold, spaceAfter=8))

    story.append(Paragraph("🎓  SMART TEST  🎓", title_style))
    story.append(Spacer(1, 0.2*cm))
    story.append(Paragraph("SERTIFIKAT", ps("S2",
        fontSize=14, leading=18, textColor=accent,
        alignment=TA_CENTER, fontName="Helvetica-Bold",
        letterSpacing=6)))

    story.append(Spacer(1, 0.2*cm))
    story.append(HRFlowable(width="100%", thickness=1, color=gold, spaceAfter=16))

    # ── Matn ────────────────────────────────────────────────
    story.append(Paragraph("Ushbu sertifikat taqdim etiladi", sub_style))
    story.append(Spacer(1, 0.5*cm))

    story.append(Paragraph(f"{surname}  {name}", name_style))
    story.append(Spacer(1, 0.2*cm))
    story.append(HRFlowable(width="60%", thickness=1, color=colors.lightgrey, spaceAfter=10))

    story.append(Paragraph("Python bilimlarini muvaffaqiyatli tekshirgan holda", sub_style))
    story.append(Spacer(1, 0.8*cm))

    # ── Natija kartasi ───────────────────────────────────────
    table_data = [
        [Paragraph("📊 NATIJA", label_style),
         Paragraph("🏅 DARAJA", label_style),
         Paragraph("📅 SANA", label_style)],
        [Paragraph(f"{percent}%", score_style),
         Paragraph(rank, rank_style),
         Paragraph(datetime.now().strftime("%d.%m.%Y"), ps("DateVal",
             fontSize=16, leading=20, textColor=dark,
             alignment=TA_CENTER, fontName="Helvetica-Bold"))],
    ]


    col_w = [(W - 4*cm) / 3] * 3
    tbl = Table(table_data, colWidths=col_w, rowHeights=[1*cm, 2.5*cm])
    tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), accent),
        ("BACKGROUND", (0, 1), (-1, 1), light),
        ("GRID",       (0, 0), (-1, -1), 1, colors.white),
        ("ROUNDEDCORNERS", [8]),
        ("TOPPADDING",    (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
        ("LEFTPADDING",   (0, 0), (-1, -1), 6),
        ("RIGHTPADDING",  (0, 0), (-1, -1), 6),
    ]))
    story.append(tbl)
    story.append(Spacer(1, 0.8*cm))

    # ── Ko'rsatkich -------------------------------------------
    bar_data = [["0%", "50%", "70%", "90%", "100%"]]
    bar_tbl  = Table(bar_data, colWidths=[(W-4*cm)/5]*5, rowHeights=[0.6*cm])
    bar_tbl.setStyle(TableStyle([
        ("ALIGN",      (0, 0), (-1, -1), "CENTER"),
        ("FONTSIZE",   (0, 0), (-1, -1), 9),
        ("TEXTCOLOR",  (0, 0), (-1, -1), colors.grey),
        ("BACKGROUND", (0, 0), (0, 0), colors.HexColor("#FFCCCC")),
        ("BACKGROUND", (1, 0), (1, 0), colors.HexColor("#FFEEAA")),
        ("BACKGROUND", (2, 0), (2, 0), colors.HexColor("#AAD4FF")),
        ("BACKGROUND", (3, 0), (-1, 0), colors.HexColor("#AAFFCC")),
        ("GRID", (0,0),(-1,-1),0.5, colors.white),
    ]))
    story.append(bar_tbl)
    story.append(Spacer(1, 1*cm))

    # ── Izoh ─────────────────────────────────────────────────
    if percent >= 90:
        badge_text = "🌟 Mukammal natija! Siz Python bo'yicha yuqori darajada bilimga egasiz."
    elif percent >= 70:
        badge_text = "👍 Zo'r natija! Python asoslarini yaxshi o'zlashtirdingiz."
    elif percent >= 50:
        badge_text = "✅ Yaxshi natija! Bilimlaringizni yanada oshirishingiz mumkin."
    else:
        badge_text = "📚 Davom eting! Ko'proq mashq qilsangiz albatta muvaffaqiyat qozonasiz."

    story.append(Paragraph(badge_text, ps("Badge",
        fontSize=11, leading=16, textColor=dark,
        alignment=TA_CENTER,
        backColor=colors.HexColor("#F0F4FF"),
        borderPadding=(8, 16, 8, 16))))

    story.append(Spacer(1, 1.2*cm))
    story.append(HRFlowable(width="100%", thickness=2, color=gold, spaceBefore=4))
    story.append(Spacer(1, 0.2*cm))

    story.append(Paragraph(
        "Smart Test Bot  •  @SmartTestUzbot  •  Powered by Python & aiogram",
        small_style))

    doc.build(story)
    buffer.seek(0)
    return buffer.read()


# ============================================================
# HANDLERS
# ============================================================

# /start
@dp.message(Command("start"))
async def cmd_start(message: types.Message, state: FSMContext):
    await state.clear()
    await message.answer(
        "👋 <b>Smart Test Botga xush kelibsiz!</b>\n\n"
        "Bu bot sizning Python bilimlaringizni tekshiradi.\n"
        "Test yakunida <b>PDF sertifikat</b> beriladi.\n\n"
        "Pastdagi tugmani bosing va boshlang! ⬇️",
        parse_mode="HTML",
        reply_markup=build_main_menu()
    )

# Ma'lumot
@dp.message(F.text == "ℹ️ Ma'lumot")
async def cmd_info(message: types.Message):
    await message.answer(
        "ℹ️ <b>Smart Test Bot haqida:</b>\n\n"
        "• 30 ta Python savoli mavjud\n"
        "• Har safar 10 ta tasodifiy savol beriladi\n"
        "• Inline tugmalar orqali javob berasiz\n"
        "• 50%+ natijada chiroyli PDF sertifikat olasiz\n\n"
        "<b>Darajalar:</b>\n"
        "🥇 90% va undan yuqori — Mukammal\n"
        "🥈 70–89% — Yaxshi\n"
        "🥉 50–69% — Qoniqarli\n"
        "❌ 50% dan past — Sertifikat yo'q",
        parse_mode="HTML"
    )


# Reyting
@dp.message(F.text == "🏆 Reyting")
async def cmd_rating(message: types.Message):
    rows = cursor.execute(
        "SELECT name, surname, score, date FROM users ORDER BY score DESC LIMIT 10"
    ).fetchall()
    if not rows:
        await message.answer("Hali hech kim test topshirmagan. Birinchi bo'ling! 🚀")
        return
    text = "🏆 <b>Top-10 Reyting:</b>\n\n"
    medals = ["🥇","🥈","🥉"] + ["🔹"]*7
    for i, (n, s, sc, d) in enumerate(rows):
        text += f"{medals[i]} <b>{i+1}. {s} {n}</b> — {sc}%  <i>({d})</i>\n"
    await message.answer(text, parse_mode="HTML")

# Testni boshlash — ism so'rash
@dp.message(F.text == "🚀 Testni boshlash")
async def ask_name(message: types.Message, state: FSMContext):
    await state.set_state(QuizState.asking_name)
    await message.answer(
        "📝 Iltimos, <b>ismingizni</b> kiriting:",
        parse_mode="HTML",
        reply_markup=ReplyKeyboardRemove()
    )

@dp.message(QuizState.asking_name)
async def ask_surname(message: types.Message, state: FSMContext):
    await state.update_data(name=message.text.strip())
    await state.set_state(QuizState.asking_surname)
    await message.answer("📝 Endi <b>familiyangizni</b> kiriting:", parse_mode="HTML")

@dp.message(QuizState.asking_surname)
async def start_quiz(message: types.Message, state: FSMContext):
    await state.update_data(surname=message.text.strip())
    questions = random.sample(ALL_QUESTIONS, 10)
    await state.update_data(questions=questions, current=0, correct=0)
    await state.set_state(QuizState.in_quiz)
    await send_question(message.from_user.id, state)

# ---- Savol yuborish ----
async def send_question(user_id: int, state: FSMContext):
    data    = await state.get_data()
    current = data["current"]
    questions = data["questions"]

    if current >= len(questions):
        await finish_test(user_id, state)
        return

    q       = questions[current]
    options = list(q["options"])
    random.shuffle(options)
    await state.update_data(options=options)

    progress = f"📋 Savol {current+1}/{len(questions)}"
    text     = f"{progress}\n\n❓ <b>{q['question']}</b>"

    await bot.send_message(
        user_id, text,
        parse_mode="HTML",
        reply_markup=build_answer_keyboard(options)
    )

# ---- Inline javob qayta ishlash ----
@dp.callback_query(F.data.startswith("ans:"), QuizState.in_quiz)
async def process_answer(call: types.CallbackQuery, state: FSMContext):
    chosen = call.data[4:]
    data   = await state.get_data()
    current = data["current"]
    q       = data["questions"][current]
    correct = data["correct"]

    is_right = (chosen == q["answer"])
    if is_right:
        correct += 1
        feedback = "✅ To'g'ri!"
    else:
        feedback = f"❌ Noto'g'ri. To'g'ri javob: <b>{q['answer']}</b>"

    await call.message.edit_reply_markup(reply_markup=None)
    await call.message.answer(feedback, parse_mode="HTML")
    await call.answer()

    await state.update_data(current=current+1, correct=correct)
    await send_question(call.from_user.id, state)

# ---- Test yakunlash ----
async def finish_test(user_id: int, state: FSMContext):
    data    = await state.get_data()
    correct = data["correct"]
    total   = len(data["questions"])
    percent = int((correct / total) * 100)
    name    = data.get("name", "Foydalanuvchi")
    surname = data.get("surname", "")

    if percent >= 90:
        rank = "🥇 Mukammal"
    elif percent >= 70:
        rank = "🥈 Yaxshi"
    elif percent >= 50:
        rank = "🥉 Qoniqarli"
    else:
        rank = "❌ Sertifikatsiz"

    # DB
    cursor.execute(
        "INSERT INTO users VALUES (?, ?, ?, ?, ?)",
        (user_id, name, surname, percent, datetime.now().strftime("%d.%m.%Y"))
    )
    conn.commit()

    result_text = (
        f"🏁 <b>Test yakunlandi!</b>\n\n"
        f"👤 {surname} {name}\n"
        f"✅ To'g'ri javoblar: <b>{correct}/{total}</b>\n"
        f"📊 Natija: <b>{percent}%</b>\n"
        f"🏅 Daraja: <b>{rank}</b>"
    )


    inline_back = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="🔄 Qayta urinish", callback_data="restart"),
        InlineKeyboardButton(text="🏆 Reyting", callback_data="show_rating"),
    ]])

    await bot.send_message(user_id, result_text,
                           parse_mode="HTML", reply_markup=inline_back)

    await state.clear()

    if percent >= 50:
        await bot.send_message(user_id, "⏳ PDF sertifikat tayyorlanmoqda...")
        pdf_bytes = create_pdf_certificate(name, surname, percent, rank)
        filename  = f"sertifikat_{name}_{surname}.pdf"
        await bot.send_document(
            user_id,
            BufferedInputFile(pdf_bytes, filename=filename),
            caption=f"🎓 <b>{surname} {name}</b> — sertifikatingiz tayyor!\n📊 Natija: {percent}%",
            parse_mode="HTML"
        )

    # Menuni qayta ko'rsatish
    await bot.send_message(user_id, "🏠 Asosiy menyu:",
                           reply_markup=build_main_menu())

# ---- Inline tugmalar (natija ekranida) ----
@dp.callback_query(F.data == "restart")
async def cb_restart(call: types.CallbackQuery, state: FSMContext):
    await call.answer()
    await call.message.answer(
        "📝 Qayta test uchun <b>ismingizni</b> kiriting:",
        parse_mode="HTML",
        reply_markup=ReplyKeyboardRemove()
    )
    await state.set_state(QuizState.asking_name)

@dp.callback_query(F.data == "show_rating")
async def cb_rating(call: types.CallbackQuery):
    rows = cursor.execute(
        "SELECT name, surname, score, date FROM users ORDER BY score DESC LIMIT 10"
    ).fetchall()
    if not rows:
        await call.answer("Hali hech kim yo'q!", show_alert=True)
        return
    text = "🏆 <b>Top-10:</b>\n\n"
    for i, (n, s, sc, d) in enumerate(rows):
        medals = ["🥇","🥈","🥉"] + ["🔹"]*7
        text += f"{medals[i]} {i+1}. <b>{s} {n}</b> — {sc}%\n"
    await call.message.answer(text, parse_mode="HTML")
    await call.answer()

# ============================================================
# MAIN
# ============================================================
async def main():
    print("✅ Smart Test Bot ishga tushdi!")
    await dp.start_polling(bot)

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("Bot to'xtatildi.")
