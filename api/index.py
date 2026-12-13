import asyncio
import re
import hmac
import logging
import os
from contextlib import asynccontextmanager
from typing import Any
import httpx
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse

# Set these in Vercel Project -> Settings -> Environment Variables.
BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
WEBHOOK_SECRET = os.getenv("TELEGRAM_WEBHOOK_SECRET", "")
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY", "")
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
# httpx logs full request URLs, and Telegram URLs contain the bot token.
logging.getLogger("httpx").setLevel(logging.WARNING)

runner: Any | None = None
session_service: Any | None = None
genai_types: Any | None = None
startup_error: str | None = None
seen_update_ids: set[int] = set()
update_lock = asyncio.Lock()
http_client: httpx.AsyncClient | None = None



@asynccontextmanager
async def lifespan(app: FastAPI):
    global runner, session_service, http_client, genai_types, startup_error

    startup_phase = "environment validation"
    try:
        required = {
            "TELEGRAM_BOT_TOKEN": BOT_TOKEN,
            "TELEGRAM_WEBHOOK_SECRET": WEBHOOK_SECRET,
            "GOOGLE_API_KEY": GOOGLE_API_KEY,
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

        startup_phase = "HTTP client setup"
        http_client = httpx.AsyncClient(
            timeout=httpx.Timeout(45.0, connect=10.0),
            limits=httpx.Limits(max_connections=10, max_keepalive_connections=5),
        )

        startup_phase = "Google ADK imports"
        from google.adk.runners import Runner
        from google.adk.sessions import InMemorySessionService
        from google.genai import types as genai_types

        startup_phase = "ADK agent import"
        from X_Agent.agent import root_agent

        startup_phase = "In-memory session service setup"
        session_service = InMemorySessionService()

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
        session_service = None
        runner = None
        genai_types = None
    else:
        startup_error = None
        logger.info("TaGentx webhook service initialized")
    yield

    if http_client:
        await http_client.aclose()


app = FastAPI(title="TaGentx Telegram Webhook", lifespan=lifespan)


@app.get("/", response_class=HTMLResponse)
async def dashboard():
    return HTMLResponse(DASHBOARD_HTML)


DASHBOARD_HTML = r"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="theme-color" content="#000000">
  <title>TaGentx · System status</title>
  <style>
    :root{color-scheme:dark}
    *{box-sizing:border-box}
    body{margin:0;background:#000;color:#fff;font:15px/1.5 system-ui,sans-serif;min-height:100vh}
    main{width:min(920px,calc(100% - 32px));margin:0 auto;padding:48px 0 36px}
    .top,.brand,.hero,.row{display:flex;justify-content:space-between;align-items:center;gap:16px}
    .top{margin-bottom:32px}.brand{justify-content:flex-start}
    .logo{width:42px;height:42px;border:1px solid #fff;border-radius:12px;display:grid;place-items:center;font-weight:800;font-size:19px}
    .eyebrow{font-size:11px;letter-spacing:.16em;text-transform:uppercase}
    h1{font-size:19px;margin:0}.updated{font-size:12px;text-align:right}
    .hero,.card,.details{border:1px solid #fff;border-radius:14px;padding:20px}
    .hero h2{font-size:25px;margin:8px 0 4px}.hero p{margin:0}
    .status{display:inline-flex;align-items:center;gap:8px;border:1px solid #fff;border-radius:99px;padding:5px 11px;font-size:12px;font-weight:700}
    .dot{width:8px;height:8px;border-radius:50%;background:currentColor}
    .healthy{background:#fff;color:#000}.degraded{border-style:dashed}.checking{border-style:dotted}
    .button{border:1px solid #fff;border-radius:10px;padding:10px 14px;background:#000;color:#fff;font-weight:650;cursor:pointer}
    .button:hover{background:#fff;color:#000}.button:disabled{cursor:wait;border-style:dotted}
    .grid{display:grid;grid-template-columns:repeat(3,1fr);gap:14px;margin:14px 0}
    .card-label,.card-note{font-size:12px}.card-value{font-size:20px;font-weight:700;margin:12px 0 4px}
    .bad{text-decoration:underline}.warn{font-style:italic}
    .details h3{font-size:14px;margin:0 0 14px}
    .row{padding:10px 0;border-top:1px solid #fff;font-size:13px}
    .row span:last-child{text-align:right;overflow-wrap:anywhere}
    .footer{font-size:12px;margin-top:22px;text-align:center}
    .error{font-size:13px;margin-top:12px;display:none;font-weight:700}
    @media(max-width:650px){.hero{align-items:flex-start;flex-direction:column}.grid{grid-template-columns:1fr}}
  </style>
</head>
<body>
<main>
  <header class="top">
    <div class="brand"><div class="logo">T</div><div><div class="eyebrow">Operations</div><h1>TaGentx</h1></div></div>
    <div class="updated">Last checked<br><strong id="lastChecked">Waiting for first check</strong></div>
  </header>
  <section class="hero">
    <div>
      <div id="statusPill" class="status checking"><span class="dot"></span><span id="statusText">Checking system</span></div>
      <h2 id="headline">Checking your application</h2>
      <p id="subheadline">Connecting to the health endpoint…</p>
    </div>
    <button class="button" id="refreshButton" type="button">↻ &nbsp;Refresh status</button>
  </section>
  <section class="grid" aria-label="Service checks">
    <article class="card"><div class="card-label">Application</div><div class="card-value" id="appValue">Checking…</div><div class="card-note">FastAPI runtime</div></article>
    <article class="card"><div class="card-label">Session storage</div><div class="card-value" id="dbValue">Checking…</div><div class="card-note">Temporary in-memory sessions</div></article>
    <article class="card"><div class="card-label">Health check latency</div><div class="card-value" id="latencyValue">—</div><div class="card-note">Time taken by /health</div></article>
  </section>
  <section class="details">
    <h3>Service details</h3>
    <div class="row"><span>Health endpoint</span><span>/health</span></div>
    <div class="row"><span>Polling interval</span><span>15 seconds</span></div>
    <div class="row"><span>Current state</span><span id="detailState">Waiting</span></div>
    <div class="row"><span>Diagnostic</span><span id="diagnostic">No check performed yet</span></div>
    <div class="error" id="errorBox" role="alert"></div>
  </section>
  <div class="footer">TaGentx status dashboard · Automatically refreshes every 15 seconds</div>
</main>
<script>
  const $ = (id) => document.getElementById(id);
  let checking = false;
  function setValue(id, value, className) {
    const node = $(id); node.textContent = value; node.className = "card-value " + (className || "");
  }
  async function checkStatus() {
    if (checking) return;
    checking = true; $("refreshButton").disabled = true;
    $("statusPill").className = "status checking"; $("statusText").textContent = "Checking";
    $("headline").textContent = "Checking your application";
    $("subheadline").textContent = "Requesting /health…";
    const started = performance.now();
    try {
      const response = await fetch("/health", {cache:"no-store",headers:{"Accept":"application/json"}});
      const elapsed = Math.round(performance.now() - started);
      const data = await response.json();
      const healthy = response.ok && data.status === "healthy";
      const degraded = data.status === "degraded";
      $("statusPill").className = "status " + (healthy ? "healthy" : "degraded");
      $("statusText").textContent = healthy ? "Operational" : "Degraded";
      $("headline").textContent = healthy ? "All systems operational" : "Service needs attention";
      $("subheadline").textContent = healthy ? "The application health check passed." : "The application did not pass its readiness check.";
      setValue("appValue", healthy ? "Running" : "Not ready", healthy ? "ok" : "bad");
      setValue("dbValue", "In-memory", "ok");
      setValue("latencyValue", elapsed + " ms", elapsed < 1000 ? "ok" : "warn");
      $("detailState").textContent = healthy ? "Healthy" : (degraded ? "Degraded" : "HTTP " + response.status);
      $("diagnostic").textContent = data.startup_error || (healthy ? "Application ready; sessions are temporary" : (data.detail || "Health check failed"));
      $("errorBox").style.display = healthy ? "none" : "block";
      $("errorBox").textContent = healthy ? "" : "Check your Vercel Function logs and environment variables for details.";
    } catch (error) {
      const elapsed = Math.round(performance.now() - started);
      $("statusPill").className = "status degraded"; $("statusText").textContent = "Unreachable";
      $("headline").textContent = "Cannot reach the application";
      $("subheadline").textContent = "The health endpoint did not return a valid response.";
      setValue("appValue", "Unreachable", "bad"); setValue("dbValue", "In-memory", "ok");
      setValue("latencyValue", elapsed + " ms", "bad");
      $("detailState").textContent = "Connection failed";
      $("diagnostic").textContent = error.name || "Network error";
      $("errorBox").style.display = "block"; $("errorBox").textContent = "Check the deployment URL, Vercel deployment status, and function logs.";
    } finally {
      $("lastChecked").textContent = new Date().toLocaleTimeString();
      checking = false; $("refreshButton").disabled = false;
    }
  }
  $("refreshButton").addEventListener("click", checkStatus);
  checkStatus(); setInterval(checkStatus, 15000);
</script>
</body>
</html>"""

@app.get("/health")
async def health_check():
    if startup_error:
        return JSONResponse(
            status_code=503,
            content={"status": "degraded", "startup_error": startup_error},
        )
    if not http_client or not runner or not session_service:
        raise HTTPException(status_code=503, detail="Service not initialized")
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
    if runner is None or session_service is None:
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

    # One in-memory ADK session per Telegram private chat.
    session_id = f"telegram_{chat_id}"

    # Session history exists only in this running Vercel instance.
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

    # In-memory sessions are local to this running instance and are lost on restart.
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
        if event.error_code:
            logger.error("Model error: %s %s", event.error_code, event.error_message)
        if event.is_final_response() and not event.content:
            logger.warning("Empty model reply, finish_reason=%s", event.finish_reason)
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
    async with update_lock:
        if update_id in seen_update_ids:
            return {"ok": True, "duplicate": True}
        seen_update_ids.add(update_id)
        if len(seen_update_ids) > 10000:
            seen_update_ids.pop()

    try:
        await process_message(message)
    except Exception as exc:
        # Never log the message body, Telegram token, or Google API key.
        logger.error("Message processing failed: %s", type(exc).__name__)
        if "RESOURCE_EXHAUSTED" in str(exc):
            reply = "I have hit the Gemini usage limit. Please try again later."
        else:
            reply = "Something went wrong. Please send your message again."
        try:
            await send_telegram_message(chat["id"], reply)
        except Exception as send_exc:
            logger.error("Could not send the error reply: %s", type(send_exc).__name__)

    # Always acknowledge: a non-2xx status makes Telegram resend the same
    # update, and every resend calls Gemini again.
    return {"ok": True}
