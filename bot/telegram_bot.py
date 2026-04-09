"""
Telegram Bot — Voice submission interface.
Team members send a voice note to this bot; it downloads the audio
and feeds it into the pipeline submission endpoint.
"""
import logging
import os
import httpx

from telegram import Update, Voice
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes

logger = logging.getLogger(__name__)

# The FastAPI backend URL (localhost when running together)
BACKEND_URL = os.getenv("BACKEND_URL", "http://localhost:8000")


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /start — greet the user and explain how to submit."""
    user = update.effective_user
    await update.message.reply_text(
        f"👋 Hi {user.first_name}! Welcome to the *Async Standup Agent*.\n\n"
        f"🎤 Simply send me a *voice message* (30–90 seconds) with:\n"
        f"  • What you *completed* since yesterday\n"
        f"  • What you *plan to do* today\n"
        f"  • Any *blockers* you're facing\n\n"
        f"That's it! I'll handle the rest. The team digest will be posted to Slack at cutoff time.",
        parse_mode="Markdown",
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /help."""
    await update.message.reply_text(
        "🤖 *How to use the Async Standup Bot:*\n\n"
        "1. Press and hold the microphone button\n"
        "2. Record your update (30–90 seconds)\n"
        "3. Release to send\n\n"
        "✅ I'll confirm when your update is received.\n"
        "📋 The digest is auto-generated at cutoff time.",
        parse_mode="Markdown",
    )


async def status_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /status — show who has submitted today."""
    try:
        async with httpx.AsyncClient() as client:
            resp = await client.get(f"{BACKEND_URL}/status")
            data = resp.json()

        submitted = data.get("submitted_members", [])
        count = data.get("total", 0)

        if submitted:
            names = "\n".join(f"  ✅ {name}" for name in submitted)
            await update.message.reply_text(
                f"📊 *Today's Submissions ({count} members):*\n{names}",
                parse_mode="Markdown",
            )
        else:
            await update.message.reply_text("No submissions yet today. Be the first!")

    except Exception as e:
        logger.error(f"Status check failed: {e}")
        await update.message.reply_text("⚠️ Could not fetch status right now.")


async def handle_voice(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Handle incoming voice messages.
    Downloads the audio file and POSTs it to the FastAPI /submit endpoint.
    """
    user = update.effective_user
    voice: Voice = update.message.voice

    await update.message.reply_text("⏳ Got your voice note! Processing...")

    try:
        # Download the voice file from Telegram
        file = await context.bot.get_file(voice.file_id)
        file_path = f"/tmp/{voice.file_id}.ogg"
        await file.download_to_drive(file_path)

        logger.info(f"Downloaded voice from {user.first_name}: {file_path}")

        # Submit to the FastAPI backend
        async with httpx.AsyncClient(timeout=120.0) as client:
            with open(file_path, "rb") as audio_file:
                response = await client.post(
                    f"{BACKEND_URL}/submit",
                    data={
                        "member_name": user.first_name,
                        "member_id": str(user.id),
                    },
                    files={"audio": (f"{voice.file_id}.ogg", audio_file, "audio/ogg")},
                )

        result = response.json()

        if result.get("success"):
            await update.message.reply_text(
                f"✅ *Update received, {user.first_name}!*\n\n"
                f"Your standup has been transcribed and saved.\n"
                f"The team digest will be auto-generated at cutoff time. 🚀",
                parse_mode="Markdown",
            )
        else:
            await update.message.reply_text(
                f"⚠️ Something went wrong: {result.get('message', 'Unknown error')}"
            )

        # Clean up temp file
        import os as _os
        try:
            _os.remove(file_path)
        except Exception:
            pass

    except Exception as e:
        logger.error(f"Voice handling failed: {e}")
        await update.message.reply_text(
            "❌ Failed to process your voice note. Please try again."
        )


async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Gently redirect text-only messages."""
    await update.message.reply_text(
        "🎤 Please send a *voice message* for your standup update!\n"
        "Press the microphone icon to record.",
        parse_mode="Markdown",
    )


def run_bot():
    """Start the Telegram bot (blocking)."""
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token:
        raise EnvironmentError("TELEGRAM_BOT_TOKEN not set.")

    logger.info("Starting Telegram bot...")
    app = Application.builder().token(token).build()

    app.add_handler(CommandHandler("start", start_command))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("status", status_command))
    app.add_handler(MessageHandler(filters.VOICE, handle_voice))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))

    logger.info("Bot is running. Press Ctrl+C to stop.")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    run_bot()
