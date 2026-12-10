import os
import logging
from pathlib import Path

from dotenv import load_dotenv
from telegram.error import TelegramError

print(
    "TaGentx telegram bot is starting...>\n"
    "----------------------------------\n"
    "----------------------------------\n"
    "----------------------------------\n"
)

# Load the existing environment file.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_PATH = PROJECT_ROOT / "X_Agent" / ".env"
load_dotenv(ENV_PATH)

# Import the ADK agent after loading environment variables.
from X_Agent.agent import root_agent

from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from telegram import Update
from telegram.constants import ChatAction
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters,
)

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
TELEGRAM_USER_ID = os.getenv("TELEGRAM_USER_ID")

APP_NAME = "telegram_adk_agent"
ADK_USER_ID = str(TELEGRAM_USER_ID)
SESSION_ID = "telegram_session_001"
TELEGRAM_CHUNK_SIZE = 3900

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)

session_service = InMemorySessionService()
runner = Runner(
    agent=root_agent,
    app_name=APP_NAME,
    session_service=session_service,
)


def split_telegram_text(text: str) -> list[str]:
    """Split text below Telegram's message limit using UTF-16 code units."""
    chunks: list[str] = []
    current: list[str] = []
    units = 0

    for character in text:
        character_units = len(character.encode("utf-16-le")) // 2
        if units + character_units > TELEGRAM_CHUNK_SIZE:
            chunks.append("".join(current))
            current = []
            units = 0
        current.append(character)
        units += character_units

    if current:
        chunks.append("".join(current))

    return chunks or ["The agent returned an empty response."]


async def setup_agent(application):
    """Create the ADK conversation session."""
    await session_service.create_session(
        app_name=APP_NAME,
        user_id=ADK_USER_ID,
        session_id=SESSION_ID,
    )
    application.bot_data["runner"] = runner
    logging.info("ADK agent session created.")


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /start command."""
    if not update.effective_user or str(update.effective_user.id) != TELEGRAM_USER_ID:
        return

    if update.effective_message:
        await update.effective_message.reply_text(
            "Hello! Your Gemini ADK assistant is connected.\n\n"
            "Send me any question."
        )


async def handle_message(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    """Send authorized Telegram text messages to the ADK agent."""
    message = update.effective_message
    user = update.effective_user

    if not message or not user:
        return

    if str(user.id) != TELEGRAM_USER_ID:
        await message.reply_text("Unauthorized user.")
        return

    user_message = message.text
    if not user_message:
        return

    # The typing indicator is best-effort. A Telegram network failure must
    # not prevent the actual ADK request from running.
    try:
        await context.bot.send_chat_action(
            chat_id=update.effective_chat.id,
            action=ChatAction.TYPING,
        )
    except TelegramError:
        logging.warning("Could not send Telegram typing indicator.", exc_info=True)

    try:
        content = types.Content(
            role="user",
            parts=[types.Part(text=user_message)],
        )

        response_parts = []
        async for event in runner.run_async(
            user_id=ADK_USER_ID,
            session_id=SESSION_ID,
            new_message=content,
        ):
            if event.is_final_response() and event.content:
                for part in event.content.parts or []:
                    if part.text:
                        response_parts.append(part.text)

        answer = "\n".join(response_parts).strip()
        if not answer:
            answer = "The agent returned an empty response."

        for chunk in split_telegram_text(answer):
            await message.reply_text(chunk)

    except Exception:
        logging.exception("ADK agent error")
        await message.reply_text(
            "Sorry, I encountered an error while processing your question. "
            "Check the application logs for details."
        )


def main():
    if not BOT_TOKEN:
        raise ValueError("TELEGRAM_BOT_TOKEN is missing from X_Agent/.env")
    if not TELEGRAM_USER_ID:
        raise ValueError("TELEGRAM_USER_ID is missing from X_Agent/.env")

    application = (
        ApplicationBuilder()
        .token(BOT_TOKEN)
        .connect_timeout(20)
        .read_timeout(30)
        .write_timeout(30)
        .pool_timeout(10)
        .get_updates_connect_timeout(20)
        .get_updates_read_timeout(30)
        .post_init(setup_agent)
        .build()
    )

    application.add_handler(CommandHandler("start", start))
    application.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message)
    )

    logging.info("Telegram ADK bot is starting...")
    application.run_polling()


if __name__ == "__main__":
    main()
