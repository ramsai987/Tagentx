
import os
import logging
from pathlib import Path
from dotenv import load_dotenv
from telegram.error import TimedOut

print("TaGentx telegram bot is starting...>\n"
"----------------------------------\n"
"----------------------------------\n" 
"----------------------------------\n"
)

# Load the existing environment file
PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_PATH = PROJECT_ROOT / "X_Agent" / ".env"

load_dotenv(ENV_PATH)

# Import existing ADK agent after loading environment
from X_Agent.agent import root_agent

from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from telegram import Update
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters,
)

# Configuration
BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
TELEGRAM_USER_ID = os.getenv("TELEGRAM_USER_ID")

APP_NAME = "telegram_adk_agent"
ADK_USER_ID = str(TELEGRAM_USER_ID)
SESSION_ID = "telegram_session_001"

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)

print("ADK session service and runner initialized.")

# Create ADK session service and runner
session_service = InMemorySessionService()

runner = Runner(
    agent=root_agent,
    app_name=APP_NAME,
    session_service=session_service,
)


async def setup_agent(application):
    """Create the ADK conversation session."""
    await session_service.create_session(
        app_name=APP_NAME,
        user_id=ADK_USER_ID,
        session_id=SESSION_ID,
    )

    application.bot_data["runner"] = runner

    print("ADK agent session created.")


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /start command."""

    if str(update.effective_user.id) != TELEGRAM_USER_ID:
        return

    await update.message.reply_text(
        "Hello! Your Gemini ADK assistant is connected.\n\n"
        "Send me any question."
    )


async def handle_message(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    """Send Telegram messages to the ADK agent."""

    if str(update.effective_user.id) != TELEGRAM_USER_ID:
        await update.message.reply_text("Unauthorized user.")
        return

    user_message = update.message.text

    if not user_message:
        return
    try:
      await update.message.chat.send_action("typing")
    
    except TimedOut:
      logging.warning("Telegram typing indicator timed out. Continuing...")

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

        # Telegram message limit is 4096 characters
        for start_index in range(0, len(answer), 4000):
            await update.message.reply_text(
                answer[start_index:start_index + 4000]
            )

    except Exception:
        logging.exception("ADK agent error")

        await update.message.reply_text(
            "Sorry, I encountered an error while processing your question. "
            "Check the Windows terminal for details."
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
    
    application.add_handler(
        CommandHandler("start", start)
    )

    application.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message)
    )

    print("Telegram ADK bot is starting...")
    application.run_polling()


if __name__ == "__main__":
    main()
