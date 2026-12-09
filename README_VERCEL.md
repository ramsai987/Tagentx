# TaGentx Vercel deployment

This branch uses Telegram webhooks, FastAPI, Google ADK, Gemini, and PostgreSQL. It does not run the polling loop.

## Project layout
- api/index.py: Vercel FastAPI webhook function.
- X_Agent/agent.py: existing ADK root agent.
- requirements.txt: deployment dependencies.
- telegram_integration/bot.py: local polling version only. Do not run it while the webhook is active.

## 1. PostgreSQL
Create a PostgreSQL database with a provider such as Neon. Copy an SSL-enabled connection string. Keep the database password private. Review the provider's current free-tier limits and pricing before relying on it for daily use.

## 2. Import into Vercel
1. Import ramsai987/Tagentx from GitHub.
2. Select branch vercel-webhook-deployment.
3. Keep the project root at the repository root.
4. Add the environment variables below before deploying.

## 3. Environment variables
Add these in Vercel Project -> Settings -> Environment Variables:
- GOOGLE_API_KEY: Google AI Studio API key.
- TELEGRAM_BOT_TOKEN: token from BotFather.
- TELEGRAM_WEBHOOK_SECRET: random 32-256 character value containing only A-Z, a-z, 0-9, underscore, and hyphen.
- TELEGRAM_ALLOWED_USER_IDS: your numeric Telegram user ID. Multiple IDs can be comma-separated.
- DATABASE_URL: SSL-enabled PostgreSQL connection string.
- LOG_LEVEL: INFO (optional).

Generate a valid webhook secret in PowerShell with Python:

    python -c "import secrets; print(secrets.token_urlsafe(36))"

Do not commit real credentials to GitHub or paste them into public issues or screenshots.

## 4. Register the Telegram webhook
After Vercel deploys, copy the HTTPS deployment domain. In PowerShell:

    $BOT_TOKEN = "YOUR_TELEGRAM_BOT_TOKEN"
    $WEBHOOK_SECRET = "YOUR_TELEGRAM_WEBHOOK_SECRET"
    $WEBHOOK_URL = "https://YOUR-VERCEL-DOMAIN/telegram-webhook"
    $body = @{ url = $WEBHOOK_URL; secret_token = $WEBHOOK_SECRET; max_connections = 5; allowed_updates = @("message"); drop_pending_updates = $false } | ConvertTo-Json
    Invoke-RestMethod -Method Post -Uri "https://api.telegram.org/bot$BOT_TOKEN/setWebhook" -ContentType "application/json" -Body $body

Telegram should return ok=true. Verify it:

    Invoke-RestMethod "https://api.telegram.org/bot$BOT_TOKEN/getWebhookInfo"

Do not run the old polling bot while the webhook is active. Telegram does not deliver updates through getUpdates while a webhook is configured.

## 5. Verify
- Open https://YOUR-VERCEL-DOMAIN/health. Expect status healthy.
- Send /start to the Telegram bot.
- Send a normal question.
- Send a follow-up question and check that context persists.
- Redeploy, then send another follow-up. The ADK session should still be in PostgreSQL.

## Operations and limitations
- Vercel functions are request-driven and can scale to zero. This is suitable for short conversational turns, not permanent background workers or scheduled tasks.
- The configured function duration is 300 seconds. A slow Gemini request or database outage can still cause a webhook retry.
- Telegram delivery is at-least-once, not exactly-once. If a response was sent but the request failed before acknowledgement, Telegram may retry and the user could receive a duplicate.
- PostgreSQL stores ADK conversation sessions. The telegram_updates table stores duplicate-delivery markers and removes entries older than seven days.
- Enable database backups. Monitor Vercel logs, function duration, database connections, and Gemini quota.
- For long-running tasks, scheduled actions, or guaranteed background processing, add a durable queue and a separate worker service.
