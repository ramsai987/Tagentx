# Architecture

## 1. System overview

TaGentx connects a Telegram user interface to a Google ADK agent. The Telegram integration is implemented in `telegram_integration/bot.py`; the agent definition is in `X_Agent/agent.py`.

## 2. Component responsibilities

| Component | Responsibility |
|---|---|
| Telegram client | Sends messages to the bot and displays replies |
| Telegram Bot API | Delivers updates and accepts outgoing messages |
| `python-telegram-bot` | Polls for updates and dispatches command/message handlers |
| `telegram_integration/bot.py` | Checks user authorization, builds ADK content, runs the agent, and replies |
| Google ADK `Runner` | Executes the configured agent |
| `InMemorySessionService` | Stores temporary session state in process memory |
| `X_Agent/agent.py` | Defines the agent and its Gemini model configuration |
| Gemini API | Generates the model response |

## 3. Message lifecycle

```text
Telegram user
     |
     | sends a text message
     v
Telegram Bot API
     |
     | polling update
     v
python-telegram-bot
     |
     v
handle_message()
     |
     | compare sender ID with TELEGRAM_USER_ID
     v
Create ADK Content
     |
     v
ADK Runner.run_async()
     |
     v
root_agent
     |
     v
Configured Gemini model
     |
     | final response event
     v
Collect response text
     |
     v
Telegram reply_text()
     |
     v
Telegram user
```

## 4. Startup lifecycle

When `python -m telegram_integration.bot` is executed:

1. The bot resolves the repository root.
2. It loads environment variables from `X_Agent/.env`.
3. It imports `root_agent`.
4. It creates an `InMemorySessionService` and an ADK `Runner`.
5. The Telegram application is built with connection timeouts and a post-initialization callback.
6. The callback creates the ADK session.
7. The application registers `/start` and text-message handlers.
8. Telegram polling begins.

## 5. Authorization

The current implementation compares the sender's Telegram numeric ID with the `TELEGRAM_USER_ID` environment variable.

- The `/start` handler silently ignores a sender whose ID does not match.
- The text-message handler replies with an unauthorized message when the ID does not match.

This is a single-user allowlist, not a multi-user account or role system.

## 6. Session behavior

The bot creates one session using:

- Application name: `telegram_adk_agent`
- User ID: configured Telegram user ID
- Session ID: `telegram_session_001`

The session service is `InMemorySessionService`. State is held in process memory and should be treated as temporary. It is not a persistent database.

## 7. Error handling and Telegram limits

- The bot attempts to send a typing indicator before processing a message.
- A typing-indicator timeout is logged and does not stop message processing.
- Agent exceptions are logged, and the user receives a generic error response.
- Responses are sent in chunks of up to 4,000 characters to stay below Telegram's message length limit.

## 8. Current scope

The checked-in implementation currently supports text messages and the `/start` command through Telegram polling. It does not implement persistent storage, multi-user session isolation, voice input, image input, or document processing.

## 9. Relevant source files

- `X_Agent/agent.py`: agent definition and model configuration.
- `X_Agent/__init__.py`: exposes the agent module.
- `telegram_integration/bot.py`: Telegram handlers, ADK runner, session setup, and polling.
- `telegram_integration/requirements.txt`: Python dependencies.
