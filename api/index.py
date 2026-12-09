import asyncio
import hmac
import logging
import os
from contextlib import asynccontextmanager
from typing import Any

import asyncpg
import httpx
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse
from google.adk.runners import Runner
from google.adk.sessions import DatabaseSessionService
from google.genai import types

# Configure secrets in Vercel Project Settings. Never commit them.
BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
WEBHOOK_SECRET = os.getenv("TELEGRAM_WEBHOOK_SECRET", "")
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY", "")
DATABASE_URL = os.getenv("DATABASE_URL", "")
ALLOWED_USER_IDS = {
    value.strip()
    for value in os.getenv("TELEGRAM_ALLOWED_USER_IDS", "").split(",")
    if value.strip()
}
APP_NAME = "tagentx"
MAX_TEXT_LENGTH = 12000
TELEGRAM_CHUNK_SIZE = 3900

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
logger = logging.getLogger("tagentx")

runner: Runner | None = None
session_service: DatabaseSessionService | None = None
db_pool: asyncpg.Pool | None = None
http_client: httpx.AsyncClient | None = None
agent_lock = asyncio.Lock()


def database_url_for_adk(url: str) -> str:
    # ADK's SQLAlchemy async engine needs the asyncpg dialect.
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        url = "postgresql+asyncpg://" + url[len("postgresql://"):]
    return url


@asynccontextmanager
async def lifespan(app: FastAPI):
    global runner, session_service, db_pool, http_client

    missing = [
        name for name, value in {
            "TELEGRAM_BOT_TOKEN": BOT_TOKEN,
            "TELEGRAM_WEBHOOK_SECRET": WEBHOOK_SECRET,
            "GOOGLE_API_KEY": GOOGLE_API_KEY,
            "DATABASE_URL": DATABASE_URL,
            "TELEGRAM_ALLOWED_USER_IDS": ",".join(ALLOWED_USER_IDS),
        }.items() if not value
    ]
    if missing:
        raise RuntimeError("Missing required environment variables: " + ", ".join(missing))

    if len(WEBHOOK_SECRET) < 32:
        raise RuntimeError("TELEGRAM_WEBHOOK_SECRET must contain at least 32 characters")

    # Restrict database connections per serverless instance.
    db_pool = await asyncpg.create_pool(
        DATABASE_URL,
        min_size=1,
        max_size=3,
        command_timeout=15,
        ssl="require",
    )
    async with db_pool.acquire() as conn:
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS telegram_updates (
                update_id BIGINT PRIMARY KEY,
                status TEXT NOT NULL DEFAULT 'processing',
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
        """)

    http_client = httpx.AsyncClient(
        timeout=httpx.Timeout(25.0, connect=8.0),
        limits=httpx.Limits(max_connections=10, max_keepalive_connections=5),
    )

    # Load the ADK agent only after the deployment environment is configured.
    from X_Agent.agent import root_agent

    session_service = DatabaseSessionService(
        db_url=database_url_for_adk(DATABASE_URL)
    )
    runner = Runner(
        agent=root_agent,
        app_name=APP_NAME,
        session_service=session_service,
    )

    logger.info("TaGentx webhook service initialized")
    yield

    if http_client:
        await http_client.aclose()
    if db_pool:
        await db_pool.close()


app = FastAPI(title="TaGentx Telegram Webhook", lifespan=lifespan)


@app.get("/")
async def health():
    return {"status": "ok", "service": "TaGentx"}


async def send_telegram_message(chat_id: int, text: str) -> None:
    if not http_client:
        raise RuntimeError("HTTP client is not initialized")

    chunks = [
        text[i:i + TELEGRAM_CHUNK_SIZE]
        for i in range(0, len(text), TELEGRAM_CHUNK_SIZE)
    ] or ["I could not generate a response."]

    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    for chunk in chunks:
        response = await http_client.post(
            url,
            json={"chat_id": chat_id, "text": chunk},
        )
        response.raise_for_status()
        payload = response.json()
        if not payload.get("ok"):
            raise RuntimeError("Telegram rejected sendMessage request")


async def process_message(message: dict[str, Any]) -> None:
    if runner is None or session_service is None:
        raise RuntimeError("ADK runner is not initialized")

    chat = message.get("chat") or {}
    chat_id = chat.get("id")
    text = message.get("text")

    if not isinstance(chat_id, int) or not isinstance(text, str):
        return
    if len(text) > MAX_TEXT_LENGTH:
        await send_telegram_message(chat_id, "Message too long. Please send a shorter message.")
        return

    # One session per Telegram user/chat. The database preserves it across
    # serverless invocations and restarts.
    user_id = str((message.get("from") or {}).get("id", ""))
    session_id = f"telegram_{chat_id}"

    session = await session_service.get_session(
        app_name=APP_NAME,
        user_id=user_id,
        session_id=session_id,
    )
    if session is None:
        await session_service.create_session(
            app_name=APP_NAME,
            user_id=user_id,
            session_id=session_id,
        )

    content = types.Content(
        role="user",
        parts=[types.Part(text=text)],
    )

    response_parts: list[str] = []
    async with agent_lock:
        async for event in runner.run_async(
            user_id=user_id,
            session_id=session_id,
            new_message=content,
        ):
            if event.is_final_response() and event.content:
                for part in event.content.parts or []:
                    if part.text:
                        response_parts.append(part.text)

    answer = "\n".join(response_parts).strip()
    if not answer:
        answer = "I could not produce a response. Please try again."
    await send_telegram_message(chat_id, answer)


@app.post("/telegram-webhook")
async def telegram_webhook(
    request: Request,
    secret_header: str | None = Header(
        default=None,
        alias="X-Telegram-Bot-Api-Secret-Token",
    ),
):
    # Authenticate Telegram before parsing or processing the update.
    if not secret_header or not hmac.compare_digest(secret_header, WEBHOOK_SECRET):
        raise HTTPException(status_code=403, detail="Forbidden")

    if not db_pool:
        raise HTTPException(status_code=503, detail="Service unavailable")

    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON")

    if not isinstance(body, dict) or not isinstance(body.get("update_id"), int):
        raise HTTPException(status_code=400, detail="Invalid Telegram update")

    message = body.get("message") or body.get("edited_message")
    if not isinstance(message, dict):
        return {"ok": True}

    sender = message.get("from") or {}
    sender_id = str(sender.get("id", ""))
    chat = message.get("chat") or {}

    # Only allow explicitly approved users in private chats.
    if sender_id not in ALLOWED_USER_IDS or chat.get("type") != "private":
        logger.warning("Rejected unauthorized Telegram update")
        return {"ok": True}

    update_id = body["update_id"]

    # Atomic idempotency claim prevents Telegram retries from running the
    # same update twice. Failed processing releases the claim for retry.
    async with db_pool.acquire() as conn:
        inserted = await conn.fetchval(
            """INSERT INTO telegram_updates(update_id, status)
               VALUES($1, 'processing')
               ON CONFLICT(update_id) DO NOTHING
               RETURNING update_id""",
            update_id,
        )
    if inserted is None:
        return {"ok": True, "duplicate": True}

    try:
        await process_message(message)
        async with db_pool.acquire() as conn:
            await conn.execute(
                "UPDATE telegram_updates SET status='completed' WHERE update_id=$1",
                update_id,
            )
        return {"ok": True}
    except httpx.TimeoutException:
        logger.exception("Telegram or network request timed out")
    except httpx.HTTPStatusError:
        logger.exception("Telegram API returned an HTTP error")
    except Exception:
        # Do not log message text, tokens, or API credentials.
        logger.exception("Message processing failed")

    async with db_pool.acquire() as conn:
        await conn.execute("DELETE FROM telegram_updates WHERE update_id=$1", update_id)

    # Non-2xx tells Telegram to retry this update.
    return JSONResponse(
        status_code=503,
        content={"ok": False, "error": "Temporary processing failure"},
    )
