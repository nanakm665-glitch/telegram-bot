import os
import time
import re
import json
import datetime
import random
import string
import aiohttp
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, MessageHandler, CommandHandler, CallbackQueryHandler, filters, ContextTypes

# ====== الإعدادات ======
TOKEN = os.environ.get("TOKEN", "ضع_التوكن_هنا_كاحتياط")
FISH_API_KEY = os.environ.get("FISH_API_KEY", "ضع_المفتاح_هنا_كاحتياط")
ADMIN_ID = int(os.environ.get("ADMIN_ID", "123456789"))

TRIAL_HOURS = 1
USERS_FILE = "users.json"
CODES_FILE = "codes.json"

VOICES = {
    "iraqi": {"name": "🇮🇶 عراقي", "id": "cae309a32ff94f3f95e9a0793b35b66d"},
    "saudi": {"name": "🇸🇦 سعودي", "id": "7eee0787bf1a476fb0864270853e344a"},
    "syrian": {"name": "🇸🇾 سوري", "id": "c45f7f4efb2d46d88b43ca7dc7a3d54c"},
    "american": {"name": "🇺🇸 أمريكي", "id": "5c8yc2"},
}

user_texts = {}
FISH_URL = "https://api.fish.audio/v1/tts"

def load_json(filename):
    if os.path.exists(filename):
        with open(filename, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}

def save_json(filename, data):
    with open(filename, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=4)

def check_access(user_id):
    if user_id == ADMIN_ID:
        return "لا نهائي (مدير)"

    users = load_json(USERS_FILE)
    user_id_str = str(user_id)
    now = datetime.datetime.now()

    if user_id_str not in users:
        expiry = now + datetime.timedelta(hours=TRIAL_HOURS)
        users[user_id_str] = {"expiry": expiry.isoformat()}
        save_json(USERS_FILE, users)
        return "ساعة واحدة"

    expiry_date = datetime.datetime.fromisoformat(users[user_id_str]["expiry"])
    remaining = expiry_date - now

    if remaining.total_seconds() <= 0:
        return 0
        
    minutes_left = int(remaining.total_seconds() // 60)
    if minutes_left < 60:
        return f"{minutes_left} دقيقة"
    else:
        hours_left = int(remaining.total_seconds() // 3600)
        return f"{hours_left} ساعة"

WELCOME_TEXT = (
    "👋 *أهلاً بك في بوت تحويل النصوص إلى أصوات!*\n\n"
    "🔹 *الخدمات المتاحة:*\n"
    "1. تحويل النصوص إلى أصوات بأصوات مختلفة (عراقي، سعودي، سوري، أمريكي).\n"
    "2. تجربة مجانية لمدة ساعة واحدة للزوار الجدد.\n"
    "3. إمكانية تفعيل اشتراكات بأكواد رسمية.\n\n"
    "⚠️ *تنبيه هام:*\n"
    "البوت لا يزال في *مراحل التطوير الأولية*، وقد يحتوي على أخطاء أو تقلبات تقنية. "
    "نحن نخلي مسؤوليتنا الكاملة عن أي سوء استخدام للبوت أو الأصوات الناتجة عنه. "
    "استخدامك للبوت يعني موافقتك على هذه الشروط.\n\n"
    "📌 للاشتراك أو الدعم، تواصل مع المطور."
)

async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    remaining = check_access(user_id)
    
    if user_id == ADMIN_ID:
        keyboard = [
            [InlineKeyboardButton("🎟️ كود يوم واحد", callback_data="gencode_1")],
            [InlineKeyboardButton("🎟️ كود يومين", callback_data="gencode_2")],
            [InlineKeyboardButton("🎟️ كود أسبوع", callback_data="gencode_7")],
            [InlineKeyboardButton("🎟️ كود شهر", callback_data="gencode_30")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        admin_text = (
            f"👋 أهلاً بك يا مدير.\n"
            f"صلاحيتك: {remaining}\n\n"
            "اضغط على أي زر حتى يصنعلك كود جاهز:"
        )
        await update.message.reply_text(admin_text, reply_markup=reply_markup)
        await update.message.reply_text(WELCOME_TEXT, parse_mode="Markdown")
    else:
        if remaining != 0:
            await update.message.reply_text(WELCOME_TEXT, parse_mode="Markdown")
            await update.message.reply_text(f"⏳ صلاحيتك المتبقية: {remaining}.\nدزلي أي نص، وبعدها تختار الصوت.")
        else:
            await update.message.reply_text("❌ انتهت صلاحيتك.\nللتفعيل، أرسل الكود بهذا الشكل:\n`/activate كودك_هنا`", parse_mode="Markdown")

async def cmd_activate(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("الرجاء إرسال الكود مع الأمر، مثلاً:\n`/activate ABC-123`", parse_mode="Markdown")
        return

    code = context.args[0].upper()
    codes = load_json(CODES_FILE)

    if code not in codes:
        await update.message.reply_text("❌ الكود غير صحيح أو مستخدم من قبل.")
        return

    days_added = codes[code].get("days", 30)
    user_id = update.effective_user.id
    users = load_json(USERS_FILE)
    user_id_str = str(user_id)
    
    now = datetime.datetime.now()
    current_expiry = now
    if user_id_str in users:
        old_expiry = datetime.datetime.fromisoformat(users[user_id_str]["expiry"])
        if old_expiry > now:
            current_expiry = old_expiry

    new_expiry = current_expiry + datetime.timedelta(days=days_added)
    users[user_id_str] = {"expiry": new_expiry.isoformat()}
    save_json(USERS_FILE, users)

    del codes[code]
    save_json(CODES_FILE, codes)

    formatted_date = new_expiry.strftime("%Y-%m-%d")
    formatted_time = new_expiry.strftime("%I:%M %p")
    
    await update.message.reply_text(
        f"✅ تم تفعيل الكود بنجاح!\n\n"
        f"📅 تاريخ الانتهاء: *{formatted_date}*\n"
        f"🕒 الوقت: *{formatted_time}*\n\n"
        f"(تمت إضافة {days_added} يوم لصلاحيتك)",
        parse_mode="Markdown"
    )

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text
    if not text: return

    user_id = update.effective_user.id
    remaining = check_access(user_id)
    
    if remaining == 0:
        await update.message.reply_text("❌ انتهت صلاحيتك.\nللتفعيل أرسل: `/activate كودك_هنا`", parse_mode="Markdown")
        return

    user_texts[user_id] = text

    keyboard = [
        [InlineKeyboardButton("🇮🇶 عراقي", callback_data="voice_iraqi"),
         InlineKeyboardButton("🇸🇦 سعودي", callback_data="voice_saudi")],
        [InlineKeyboardButton("🇸🇾 سوري", callback_data="voice_syrian"),
         InlineKeyboardButton("🇺🇸 أمريكي", callback_data="voice_american")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await update.message.reply_text(f"اختر الصوت (متبقي لك: {remaining}):", reply_markup=reply_markup)

async def text_to_speech(text: str, voice_id: str):
    headers = {
        "Authorization": f"Bearer {FISH_API_KEY}",
        "Content-Type": "application/json",
        "model": "s2.1-pro-free",
    }
    payload = {
        "text": text,
        "reference_id": voice_id,
        "format": "mp3",
        "mp3_bitrate": 128,
        "speed": 1.0,
    }
    async with aiohttp.ClientSession() as session:
        async with session.post(FISH_URL, json=payload, headers=headers) as resp:
            if resp.status != 200:
                raise Exception(f"API Error {resp.status}")
            return await resp.read()

def clean_and_format_text(text: str, is_english: bool = False) -> str:
    if is_english:
        text = re.sub(r'[^\sa-zA-Z0-9.,!?\'"]', '', text)
    else:
        text = re.sub(r'[a-zA-Z0-9]', '', text) 
    text = re.sub(r'\s+', ' ', text).strip()
    if text and not text.endswith(('.', '!', '?', '؟')):
        if not is_english and any(text.startswith(w) for w in ["شلون", "شنو", "ليش", "وين"]): text += "؟"
        else: text += "."
    return text

async def button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id

    if query.data.startswith("gencode_"):
        if user_id != ADMIN_ID: return
        days = int(query.data.split("_")[1])
        code = f"IRAQ-{''.join(random.choices(string.ascii_uppercase + string.digits, k=4))}"
        
        codes = load_json(CODES_FILE)
        codes[code] = {
            "created_at": datetime.datetime.now().isoformat(),
            "days": days
        }
        save_json(CODES_FILE, codes)

        await query.message.reply_text(
            f"✅ تم إنشاء الكود بنجاح!\n\n"
            f"الكود: `{code}`\n"
            f"الصلاحية: {days} يوم\n\n"
            f"انسخ الكود ودزه للمستخدم.",
            parse_mode="Markdown"
        )
        return

    if query.data.startswith("voice_"):
        remaining = check_access(user_id)
        if remaining == 0:
            await query.edit_message_text("❌ انتهت صلاحيتك.")
            return

        voice_key = query.data.replace("voice_", "")
        text = user_texts.get(user_id)
        if not text: return

        await query.edit_message_text(f"جاري التحويل... 🎧")
        file_path = f"voice_{user_id}.mp3"
        
        formatted_text = clean_and_format_text(text, is_english=(voice_key == "american"))
        
        try:
            audio_data = await text_to_speech(formatted_text, VOICES[voice_key]["id"])
            with open(file_path, "wb") as f:
                f.write(audio_data)
            with open(file_path, "rb") as voice_file:
                await query.message.reply_voice(voice=voice_file)
            await query.delete_message()
        except Exception as e:
            await query.edit_message_text(f"❌ حدث خطأ: {e}")
        finally:
            if os.path.exists(file_path): os.remove(file_path)

def start_bot():
    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("activate", cmd_activate))
    app.add_handler(CallbackQueryHandler(button_callback))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    print("البوت يعمل...")
    app.run_polling(drop_pending_updates=True)

def main():
    while True:
        try: start_bot()
        except KeyboardInterrupt: break
        except Exception as e:
            print(f"⚠️ خطأ: {e}\n🔄 إعادة التشغيل...")
        time.sleep(5)

if __name__ == "__main__":
    main()
