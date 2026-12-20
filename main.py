# -*- coding: utf-8 -*-
"""
بوت تيليجرام لتشغيل المشاريع بالذكاء الاصطناعي
يعمل مع GitHub Models (مجاني)
"""

import os
import sys
import zipfile
import subprocess
import shutil
import logging
from pathlib import Path

from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters,
)
from openai import OpenAI

# ================== ⚙️ الإعدادات (عدّل هنا فقط) ==================

# 1) توكن بوت تيليجرام (من @BotFather)
TELEGRAM_TOKEN = "9048998519:AAHBj7JP1sq6uJtY5nzkctM5VwR8GitJ674"

# 2) مفتاح GitHub Models (يبدأ بـ ghp_)
AI_API_KEY = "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"

# 3) رابط GitHub Models
AI_BASE_URL = "https://models.github.ai/inference"

# 4) اسم النموذج
AI_MODEL = "openai/gpt-4o-mini"

# 5) رقمك في تيليجرام (من @userinfobot) — ضع رقمك فقط
ALLOWED_USERS = {8917404578}

# ================== إعدادات ثابتة ==================

WORK_DIR = Path("bot_projects")
WORK_DIR.mkdir(exist_ok=True)

MAX_FILE_SIZE = 20 * 1024 * 1024  # 20 MB

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

client = OpenAI(api_key=AI_API_KEY, base_url=AI_BASE_URL)


# ================== دوال مساعدة ==================

def is_allowed(user_id: int) -> bool:
    return user_id in ALLOWED_USERS


def get_user_dir(user_id: int) -> Path:
    d = WORK_DIR / str(user_id)
    d.mkdir(exist_ok=True)
    return d


def list_files(root: Path, max_files: int = 50) -> str:
    lines = []
    for p in sorted(root.rglob("*")):
        if p.is_file():
            rel = p.relative_to(root)
            size = p.stat().st_size
            lines.append(f"  {rel} ({size} bytes)")
            if len(lines) >= max_files:
                lines.append("  ... (المزيد)")
                break
    return "\n".join(lines) if lines else "  (لا توجد ملفات)"


def read_project_context(root: Path, max_chars: int = 6000) -> str:
    exts = {".py", ".js", ".ts", ".html", ".css", ".json",
            ".md", ".txt", ".yml", ".yaml", ".toml", ".ini", ".cfg"}
    out = []
    total = 0
    for p in sorted(root.rglob("*")):
        if p.is_file() and p.suffix.lower() in exts:
            try:
                content = p.read_text(encoding="utf-8", errors="ignore")
            except Exception:
                continue
            rel = p.relative_to(root)
            chunk = f"\n--- FILE: {rel} ---\n{content}\n"
            if total + len(chunk) > max_chars:
                out.append("\n... (تم اقتطاع المزيد)")
                break
            out.append(chunk)
            total += len(chunk)
    return "".join(out)


def run_command(cmd: str, cwd: Path, timeout: int = 60) -> str:
    try:
        result = subprocess.run(
            cmd,
            shell=True,
            cwd=str(cwd),
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        output = ""
        if result.stdout:
            output += f"[STDOUT]\n{result.stdout}\n"
        if result.stderr:
            output += f"[STDERR]\n{result.stderr}\n"
        output += f"[EXIT CODE] {result.returncode}"
        return output[:3500]
    except subprocess.TimeoutExpired:
        return f"[TIMEOUT] الأمر استغرق أكثر من {timeout} ثانية"
    except Exception as e:
        return f"[ERROR] {e}"


def ask_ai(prompt: str, system: str = None) -> str:
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})
    resp = client.chat.completions.create(
        model=AI_MODEL,
        messages=messages,
    )
    return resp.choices[0].message.content or "(رد فارغ)"


async def send_long(update: Update, text: str):
    """تقسيم الرد الطويل إلى أجزاء"""
    for i in range(0, len(text), 4000):
        await update.message.reply_text(text[i:i + 4000])


# ================== الأوامر ==================

async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_allowed(update.effective_user.id):
        await update.message.reply_text("⛔ غير مسموح لك باستخدام هذا البوت.")
        return
    await update.message.reply_text(
        "🤖 *بوت تشغيل المشاريع بالذكاء الاصطناعي*\n\n"
        "الأوامر:\n"
        "/start - هذه الرسالة\n"
        "/help - المساعدة\n"
        "/reset - مسح المشروع الحالي\n"
        "/files - عرض ملفات المشروع\n"
        "/run <أمر> - تشغيل أمر في الطرفية\n"
        "/ask <سؤال> - اسأل الذكاء الاصطناعي عن المشروع\n"
        "/ai - دع الذكاء الاصطناعي يحلل المشروع\n"
        "/structure - عرض شجرة الملفات\n\n"
        "📦 *كيف ترفع مشروعاً؟*\n"
        "أرسل ملف ZIP يحتوي على المشروع.",
        parse_mode="Markdown",
    )


async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await cmd_start(update, context)


async def cmd_reset(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_allowed(update.effective_user.id):
        return
    d = get_user_dir(update.effective_user.id)
    shutil.rmtree(d)
    d.mkdir(exist_ok=True)
    await update.message.reply_text("✅ تم مسح المشروع الحالي.")


async def cmd_files(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_allowed(update.effective_user.id):
        return
    d = get_user_dir(update.effective_user.id)
    await send_long(update, f"📁 الملفات:\n{list_files(d)}")


async def cmd_structure(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await cmd_files(update, context)


async def cmd_run(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_allowed(update.effective_user.id):
        return
    if not context.args:
        await update.message.reply_text("الاستخدام: /run <أمر>")
        return
    cmd = " ".join(context.args)
    d = get_user_dir(update.effective_user.id)
    await update.message.reply_text(f"⚙️ تشغيل: `{cmd}`", parse_mode="Markdown")
    out = run_command(cmd, d)
    await send_long(update, f"```\n{out}\n```")


async def cmd_ask(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_allowed(update.effective_user.id):
        return
    if not context.args:
        await update.message.reply_text("الاستخدام: /ask <سؤال>")
        return
    question = " ".join(context.args)
    d = get_user_dir(update.effective_user.id)
    context_text = read_project_context(d) if any(d.iterdir()) else "(لا يوجد مشروع)"

    await update.message.chat.send_action(action="typing")
    try:
        answer = ask_ai(
            f"محتوى المشروع:\n{context_text}\n\nالسؤال: {question}",
            system="أنت مساعد برمجة خبير. لديك محتوى مشروع المستخدم.",
        )
        await send_long(update, answer)
    except Exception as e:
        await update.message.reply_text(f"⚠️ خطأ: {e}")


async def cmd_ai(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_allowed(update.effective_user.id):
        return
    d = get_user_dir(update.effective_user.id)
    if not any(d.iterdir()):
        await update.message.reply_text("📦 ارفع مشروعاً أولاً (ملف ZIP).")
        return

    context_text = read_project_context(d)
    await update.message.chat.send_action(action="typing")
    try:
        answer = ask_ai(
            f"محتوى المشروع:\n{context_text}",
            system=(
                "أنت مساعد برمجة خبير. حلل المشروع وأخبر المستخدم:\n"
                "1) ما هو هذا المشروع\n"
                "2) ما المكتبات المطلوبة\n"
                "3) كيف يشغّله (الأوامر)\n"
                "4) أي مشاكل محتملة\n"
                "كن مختصراً ومفيداً."
            ),
        )
        await send_long(update, answer)
    except Exception as e:
        await update.message.reply_text(f"⚠️ خطأ: {e}")


# ================== استقبال الملفات ==================

async def handle_document(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_allowed(update.effective_user.id):
        await update.message.reply_text("⛔ غير مسموح.")
        return

    doc = update.message.document
    if not doc.file_name.lower().endswith(".zip"):
        await update.message.reply_text("❌ أرسل ملف ZIP فقط.")
        return

    if doc.file_size > MAX_FILE_SIZE:
        await update.message.reply_text(
            f"❌ الملف كبير جداً (الحد {MAX_FILE_SIZE // 1024 // 1024} MB)."
        )
        return

    await update.message.reply_text("📥 جاري تحميل الملف...")

    file = await context.bot.get_file(doc.file_id)
    user_dir = get_user_dir(update.effective_user.id)
    zip_path = user_dir / "project.zip"
    await file.download_to_drive(zip_path)

    extract_dir = user_dir / "project"
    if extract_dir.exists():
        shutil.rmtree(extract_dir)
    extract_dir.mkdir()

    try:
        with zipfile.ZipFile(zip_path, "r") as zf:
            for member in zf.infolist():
                target = (extract_dir / member.filename).resolve()
                if not str(target).startswith(str(extract_dir.resolve())):
                    await update.message.reply_text("❌ ملف ZIP يحتوي على مسارات غير آمنة.")
                    return
            zf.extractall(extract_dir)
    except Exception as e:
        await update.message.reply_text(f"❌ فشل الاستخراج: {e}")
        return

    zip_path.unlink(missing_ok=True)

    files_list = list_files(extract_dir)
    await update.message.reply_text(
        f"✅ تم استخراج المشروع.\n\n📁 الملفات:\n{files_list}\n\n"
        f"استخدم /ai لتحليل المشروع، أو /run لتشغيل أمر."
    )


# ================== الرسائل النصية ==================

async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_allowed(update.effective_user.id):
        return
    text = update.message.text
    d = get_user_dir(update.effective_user.id)
    context_text = read_project_context(d) if any(d.iterdir()) else "(لا يوجد مشروع)"

    await update.message.chat.send_action(action="typing")
    try:
        answer = ask_ai(
            f"محتوى المشروع:\n{context_text}\n\nالرسالة: {text}",
            system="أنت مساعد برمجة خبير. لديك محتوى مشروع المستخدم.",
        )
        await send_long(update, answer)
    except Exception as e:
        await update.message.reply_text(f"⚠️ خطأ: {e}")


# ================== التشغيل ==================

def main():
    app = Application.builder().token(TELEGRAM_TOKEN).build()

    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("help", cmd_help))
    app.add_handler(CommandHandler("reset", cmd_reset))
    app.add_handler(CommandHandler("files", cmd_files))
    app.add_handler(CommandHandler("structure", cmd_structure))
    app.add_handler(CommandHandler("run", cmd_run))
    app.add_handler(CommandHandler("ask", cmd_ask))
    app.add_handler(CommandHandler("ai", cmd_ai))
    app.add_handler(MessageHandler(filters.Document.ALL, handle_document))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))

    print("🤖 البوت يعمل... اضغط Ctrl+C للإيقاف")
    app.run_polling()


if __name__ == "__main__":
    main()