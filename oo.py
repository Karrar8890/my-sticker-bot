import io
import json
import logging
from PIL import Image
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, ChatMember, InputFile, InputSticker
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes, CallbackQueryHandler
# --- إعدادات البوت الأساسية ---

TOKEN = '8292443454:AAE3Obi0aC0_OSatMqXFMtHmJTu90d0BPM8'
OWNER_USERNAME = 'x_3w3'   # يوزر المالك بدون @
DATA_FILE = 'bot_database.json'

# --- إعداد السجلات ---
logging.basicConfig(format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO)

# --- إدارة قاعدة البيانات ---
def load_db():
    try:
        with open(DATA_FILE, 'r') as f:
            data = json.load(f)
        
        # التأكد من وجود كل المفاتيح المطلوبة (للأمان من الـ KeyError)
        if "users" not in data: data["users"] = []
        if "groups" not in data: data["groups"] = []
        if "channels" not in data: data["channels"] = []
        if "user_packs" not in data: data["user_packs"] = {}
        if "pack_owner" not in data: data["pack_owner"] = {}
        
        return data
    except:
        # إذا فشل التحميل أو الملف غير موجود، أنشئ قاعدة بيانات نظيفة
        return {
            "users": [],
            "groups": [],
            "channels": [],
            "user_packs": {},
            "pack_owner": {}
        }

def save_db(data):
    with open(DATA_FILE, 'w') as f:
        json.dump(data, f)

# --- دالة التحقق من الاشتراك الإجباري ---
async def is_subscribed(user_id, context):
    db = load_db()
    if not db['channels']:
        return True
    for ch_id in db['channels']:
        try:
            member = await context.bot.get_chat_member(chat_id=ch_id, user_id=user_id)
            if member.status in [ChatMember.LEFT, ChatMember.KICKED]:
                return False
        except:
            continue
    return True

# --- دالة إنشاء زر الرجوع العام ---
def back_button(callback_data='back'):
    return InlineKeyboardMarkup([[InlineKeyboardButton("🔙 رجوع", callback_data=callback_data)]])

# --- قوائم الأزرار ---
def get_admin_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📊 الإحصائيات", callback_data='admin_stats'),
         InlineKeyboardButton("📢 إذاعة", callback_data='admin_broadcast')],
        [InlineKeyboardButton("🔗 إدارة القنوات", callback_data='admin_channels')],
        [InlineKeyboardButton("✨ وضع المستخدم", callback_data='admin_user_mode')]
    ])

def get_user_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("➕ صنع حزمة", callback_data='user_new_pack'),
         InlineKeyboardButton("🖼 إضافة ملصق", callback_data='user_add_sticker')],
        [InlineKeyboardButton("📋 نسخ ملصق", callback_data='user_copy_sticker')]
    ])

def get_channels_management_keyboard(db):
    channels = db.get('channels', [])
    keyboard = []
    for ch in channels:
        # حساب عدد المستخدمين في القناة (تقريبي)
        member_count = "?"
        keyboard.append([InlineKeyboardButton(f"📢 {ch} (👥 {member_count})", callback_data=f"channel_info_{ch}")])
    keyboard.append([InlineKeyboardButton("➕ إضافة قناة", callback_data="admin_add_channel")])
    keyboard.append([InlineKeyboardButton("🔙 رجوع", callback_data="back_to_admin")])
    return InlineKeyboardMarkup(keyboard)

# --- معالجة الصور لتحويلها إلى ملصق ---
async def resize_image(image_bytes):
    img = Image.open(io.BytesIO(image_bytes))
    img.thumbnail((512, 512))
    final_img = Image.new("RGBA", (512, 512), (0, 0, 0, 0))
    final_img.paste(img, ((512 - img.width) // 2, (512 - img.height) // 2))
    out_io = io.BytesIO()
    final_img.save(out_io, format="PNG")
    out_io.seek(0)
    return out_io

async def prepare_image_as_sticker(image_bytes: bytes) -> bytes:
    """قص الصورة إلى مربع 512×512 وتحويلها إلى PNG، وإرجاع محتوى الملف على هيئة bytes."""
    img = Image.open(io.BytesIO(image_bytes))
    if img.mode not in ('RGBA', 'RGB'):
        img = img.convert('RGBA')

    # قص أكبر مربع من المركز
    width, height = img.size
    side = min(width, height)
    left = (width - side) // 2
    top = (height - side) // 2
    cropped = img.crop((left, top, left + side, top + side))

    # تغيير الحجم إلى 512×512
    resized = cropped.resize((512, 512), Image.Resampling.LANCZOS)

    out_io = io.BytesIO()
    resized.save(out_io, format="PNG")
    out_io.seek(0)
    return out_io.getvalue()  # إرجاع البيانات على هيئة bytes


async def create_sticker_pack(context, user_id, pack_name, title, sticker_file_id):
    """إنشاء حزمة ملصقات جديدة"""
    try:
        bot_username = (await context.bot.get_me()).username
        full_pack_name = f"{pack_name}_by_{bot_username}"
        
        # التحقق من عدم وجود الحزمة مسبقاً
        try:
            await context.bot.get_sticker_set(full_pack_name)
            return False, "⚠️ اسم الحزمة مستخدم من قبل، اختر اسمًا آخر."
        except:
            pass  # غير موجود => نكمل
        
        # تحميل الملف وتحويله إلى ملصق
        file = await context.bot.get_file(sticker_file_id)
        file_bytes = await file.download_as_bytearray()
        sticker_data = await prepare_image_as_sticker(file_bytes)

        
        sticker = InputSticker(sticker=sticker_data, emoji_list=["🙂"], format='static')
        await context.bot.create_new_sticker_set(
            user_id=user_id,
            name=full_pack_name,
            title=title,
            stickers=[sticker]
        )
        return True, full_pack_name
    except Exception as e:
        logging.error(f"Create pack error: {e}")
        return False, f"❌ فشل إنشاء الحزمة: {str(e)}"
    

async def add_sticker_to_pack(context, user_id, pack_name, sticker_file_id):
    """إضافة ملصق إلى حزمة موجودة"""
    try:
        file = await context.bot.get_file(sticker_file_id)
        file_bytes = await file.download_as_bytearray()
        sticker_data = await prepare_image_as_sticker(file_bytes)
        
        
        sticker = InputSticker(sticker=sticker_data, emoji_list=["🙂"], format='static')
        await context.bot.add_sticker_to_set(
            user_id=user_id,
            name=pack_name,
            sticker=sticker
        )
        return True, "✅ تم إضافة الملصق بنجاح"
    except Exception as e:
        return False, f"❌ فشل الإضافة: {str(e)}"

async def copy_sticker_to_pack(context, user_id, source_sticker_id, target_pack_name):
    """نسخ ملصق من مصدر (ملصق موجود) إلى حزمة أخرى"""
    try:        
        sticker = InputSticker(sticker=source_sticker_id, emoji_list=["🙂"], format='static')
        await context.bot.add_sticker_to_set(
            user_id=user_id,
            name=target_pack_name,
            sticker=sticker
        )
        return True, "✅ تم لصق الملصق في الحزمة"
    except Exception as e:
        return False, f"❌ فشل النسخ: {str(e)}"
    
async def get_sticker_format(file_bytes: bytes) -> str:
    """تحديد تنسيق الملف تلقائياً"""
    if file_bytes.startswith(b'RIFF') and b'WEBP' in file_bytes[:12]:
        return 'static'  # WEBP
    elif file_bytes.startswith(b'GIF8'):
        return 'static'  # GIF
    else:
        return 'static'  # PNG

# --- الأوامر الأساسية ---
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    chat = update.effective_chat
    db = load_db()
    
    # تحديث الإحصائيات
    if chat.type == 'private' and user.id not in db['users']:
        db['users'].append(user.id)
        save_db(db)
    elif chat.type in ['group', 'supergroup'] and chat.id not in db['groups']:
        db['groups'].append(chat.id)
        save_db(db)
    
    # التحقق من المالك
    if user.username == OWNER_USERNAME:
        await update.message.reply_text(
            f"💎 أهلاً مطوري @{OWNER_USERNAME}\nتحكم في البوت عبر اللوحة:",
            reply_markup=get_admin_keyboard()
        )
        return
    
    # التحقق من الاشتراك
    if not await is_subscribed(user.id, context):
        btn = []
        if db['channels']:
            for ch in db['channels']:
                btn.append([InlineKeyboardButton("📢 اشترك هنا", url=f"https://t.me/{ch.replace('@','')}")])
        await update.message.reply_text(
            "⚠️ عذراً! يجب الاشتراك في قنوات البوت أولاً لاستخدامه.",
            reply_markup=InlineKeyboardMarkup(btn)
        )
        return
    
    await update.message.reply_text(
        "👋 أهلاً بك في بوت الملصقات!\nأرسل صورة لتحويلها أو ملصق لنسخه.",
        reply_markup=get_user_keyboard()
    )

# --- معالجة الضغط على الأزرار (CallbackQuery) ---
async def handle_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):

    query = update.callback_query
    user_id = query.from_user.id
    db = load_db()
    
    await query.answer()
    
    # --- أزرار المطور ---
    if query.data == 'admin_stats':
        stats_text = f"📊 الإحصائيات:\n👤 المستخدمون: {len(db['users'])}\n👥 المجموعات: {len(db['groups'])}\n📢 القنوات: {len(db['channels'])}"
        await query.message.reply_text(stats_text, reply_markup=back_button('back_to_admin'))
        await query.message.delete()
        return
    
    elif query.data == 'admin_broadcast':
        context.user_data['state'] = 'waiting_broadcast'
        await query.message.reply_text("📢 أرسل الرسالة التي تريد إذاعتها للمستخدمين:", reply_markup=back_button('back_to_admin'))
        await query.message.delete()
        return
    
    elif query.data == 'admin_channels':
        await query.message.reply_text(
            "🔗 إدارة قنوات الاشتراك الإجباري:",
            reply_markup=get_channels_management_keyboard(db)
        )
        await query.message.delete()
        return
    
    elif query.data == 'admin_user_mode':
        # عرض وضع المستخدم للمطور
        await query.message.reply_text(
            "✨ وضع المستخدم (يمكنك استخدام البوت كمستخدم عادي):",
            reply_markup=get_user_keyboard()
        )
        await query.message.delete()
        return
    
    elif query.data == 'admin_add_channel':
        context.user_data['state'] = 'waiting_channel_link'
        await query.message.reply_text(
            "🔗 أرسل رابط القناة (مثال: https://الرابط أو @اليوزر)\n"
            "⚠️ تأكد من رفع البوت أدمن في القناة مع صلاحية 'دعوة المستخدمين عبر الرابط'.",
            reply_markup=back_button('back_to_channels')
        )
        await query.message.delete()
        return
    
    elif query.data == 'back_to_admin':
        await query.message.reply_text("💎 لوحة التحكم:", reply_markup=get_admin_keyboard())
        await query.message.delete()
        return
    
    elif query.data == 'back_to_channels':
        await query.message.reply_text("🔗 إدارة القنوات:", reply_markup=get_channels_management_keyboard(db))
        await query.message.delete()
        return
    
    # --- أزرار المستخدم ---
    elif query.data == 'user_new_pack':
        context.user_data['state'] = 'waiting_pack_username'
        await query.message.reply_text("📦 ارسل يوزر الحزمة (بدون @ وبدون مسافات):", reply_markup=back_button())
        await query.message.delete()
        return
    
    elif query.data == 'user_add_sticker':
        # جلب حزم المستخدم
        user_packs = db['user_packs'].get(str(user_id), [])
        if not user_packs:
            await query.message.reply_text("❌ ليس لديك أي حزم بعد. استخدم 'صنع حزمة' أولاً.", reply_markup=back_button())
            await query.message.delete()
            return
        
        buttons = []
        for pack in user_packs:
            buttons.append([InlineKeyboardButton(pack, callback_data=f"select_pack_{pack}")])
        buttons.append([InlineKeyboardButton("🔙 رجوع", callback_data="back")])
        await query.message.reply_text("اختر الحزمة التي تريد إضافة الملصق إليها:", reply_markup=InlineKeyboardMarkup(buttons))
        await query.message.delete()
        return
    
    elif query.data.startswith("select_pack_"):
        pack = query.data.replace("select_pack_", "")
        context.user_data['selected_pack'] = pack
        context.user_data['state'] = 'waiting_sticker_for_add'
        await query.message.reply_text(f"📥 أرسل الملصق (صورة أو ملصق) لإضافته إلى الحزمة {pack}:", reply_markup=back_button())
        await query.message.delete()
        return
    
    elif query.data == 'user_copy_sticker':
        context.user_data['state'] = 'waiting_sticker_to_copy'
        await query.message.reply_text("📋 أرسل الملصق الذي تريد نسخه:", reply_markup=back_button())
        await query.message.delete()
        return
    
    elif query.data.startswith("paste_to_pack_"):
        target_pack = query.data.replace("paste_to_pack_", "")
        source_sticker_id = context.user_data.get('copied_sticker_id')
        if not source_sticker_id:
            await query.message.reply_text("❌ حدث خطأ، حاول مرة أخرى.", reply_markup=back_button())
            return
        
        success, msg = await copy_sticker_to_pack(context, user_id, source_sticker_id, target_pack)
        await query.message.reply_text(msg, reply_markup=get_user_keyboard())
        await query.message.delete()
        context.user_data.clear()
        return
    
    elif query.data == 'back':
        # رجوع إلى قائمة المستخدم العادية
        await query.message.reply_text("القائمة الرئيسية:", reply_markup=get_user_keyboard())
        await query.message.delete()
        context.user_data.clear()
        return

# --- معالجة الرسائل النصية والوسائط ---
async def handle_messages(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    state = context.user_data.get('state')
    db = load_db()
    
    # --- معالجة الإذاعة (للمطور فقط) ---
    if state == 'waiting_broadcast':
        if update.effective_user.username != OWNER_USERNAME:
            await update.message.reply_text("⛔ هذا الأمر للمطور فقط.")
            return
        message = update.message
        count = 0
        for uid in db['users']:
            try:
                await message.copy(chat_id=uid)
                count += 1
            except:
                pass
        await update.message.reply_text(f"✅ تم الإذاعة لـ {count} مستخدم.")
        context.user_data.clear()
        return
    
    # --- معالجة إضافة قناة اشتراك إجباري ---
    elif state == 'waiting_channel_link':
        if update.effective_user.username != OWNER_USERNAME:
            return
        link = update.message.text.strip()
        # استخراج معرف القناة من الرابط
        if link.startswith('https://t.me/'):
            channel = link.split('https://t.me/')[1]
        elif link.startswith('@'):
            channel = link[1:]
        else:
            channel = link
        
        # التحقق من أن البوت أدمن في القناة
        try:
            chat_member = await context.bot.get_chat_member(chat_id=f"@{channel}", user_id=context.bot.id)
            if chat_member.status not in ['administrator', 'creator']:
                await update.message.reply_text("❌ البوت ليس أدمن في هذه القناة. تأكد من رفعه كأدمن مع صلاحية دعوة المستخدمين.")
                return
            # إضافة القناة
            if f"@{channel}" not in db['channels']:
                db['channels'].append(f"@{channel}")
                save_db(db)
                await update.message.reply_text(f"✅ تم إضافة القناة @{channel} إلى قائمة الاشتراك الإجباري.")
            else:
                await update.message.reply_text("⚠️ هذه القناة موجودة بالفعل.")
        except Exception as e:
            await update.message.reply_text(f"❌ فشل التحقق: {str(e)}")
        context.user_data.clear()
        return
    
    # --- صنع حزمة جديدة ---
    elif state == 'waiting_pack_username':
        pack_username = update.message.text.strip()
        if pack_username.startswith("@") or " " in pack_username:
            await update.message.reply_text("❌ يوزر الحزمة يجب أن يكون بدون @ وبدون مسافات. حاول مرة أخرى.")
            return
        # التحقق من أن الحزمة غير موجودة
        bot_username = (await context.bot.get_me()).username
        full_pack_name = f"{pack_username}_by_{bot_username}"
        try:
            await context.bot.get_sticker_set(full_pack_name)
            await update.message.reply_text("⚠️ هذا الاسم مستخدم من قبل مستخدم آخر، اختر اسمًا آخر.")
            return
        except:
            pass
        context.user_data['pack_username'] = pack_username
        context.user_data['state'] = 'waiting_pack_title'
        await update.message.reply_text("✅ تم بنجاح ☑️\nالآن أرسل اسم الحزمة (عنوانها):", reply_markup=back_button())
        return
    
    elif state == 'waiting_pack_title':
        pack_title = update.message.text.strip()
        context.user_data['pack_title'] = pack_title
        context.user_data['state'] = 'waiting_first_sticker'
        await update.message.reply_text("🎨 أرسل أول صورة أو ملصق ليكون أول ملصق في الحزمة:", reply_markup=back_button())
        return
    
    elif state == 'waiting_first_sticker':
        # إرسال رسالة الانتظار
        status_msg = await update.message.reply_text("جاري معاجة الصورة 🛠... انتضر شوية")

        sticker_file_id = None
        if update.message.photo:
            sticker_file_id = update.message.photo[-1].file_id
        elif update.message.sticker:
            sticker_file_id = update.message.sticker.file_id
        else:
            await status_msg.edit_text("لا تصير غبي 😒 ارسل صورة عادية او متحركة بدون غباء")
            return
        
        # جلب البيانات بالأقواس الصحيحة ()
        pack_username = context.user_data.get('pack_username')
        pack_title = context.user_data.get('pack_title')
        
        # التأكد من وجود البيانات قبل الاستمرار
        if not pack_username or not pack_title:
            await status_msg.edit_text("⚠️ حدث خطأ في البيانات، يرجى إعادة البدء من 'صنع حزمة'.")
            return

        success, result = await create_sticker_pack(context, user_id, pack_username, pack_title, sticker_file_id)
        
        if success:
            # تحديث القاعدة وتعديل الرسالة للنجاح
            full_pack_name = result
            # (تأكد من تحديث دالة load_db كما أخبرتك سابقاً لتجنب KeyError)
            if str(user_id) not in db['user_packs']:
                db['user_packs'][str(user_id)] = []
            db['user_packs'][str(user_id)].append(full_pack_name)
            db['pack_owner'][full_pack_name] = user_id
            save_db(db)
            
            await status_msg.edit_text(
                f"✅ تم إنشاء الحزمة بنجاح!\n📦 رابط الحزمة: https://t.me/addstickers/{full_pack_name}",
                reply_markup=get_user_keyboard()
            )
        else:
            await status_msg.edit_text(f"❌ {result}", reply_markup=back_button())
        
        context.user_data.clear()
        return

#("جاري معاجة الصورة 🛠... انتضر شوية")
#("لا تصير غبي 😒 ارسل صورة عادية او متحركة بدون غباء")
    
    # --- إضافة ملصق إلى حزمة موجودة ---
    elif state == 'waiting_sticker_for_add':
        selected_pack = context.user_data.get('selected_pack')
        if not selected_pack:
            await update.message.reply_text("❌ حدث خطأ، حاول مرة أخرى.", reply_markup=get_user_keyboard())
            context.user_data.clear()
            return
        
        sticker_file_id = None
        if update.message.photo:
            photo = update.message.photo[-1]
            sticker_file_id = photo.file_id
        elif update.message.sticker:
            sticker_file_id = update.message.sticker.file_id
        else:
            await update.message.reply_text("❌ الرجاء إرسال صورة أو ملصق.", reply_markup=back_button())
            return
        
        success, msg = await add_sticker_to_pack(context, user_id, selected_pack, sticker_file_id)
        await update.message.reply_text(msg, reply_markup=get_user_keyboard())
        context.user_data.clear()
        return
    
    # --- نسخ ملصق --- 
    elif state == 'waiting_sticker_to_copy':
        if not update.message.sticker:
            await update.message.reply_text("❌ الرجاء إرسال ملصق لنسخه.", reply_markup=back_button())
            return
        
        copied_sticker_id = update.message.sticker.file_id
        context.user_data['copied_sticker_id'] = copied_sticker_id
        
        # جلب حزم المستخدم
        user_packs = db['user_packs'].get(str(user_id), [])
        if not user_packs:
            await update.message.reply_text("❌ ليس لديك أي حزم للصق الملصق فيها. قم بإنشاء حزمة أولاً.", reply_markup=back_button())
            context.user_data.clear()
            return
        
        buttons = []
        for pack in user_packs:
            buttons.append([InlineKeyboardButton(pack, callback_data=f"paste_to_pack_{pack}")])
        buttons.append([InlineKeyboardButton("🔙 رجوع", callback_data="back")])
        await update.message.reply_text("اختر الحزمة التي تريد لصق الملصق فيها:", reply_markup=InlineKeyboardMarkup(buttons))
        return
    
# --- التشغيل الرئيسي ---
def main():
    # زدنا وقت الانتظار لـ 60 ثانية بدلاً من 10
    app = Application.builder().token(TOKEN).read_timeout(60).write_timeout(60).build()
    
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(handle_callback))
    app.add_handler(MessageHandler(filters.PHOTO | filters.Sticker.ALL | filters.TEXT & ~filters.COMMAND, handle_messages))
    
    print("🚀 البوت يعمل الآن بنظام المطور @x_3w3")
    app.run_polling(timeout=60) # أضف التايم آوت هنا أيضاً

if __name__ == '__main__':
    main()