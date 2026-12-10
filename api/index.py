import re
import hmac
import logging
import os
from contextlib import asynccontextmanager
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import asyncpg
import httpx
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse

# Set these in Vercel Project -> Settings -> Environment Variables.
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
MAX_BODY_BYTES = 1_000_000
MAX_TEXT_LENGTH = 12_000
TELEGRAM_CHUNK_SIZE = 3_900

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
logger = logging.getLogger("tagentx")

runner: Any | None = None
session_service: Any | None = None
genai_types: Any | None = None
startup_error: str | None = None
db_pool: asyncpg.Pool | None = None
http_client: httpx.AsyncClient | None = None


def normalize_postgres_url(url: str, scheme: str) -> str:
    """Normalize provider URLs for asyncpg/SQLAlchemy.

    Neon-style URLs may include channel_binding, which asyncpg does not
    implement as a connection option. TLS is enforced explicitly by callers.
    """
    parsed = urlsplit(url)
    query = [
        (key, value)
        for key, value in parse_qsl(parsed.query, keep_blank_values=True)
        if key.lower() not in {"sslmode", "channel_binding"}
    ]
    return urlunsplit(
        (scheme, parsed.netloc, parsed.path, urlencode(query), parsed.fragment)
    )


def asyncpg_database_url(url: str) -> str:
    """Return a libpq-style URL accepted by asyncpg.create_pool."""
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    return normalize_postgres_url(url, "postgresql")


def adk_database_url(url: str) -> str:
    """Return SQLAlchemy's asyncpg URL with TLS enforced."""
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        url = "postgresql+asyncpg://" + url[len("postgresql://"):]
    parsed = urlsplit(url)
    query = [
        (key, value)
        for key, value in parse_qsl(parsed.query, keep_blank_values=True)
        if key.lower() not in {"sslmode", "channel_binding", "ssl"}
    ]
    query.append(("ssl", "require"))
    return urlunsplit(
        (parsed.scheme, parsed.netloc, parsed.path, urlencode(query), parsed.fragment)
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    global runner, session_service, db_pool, http_client, genai_types, startup_error

    startup_phase = "environment validation"
    try:
        required = {
            "TELEGRAM_BOT_TOKEN": BOT_TOKEN,
            "TELEGRAM_WEBHOOK_SECRET": WEBHOOK_SECRET,
            "GOOGLE_API_KEY": GOOGLE_API_KEY,
            "DATABASE_URL": DATABASE_URL,
            "TELEGRAM_ALLOWED_USER_IDS": ",".join(ALLOWED_USER_IDS),
        }
        missing = [key for key, value in required.items() if not value]
        if missing:
            raise RuntimeError("Missing environment variables: " + ", ".join(missing))

        # Telegram accepts only A-Z, a-z, 0-9, underscore and hyphen here.
        if (
            len(WEBHOOK_SECRET) < 32
            or len(WEBHOOK_SECRET) > 256
            or re.fullmatch(r"[A-Za-z0-9_-]{32,256}", WEBHOOK_SECRET) is None
        ):
            raise RuntimeError(
                "TELEGRAM_WEBHOOK_SECRET must be 32-256 valid Telegram secret characters"
            )

        startup_phase = "PostgreSQL connection"
        db_pool = await asyncpg.create_pool(
            asyncpg_database_url(DATABASE_URL),
            min_size=0,
            max_size=2,
            command_timeout=20,
            ssl="require",
        )

        startup_phase = "Telegram updates table setup"
        async with db_pool.acquire() as conn:
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS telegram_updates (
                    update_id BIGINT PRIMARY KEY,
                    status TEXT NOT NULL DEFAULT 'processing',
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                )
            """)
            await conn.execute(
                "ALTER TABLE telegram_updates ADD COLUMN IF NOT EXISTS status TEXT NOT NULL DEFAULT 'processing'"
            )
            await conn.execute(
                "ALTER TABLE telegram_updates ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()"
            )
            await conn.execute(
                "DELETE FROM telegram_updates WHERE created_at < NOW() - INTERVAL '30 days'"
            )

        startup_phase = "HTTP client setup"
        http_client = httpx.AsyncClient(
            timeout=httpx.Timeout(45.0, connect=10.0),
            limits=httpx.Limits(max_connections=10, max_keepalive_connections=5),
        )

        startup_phase = "Google ADK imports"
        from google.adk.runners import Runner
        from google.adk.sessions import DatabaseSessionService
        from google.genai import types as genai_types

        startup_phase = "ADK agent import"
        from X_Agent.agent import root_agent

        startup_phase = "ADK database session service setup"
        session_service = DatabaseSessionService(
            db_url=adk_database_url(DATABASE_URL),
            pool_size=1,
            max_overflow=0,
            pool_timeout=15,
            pool_recycle=300,
            pool_pre_ping=True,
        )

        startup_phase = "ADK database table preparation"
        await session_service.prepare_tables()

        startup_phase = "ADK runner setup"
        runner = Runner(
            agent=root_agent,
            app_name=APP_NAME,
            session_service=session_service,
        )
    except Exception as exc:
        # Keep the ASGI function alive so /health can report a safe diagnostic
        # instead of Vercel returning an opaque FUNCTION_INVOCATION_FAILED.
        startup_error = f"{startup_phase}: {type(exc).__name__}"
        logger.exception("Application startup failed during phase: %s", startup_phase)
        if http_client:
            try:
                await http_client.aclose()
            except Exception:
                logger.exception("HTTP client cleanup failed")
            http_client = None
        if db_pool:
            try:
                await db_pool.close()
            except Exception:
                logger.exception("Database pool cleanup failed")
            db_pool = None
        if session_service:
            try:
                await session_service.close()
            except Exception:
                logger.exception("ADK session service cleanup failed")
            session_service = None
        runner = None
        genai_types = None
    else:
        startup_error = None
        logger.info("TaGentx webhook service initialized")
    yield

    if http_client:
        await http_client.aclose()
    if db_pool:
        await db_pool.close()
    if session_service:
        await session_service.close()


app = FastAPI(title="TaGentx Telegram Webhook", lifespan=lifespan)


@app.get("/")
async def health():
    return {"status": "ok", "service": "TaGentx"}


@app.get("/health")
async def health_check():
    if startup_error:
        return JSONResponse(
            status_code=503,
            content={"status": "degraded", "startup_error": startup_error},
        )
    if not db_pool or not http_client or not runner:
        raise HTTPException(status_code=503, detail="Service not initialized")
    try:
        async with db_pool.acquire() as conn:
            await conn.fetchval("SELECT 1")
    except Exception:
        logger.exception("Health check database failure")
        raise HTTPException(status_code=503, detail="Database unavailable")
    return {"status": "healthy"}


def split_telegram_text(text: str) -> list[str]:
    """Split messages under Telegram's limit using UTF-16 code units."""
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
    return chunks or ["I could not generate a response."]


async def send_telegram_message(chat_id: int, text: str) -> None:
    if not http_client:
        raise RuntimeError("HTTP client is not initialized")

    chunks = split_telegram_text(text)

    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    for chunk in chunks:
        response = await http_client.post(
            url,
            json={"chat_id": chat_id, "text": chunk},
        )
        response.raise_for_status()
        result = response.json()
        if not result.get("ok"):
            raise RuntimeError("Telegram sendMessage was rejected")


async def process_message(message: dict[str, Any]) -> None:
    if runner is None or session_service is None or db_pool is None:
        raise RuntimeError("ADK service is not initialized")

    chat = message.get("chat") or {}
    sender = message.get("from") or {}
    chat_id = chat.get("id")
    sender_id = str(sender.get("id", ""))
    text = message.get("text")

    if not isinstance(chat_id, int) or not isinstance(text, str):
        return

    if len(text) > MAX_TEXT_LENGTH:
        await send_telegram_message(chat_id, "Message too long. Please send a shorter message.")
        return

    if text.strip() == "/start":
        await send_telegram_message(
            chat_id,
            "TaGentx is online. Send me a message to start a conversation.",
        )
        return

    if text.strip() == "/help":
        await send_telegram_message(
            chat_id,
            "Send a text message and I will process it with the ADK agent.",
        )
        return

    # One persistent ADK session per Telegram private chat.
    session_id = f"telegram_{chat_id}"

    # Use a transaction-scoped advisory lock only while creating the session.
    # It is released before the Gemini request, so no DB transaction or pooled
    # connection is held during model inference or Telegram delivery.
    lock_key = f"{APP_NAME}:{sender_id}:{session_id}"
    async with db_pool.acquire() as lock_conn:
        async with lock_conn.transaction():
            await lock_conn.fetchval(
                "SELECT pg_advisory_xact_lock(hashtextextended($1, 0))",
                lock_key,
            )
            session = await session_service.get_session(
                app_name=APP_NAME,
                user_id=sender_id,
                session_id=session_id,
            )
            if session is None:
                await session_service.create_session(
                    app_name=APP_NAME,
                    user_id=sender_id,
                    session_id=session_id,
                )

    # ADK's DatabaseSessionService uses database row-level locking for
    # concurrent PostgreSQL session writes across application instances.
    if genai_types is None:
        raise RuntimeError("Google GenAI types are not initialized")
    content = genai_types.Content(
        role="user",
        parts=[genai_types.Part(text=text)],
    )
    response_parts: list[str] = []

    async for event in runner.run_async(
        user_id=sender_id,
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
    # Verify Telegram's secret header before reading or processing the body.
    if not secret_header or not hmac.compare_digest(secret_header, WEBHOOK_SECRET):
        raise HTTPException(status_code=403, detail="Forbidden")

    if not db_pool:
        raise HTTPException(status_code=503, detail="Service unavailable")

    content_length = request.headers.get("content-length")
    if content_length:
        try:
            if int(content_length) > MAX_BODY_BYTES:
                raise HTTPException(status_code=413, detail="Request too large")
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid content length")

    raw_body = await request.body()
    if len(raw_body) > MAX_BODY_BYTES:
        raise HTTPException(status_code=413, detail="Request too large")

    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON")

    if not isinstance(body, dict) or not isinstance(body.get("update_id"), int) or isinstance(body.get("update_id"), bool):
        raise HTTPException(status_code=400, detail="Invalid Telegram update")

    message = body.get("message")
    if not isinstance(message, dict):
        return {"ok": True}

    sender = message.get("from") or {}
    sender_id = str(sender.get("id", ""))
    chat = message.get("chat") or {}

    # Only explicitly approved users in private chats can use the agent.
    if sender_id not in ALLOWED_USER_IDS or chat.get("type") != "private":
        logger.warning("Rejected unauthorized Telegram update")
        return {"ok": True}

    update_id = body["update_id"]

    # Claim the update atomically. A stuck "processing" claim can be reclaimed
    # after six minutes if a serverless invocation was terminated unexpectedly.
    async with db_pool.acquire() as conn:
        inserted = await conn.fetchval(
            """INSERT INTO telegram_updates(update_id, status, created_at, updated_at)
               VALUES($1, 'processing', NOW(), NOW())
               ON CONFLICT(update_id) DO UPDATE
                 SET status='processing', updated_at=NOW()
               WHERE telegram_updates.status <> 'processed'
                 AND telegram_updates.updated_at < NOW() - INTERVAL '6 minutes'
               RETURNING update_id""",
            update_id,
        )

    if inserted is None:
        return {"ok": True, "duplicate": True}

    try:
        await process_message(message)
        async with db_pool.acquire() as conn:
            await conn.execute(
                "UPDATE telegram_updates SET status='processed', updated_at=NOW() WHERE update_id=$1",
                update_id,
            )
        return {"ok": True}
    except httpx.TimeoutException:
        logger.exception("Telegram or network request timed out")
    except httpx.HTTPStatusError:
        logger.exception("Telegram API returned an HTTP error")
    except asyncpg.PostgresError:
        logger.exception("PostgreSQL operation failed")
    except Exception:
        # Never log the message body, Telegram token, or Google API key.
        logger.exception("ADK message processing failed")

    # Release the claim so Telegram's retry can attempt the update again.
    async with db_pool.acquire() as conn:
        await conn.execute(
            "DELETE FROM telegram_updates WHERE update_id=$1 AND status='processing'",
            update_id,
        )

    return JSONResponse(
        status_code=503,
        content={"ok": False, "error": "Temporary processing failure"},
    )
