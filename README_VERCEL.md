# TaGentx deployment and operations

This branch adds a Vercel-hosted Telegram webhook while retaining the existing local polling bot.

## Modes

- **Local polling:** run `python telegram_integration/bot.py` on your computer. It uses the existing `X_Agent/agent.py` and an in-memory ADK session. Its conversation history is local to that process and is lost when the process restarts.
- **Vercel webhook:** Telegram sends updates to `/telegram-webhook`. It uses the same `X_Agent/agent.py` agent definition and stores its conversation sessions in PostgreSQL.
- The two modes use the same agent definition, but currently do **not** share conversation history because the polling bot uses `InMemorySessionService` and the webhook uses `DatabaseSessionService`.

**Never run polling and webhook at the same time for the same bot token.** Telegram allows either getUpdates polling or a configured webhook, not both.

## 1. PostgreSQL database

Create a PostgreSQL database with a provider such as Neon. Copy the SSL-enabled connection string. Neon pooled connection strings are suitable for Vercel serverless use. This code uses transaction-scoped PostgreSQL advisory locks only for short session initialization, not session-level locks; the lock is released before Gemini inference.

Keep the database password private. Review the provider's current free-tier limits, compute sleep behavior, connection limits, and pricing before relying on it for daily use.

## 2. Import into Vercel

1. Import `ramsai987/Tagentx` from GitHub.
2. Select branch `vercel-webhook-deployment`.
3. Keep the project root at the repository root.
4. Use Python 3.12 (the repository includes `.python-version`).
5. Add the environment variables below before deploying.

## 3. Environment variables

Add these in Vercel Project -> Settings -> Environment Variables. Enable them for the environment you deploy (Preview and/or Production).

- `GOOGLE_API_KEY`: Google AI Studio API key.
- `TELEGRAM_BOT_TOKEN`: token from BotFather.
- `TELEGRAM_WEBHOOK_SECRET`: random 32-256 character value containing only A-Z, a-z, 0-9, underscore, and hyphen.
- `TELEGRAM_ALLOWED_USER_IDS`: your numeric Telegram user ID. Multiple IDs can be comma-separated.
- `DATABASE_URL`: SSL-enabled PostgreSQL connection string (pooled connection recommended for serverless).
- `LOG_LEVEL`: `INFO` (optional).

Generate a valid webhook secret in PowerShell:

    python -c "import secrets; print(secrets.token_urlsafe(36))"

Do not commit real credentials to GitHub or paste them into public issues or screenshots.

## 4. Deploy and check health

Deploy the selected branch. Vercel's Python runtime is currently documented as Beta, so treat the first deployment as a monitored trial rather than assuming production reliability. After deployment, copy the HTTPS Vercel domain.

- Open `https://YOUR-VERCEL-DOMAIN/`. Expect a basic service response.
- Open `https://YOUR-VERCEL-DOMAIN/health`. Expect `{"status":"healthy"}` after all environment variables and PostgreSQL are configured.

A successful build alone does not prove that Telegram, Gemini, or PostgreSQL work end to end. Check Vercel Function logs after the first webhook request.

## 5. Register the Telegram webhook

Stop the local polling process first. In PowerShell, use the same token and secret configured in Vercel:

    $BOT_TOKEN = "YOUR_TELEGRAM_BOT_TOKEN"
    $WEBHOOK_SECRET = "YOUR_TELEGRAM_WEBHOOK_SECRET"
    $WEBHOOK_URL = "https://YOUR-VERCEL-DOMAIN/telegram-webhook"
    $body = @{ url = $WEBHOOK_URL; secret_token = $WEBHOOK_SECRET; max_connections = 1; allowed_updates = @("message"); drop_pending_updates = $false } | ConvertTo-Json
    Invoke-RestMethod -Method Post -Uri "https://api.telegram.org/bot$BOT_TOKEN/setWebhook" -ContentType "application/json" -Body $body

Verify:

    Invoke-RestMethod "https://api.telegram.org/bot$BOT_TOKEN/getWebhookInfo"

Telegram should return `ok=true` from setWebhook and show your Vercel URL in getWebhookInfo.

## 6. Switch back to local polling

To switch from webhook to polling:

1. Stop using the webhook and remove its Telegram registration:

       Invoke-RestMethod -Method Post -Uri "https://api.telegram.org/bot$BOT_TOKEN/deleteWebhook" -ContentType "application/json" -Body '{"drop_pending_updates":false}'

2. Start the local bot:

       python telegram_integration/bot.py

To switch back to Vercel webhook, stop the local polling process and repeat the setWebhook command above.

## 7. Daily-use verification checklist

- [ ] Vercel deployment succeeds.
- [ ] `/health` returns healthy.
- [ ] Telegram getWebhookInfo shows the correct HTTPS endpoint.
- [ ] `/start` receives a response.
- [ ] A normal question receives a Gemini response.
- [ ] A follow-up question retains context.
- [ ] Restart/redeploy the Vercel function and confirm the conversation context remains.
- [ ] An unapproved Telegram user receives no agent response.
- [ ] Vercel logs show no repeated timeout, database, or import errors.

## Reliability and known limits

- Telegram webhook delivery is at-least-once. If the function sends a reply and then terminates before Telegram receives the HTTP acknowledgement, Telegram may retry and a duplicate reply is possible.
- The database records update status and can reclaim stale in-progress claims after six minutes. This protects against many interrupted invocations, but it cannot guarantee exactly-once message delivery.
- The webhook endpoint processes one message per request. Vercel's function duration and Gemini latency still apply. Hobby plan function duration is limited; verify the current limit in your Vercel project.
- PostgreSQL stores webhook-mode ADK sessions. Polling-mode history remains in memory until the local process stops.
- Back up the database and monitor Vercel logs, function duration, database connections, and Gemini quota.
- Long-running jobs and guaranteed background processing require a durable queue and a separate worker. This project does not currently implement that architecture.
