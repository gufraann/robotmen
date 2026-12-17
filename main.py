# -*- coding: utf-8 -*-
"""
MUQOBIL MEN (Parallel Self) bot
=================================
G'oya: har bir foydalanuvchi uchun "muqobil olamda yashayotgan ikkinchi
o'zi" yaratiladi -- tasodifiy shahar, kasb, xarakter bilan. Vaqt o'tishi
bilan bu "muqobil men"ning hayoti o'z-o'zidan rivojlanadi: ish o'zgaradi,
uy hayvoni paydo bo'ladi, munosabatlar boshlanadi, g'alati voqealar
sodir bo'ladi. Bot muntazam ravishda "bugun nima bo'lgani" haqida xabar
yuboradi, va siz undan savol so'rasangiz, o'z hayotiy holatidan kelib
chiqib javob beradi.

Hech qanday tashqi API yoki to'lov kerak emas -- hammasi shu fayl
ichida, tasodifiy jadvallar asosida "hikoya" quradi.

Buyruqlar:
  /start          - muqobil "sizni" yaratish (agar hali yo'q bo'lsa)
  /holat          - hozirgi holatini ko'rish (shahar, kasb, kayfiyat va h.k.)
  /savol MATN     - undan biror narsa so'rash
  /xotira         - so'nggi voqealar tarixi
  /qayta          - hammasini unutib, yangidan boshlash
"""

import json
import logging
import os
import random
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from flask import Flask
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes

BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
PORT = int(os.environ.get("PORT", 8080))
DATA_FILE = Path(__file__).parent / "selves.json"

# Har necha soniyada "voqea tasodifiyligini" tekshiramiz (lekin har safar
# emas -- EVENT_CHANCE ehtimollik bilan sodir bo'ladi, shuning uchun
# xabarlar tabiiy, tasodifiy oraliqlarda keladi, spam bo'lmaydi)
TICK_SECONDS = 60 * 30       # har 30 daqiqada bir tekshiramiz
EVENT_CHANCE = 0.12          # har tekshiruvda ~12% ehtimollik bilan voqea

logging.basicConfig(format="%(asctime)s [%(levelname)s] %(message)s", level=logging.INFO)
log = logging.getLogger("parallel_self")


# ----------------------------------------------------------------------
# TASODIFIY JADVALLAR -- hikoyaning "DNK"si
# ----------------------------------------------------------------------

NAMES = [
    "Alisher", "Dilnoza", "Jasur", "Madina", "Sardor", "Nilufar", "Bobur",
    "Shahnoza", "Rustam", "Gulnora", "Davron", "Zarina", "Aziz", "Kamola",
]

CITIES = [
    "Parij", "Tokio", "Dubay", "Istanbul", "Nyu-York", "London", "Seul",
    "Barselona", "Kioto", "Reykyavik", "Buenos-Ayres", "Kaptaun", "Marrakesh",
    "Singapur", "Lissabon", "Toshkent",
]

JOBS = [
    "dasturchi", "oshpaz", "rassom", "sayyoh gid", "musiqa prodyuseri",
    "fermer", "detektiv", "blogger", "me'mor", "astronom", "to'quvchi",
    "sirk artisti", "kitob do'koni egasi", "suv osti fotografi", "soat ustasi",
]

TRAITS = [
    "juda qiziquvchan", "biroz qo'rqoq, lekin mehribon", "o'ta tartibli",
    "xayolparast", "hazilkash", "jim, lekin chuqur fikrlaydigan",
    "doim yangi narsa izlaydigan", "biroz dovdir, lekin omadli",
]

MOODS = [
    "baxtiyor", "charchagan", "hayajonli", "xomush", "ilhomlangan",
    "tashvishli", "tinch", "qiziquvchan", "noziklashgan", "jasur his qilayotgan",
]

PETS = ["mushuk", "it", "to'ti qush", "toshbaqa", "quyon", "baliqcha"]

# Voqea shablonlari -- {job}, {city}, {pet}, {name} o'rniga joriy holat qo'yiladi
EVENTS_NORMAL = [
    "Bugun {job} sifatida kutilmagan muvaffaqiyatga erishdi va o'zi haqida yangicha fikrlay boshladi.",
    "{city} ko'chalarida maqsadsiz sayr qilib, g'alati bir kafega kirib qoldi va u yerda butun kunni o'tkazdi.",
    "Ishxonasida kichik tushunmovchilik bo'ldi, lekin hammasi kulgi bilan tugadi.",
    "Tasodifan eski bir tanishini ko'rib qoldi va ular soatlab suhbatlashishdi.",
    "Yomg'ir ostida qolib, yaqin atrofdagi do'konga qochib kirdi va u yerda qiziq bir kitob topdi.",
    "Bugun hech narsa qilgisi kelmadi, shunchaki uyda choy ichib, derazadan tashqariga qarab o'tirdi.",
    "{city}da yangi bir joy ochilganini eshitib, u yerga bordi va hayratda qoldi.",
    "Ishida yangi loyiha boshlandi, biroz hayajonli va biroz qo'rqinchli tuyuldi unga.",
    "Tush ko'rdi va u tushni hamon unuta olmayapti, nimadir alohida ahamiyatli tuyulyapti.",
    "Bugun hech kim bilan gaplashmadi, faqat {pet} bilan uzoq suhbatlashdi (albatta, javob kelmadi).",
    "Eski bir sevimli narsasini topib, bolalikni eslab ketdi.",
    "{job} ishida kichik bir yangilik kiritdi, bu uni juda mamnun qildi.",
]

EVENTS_JOB_CHANGE = [
    "Kutilmaganda {job} kasbini tashlab, butunlay boshqa yo'nalishga o'tishga qaror qildi!",
    "Yangi ish taklifi oldi va {job} bo'lib ishlashni boshladi -- hali hayajon bilan o'rganmoqda.",
]

EVENTS_CITY_MOVE = [
    "Hayotida katta qaror qabul qildi: {city} shahriga ko'chib o'tdi!",
    "Uzoq o'ylab yurgan narsasini amalga oshirdi -- {city}ga joylashdi.",
]

EVENTS_PET = [
    "Ko'chada yolg'iz qolgan {pet} topdi va uni uyiga olib ketdi. Endi ikkalasi birga.",
    "Do'stidan kichik bir {pet} sovg'a oldi, va bu uning kunini butunlay o'zgartirdi.",
]

EVENTS_RELATIONSHIP = [
    "Kutilmagan joyda qiziqarli odam bilan tanishdi, va ular yana uchrashishga kelishib olishdi.",
    "Yaqinlaridan biri bilan chuqur, ochiq suhbat qurdi -- munosabatlari yangi bosqichga o'tdi.",
    "Kimgadir yoqib qolganini sezdi, lekin hali buni o'ziga ham tan olmayapti.",
]

QUESTION_KEYWORDS = {
    "ish": [
        "Ishim haqida so'rayapsizmi? Hozir {job} bo'lib ishlayman, {mood} his qilyapman shu haqda.",
        "{job} bo'lishi ba'zan charchatadi, lekin umuman yoqadi menga.",
    ],
    "sevgi": [
        "Munosabatlar haqida... hozircha bu mavzuda aniq bir narsa deyolmayman.",
        "Yurak ishlari murakkab, lekin umid bor deyishim mumkin.",
    ],
    "kayfiyat": [
        "Hozir o'zimni {mood} his qilyapman, rostini aytsam.",
        "Kayfiyatim {mood}, nega ekanini o'zim ham to'liq tushunmayapman.",
    ],
    "qayerdasan": [
        "Hozir {city}da yashayapman, bu yer menga juda mos keladi.",
        "{city}dan yozyapman sizga hozir.",
    ],
    "kim": [
        "Men {name}man, {city}da yashayman, {job} bo'lib ishlayman. {trait} odamman, deyishadi.",
    ],
}

DEFAULT_ANSWERS = [
    "Qiziq savol... hozircha bunga aniq javobim yo'q, lekin o'ylab ko'raman.",
    "Bilasizmi, {mood} holatda bo'lganim uchun bu haqda hozir chuqur fikrlay olmayapman.",
    "Bu haqda keyinroq gaplashsak bo'ladimi? Hozir boshqa fikrlar band qilib qo'ygan meni.",
    "{city}da bunday savollarga odatda kofye ustida javob beriladi -- keling, xayolan shunday qilaylik.",
]


def pick(lst):
    return random.choice(lst)


def fmt(template, state):
    return template.format(
        job=state["job"], city=state["city"], pet=state.get("pet") or "uy hayvoni",
        name=state["name"], mood=state["mood"], trait=state["trait"],
    )


# ----------------------------------------------------------------------
# HOLATNI SAQLASH
# ----------------------------------------------------------------------

def load_all():
    if DATA_FILE.exists():
        try:
            return json.loads(DATA_FILE.read_text(encoding="utf-8"))
        except Exception:
            log.exception("selves.json o'qib bo'lmadi")
    return {}


def save_all(data):
    DATA_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


SELVES = load_all()


def new_self():
    return {
        "name": pick(NAMES),
        "city": pick(CITIES),
        "job": pick(JOBS),
        "trait": pick(TRAITS),
        "mood": pick(MOODS),
        "pet": None,
        "relationship": "yolg'iz",
        "history": [],
        "created_ts": time.time(),
    }


def add_history(state, text):
    state["history"].append({"ts": time.time(), "text": text})
    state["history"] = state["history"][-30:]  # oxirgi 30 tasini saqlaymiz


# ----------------------------------------------------------------------
# BUYRUQLAR
# ----------------------------------------------------------------------

INTRO_TEXT = (
    "MUQOBIL MEN\n\n"
    "Boshqa bir olamda, boshqa bir hayot kechirayotgan \"sizning\" "
    "ikkinchi versiyangiz paydo bo'ldi. Uning hayoti o'z-o'zidan "
    "davom etadi -- vaqti-vaqti bilan sizga nima bo'layotgani haqida "
    "yozib turadi.\n\n"
    "Buyruqlar:\n"
    "/holat - hozirgi ahvolini ko'rish\n"
    "/savol MATN - undan nimadir so'rash\n"
    "/xotira - so'nggi voqealar tarixi\n"
    "/qayta - hammasini unutib, yangi hayot bilan boshlash"
)


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = str(update.effective_chat.id)
    if chat_id not in SELVES:
        SELVES[chat_id] = new_self()
        save_all(SELVES)
        s = SELVES[chat_id]
        await update.message.reply_text(
            f"{INTRO_TEXT}\n\n"
            f"---\n"
            f"Ism: {s['name']}\n"
            f"Shahar: {s['city']}\n"
            f"Kasb: {s['job']}\n"
            f"Xarakter: {s['trait']}\n\n"
            f"Hayoti hozirgina boshlandi..."
        )
    else:
        await update.message.reply_text(
            f"{INTRO_TEXT}\n\n(Sizning muqobil \"men\"ingiz allaqachon mavjud -- /holat bilan ko'ring.)"
        )


async def cmd_holat(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = str(update.effective_chat.id)
    if chat_id not in SELVES:
        await update.message.reply_text("Hali \"muqobil men\"ingiz yo'q. /start yozing.")
        return
    s = SELVES[chat_id]
    days = int((time.time() - s["created_ts"]) / 86400)
    pet_text = f"\nUy hayvoni: {s['pet']}" if s.get("pet") else ""
    text = (
        f"{s['name']} -- {days} kundan beri yashayapti\n\n"
        f"Shahar: {s['city']}\n"
        f"Kasb: {s['job']}\n"
        f"Xarakter: {s['trait']}\n"
        f"Hozirgi kayfiyat: {s['mood']}\n"
        f"Munosabat holati: {s['relationship']}"
        f"{pet_text}\n\n"
        f"Jami voqealar soni: {len(s['history'])}"
    )
    await update.message.reply_text(text)


async def cmd_xotira(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = str(update.effective_chat.id)
    if chat_id not in SELVES:
        await update.message.reply_text("Hali \"muqobil men\"ingiz yo'q. /start yozing.")
        return
    s = SELVES[chat_id]
    if not s["history"]:
        await update.message.reply_text("Hali hech qanday voqea bo'lmadi. Biroz kuting...")
        return
    lines = []
    for ev in s["history"][-10:]:
        date_str = datetime.fromtimestamp(ev["ts"]).strftime("%d.%m %H:%M")
        lines.append(f"[{date_str}] {ev['text']}")
    await update.message.reply_text("So'nggi voqealar:\n\n" + "\n\n".join(lines))


async def cmd_savol(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = str(update.effective_chat.id)
    if chat_id not in SELVES:
        await update.message.reply_text("Hali \"muqobil men\"ingiz yo'q. /start yozing.")
        return
    question = " ".join(context.args).strip().lower()
    if not question:
        await update.message.reply_text("Foydalanish: /savol Qayerdasan?")
        return
    s = SELVES[chat_id]
    answer = None
    for keyword, templates in QUESTION_KEYWORDS.items():
        if keyword in question:
            answer = fmt(pick(templates), s)
            break
    if not answer:
        answer = fmt(pick(DEFAULT_ANSWERS), s)
    await update.message.reply_text(answer)


async def cmd_qayta(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = str(update.effective_chat.id)
    SELVES[chat_id] = new_self()
    save_all(SELVES)
    s = SELVES[chat_id]
    await update.message.reply_text(
        f"Eskisi unutildi. Yangi hayot boshlandi:\n\n"
        f"Ism: {s['name']}\nShahar: {s['city']}\nKasb: {s['job']}\nXarakter: {s['trait']}"
    )


# ----------------------------------------------------------------------
# FON JARAYONI: VOQEALARNI TASODIFIY RAVISHDA YARATISH
# ----------------------------------------------------------------------

async def tick(context: ContextTypes.DEFAULT_TYPE):
    changed = False
    for chat_id, s in list(SELVES.items()):
        if random.random() > EVENT_CHANCE:
            continue  # bu safar hech narsa bo'lmadi

        roll = random.random()
        if roll < 0.06:
            text = fmt(pick(EVENTS_JOB_CHANGE), s)
            s["job"] = pick([j for j in JOBS if j != s["job"]])
        elif roll < 0.10:
            text = fmt(pick(EVENTS_CITY_MOVE), s)
            s["city"] = pick([c for c in CITIES if c != s["city"]])
        elif roll < 0.18 and not s.get("pet"):
            s["pet"] = pick(PETS)
            text = fmt(pick(EVENTS_PET), s)
        elif roll < 0.30:
            text = fmt(pick(EVENTS_RELATIONSHIP), s)
            if "tanishdi" in text or "uchrashishga" in text:
                s["relationship"] = "kimdir bilan tanishgan"
        else:
            text = fmt(pick(EVENTS_NORMAL), s)

        s["mood"] = pick(MOODS)
        add_history(s, text)
        changed = True
        try:
            await context.bot.send_message(chat_id=int(chat_id), text=f"[{s['name']}] {text}")
        except Exception:
            log.exception("Xabar yuborishda xato: %s", chat_id)

    if changed:
        save_all(SELVES)


# ----------------------------------------------------------------------
# RENDER UXLAB QOLMASLIGI UCHUN KICHIK WEB SERVER
# ----------------------------------------------------------------------

flask_app = Flask(__name__)


@flask_app.route("/")
def home():
    return "Muqobil Men boti ishlayapti!"


def run_flask():
    flask_app.run(host="0.0.0.0", port=PORT)


# ----------------------------------------------------------------------
# ASOSIY
# ----------------------------------------------------------------------

def main():
    if not BOT_TOKEN:
        print("XATOLIK: BOT_TOKEN environment variable topilmadi.")
        return

    threading.Thread(target=run_flask, daemon=True).start()

    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("holat", cmd_holat))
    app.add_handler(CommandHandler("xotira", cmd_xotira))
    app.add_handler(CommandHandler("savol", cmd_savol))
    app.add_handler(CommandHandler("qayta", cmd_qayta))
    app.job_queue.run_repeating(tick, interval=TICK_SECONDS, first=30)

    log.info("Muqobil Men boti ishga tushdi.")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
