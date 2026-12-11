# TaGentx

A Telegram-based AI assistant that connects a Telegram bot to a Google Agent Development Kit (ADK) agent powered by Gemini.

## Contents

- [Overview](#overview)
- [How it works](#how-it-works)
- [Repository structure](#repository-structure)
- [Requirements](#requirements)
- [Quick start](#quick-start)
- [Configuration](#configuration)
- [Run the application](#run-the-application)
- [Useful ADK commands](#useful-adk-commands)
- [Security](#security)
- [Known limitations](#known-limitations)
- [Documentation](#documentation)

## Overview

TaGentx receives text messages through Telegram, passes them to an ADK agent, and sends the agent's final text response back to the Telegram user.

The current implementation uses:

- **Google ADK** to define and run the agent.
- **Google Gemini** as the configured language model.
- **python-telegram-bot** to receive Telegram updates and send replies.
- **python-dotenv** to load credentials from an environment file.
- **InMemorySessionService** for temporary conversation session state.

## How it works

1. A user sends a message to the Telegram bot.
2. The bot receives the update through Telegram polling.
3. The bot checks the sender's Telegram user ID.
4. The message is converted to ADK `Content`.
5. The ADK runner sends it to the configured agent.
6. The bot collects the final response text.
7. The response is sent back to Telegram.

## Repository structure

```text
Tagentx/
├── .venv/                         # Local Python virtual environment (not committed)
├── .gitignore
├── README.md
├── X_Agent/
│   ├── __init__.py
│   ├── agent.py                   # ADK agent and Gemini configuration
│   └── .env                       # Local credentials (do not commit)
├── telegram_integration/
│   ├── __init__.py
│   ├── bot.py                     # Telegram bot and ADK integration
│   └── requirements.txt           # Python dependencies
└── docs/
    ├── ARCHITECTURE.md            # Components and message flow
    └── SETUP.md                   # Detailed installation and configuration
```

## Requirements

- Python 3.10 or a version supported by the installed Google ADK release.
- A Google Gemini API key.
- A Telegram bot token.
- Your Telegram numeric user ID.
- Internet access.
- Git and Visual Studio Code (recommended).

> Dependency versions are currently not pinned. For reproducible deployments, add tested version constraints to `telegram_integration/requirements.txt`.

## Quick start

Run these commands from the repository root.

### 1. Clone the repository

```bash
git clone https://github.com/ramsai987/Tagentx.git
cd Tagentx
```

### 2. Create and activate a virtual environment

**Windows PowerShell:**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

If PowerShell blocks script activation, use Command Prompt:

```bat
.venv\Scripts\activate.bat
```

### 3. Install dependencies

```bash
python -m pip install --upgrade pip
pip install -r telegram_integration/requirements.txt
```

### 4. Configure credentials

Create the file `X_Agent/.env` and add the variables shown below. Replace the example values with your own credentials.

```env
GOOGLE_API_KEY=your_gemini_api_key
TELEGRAM_BOT_TOKEN=your_telegram_bot_token
TELEGRAM_USER_ID=your_numeric_telegram_user_id
```

Do not add quotes unless your credential requires them. Never commit this file.

### 5. Start the Telegram bot

```bash
python -m telegram_integration.bot
```

Open Telegram, find your bot, send `/start`, and then send a text message.

Stop the local process with `Ctrl + C`.

For detailed setup and troubleshooting, read [docs/SETUP.md](docs/SETUP.md).

## Configuration

| Variable | Purpose |
|---|---|
| `GOOGLE_API_KEY` | Authenticates requests to the Gemini API through Google ADK |
| `TELEGRAM_BOT_TOKEN` | Authenticates the application with the Telegram Bot API |
| `TELEGRAM_USER_ID` | Numeric Telegram ID allowed to use the agent |

The environment file is loaded from `X_Agent/.env` by `telegram_integration/bot.py`.

The agent's model, name, description, and instruction are configured in `X_Agent/agent.py`.

## Run the application

The Telegram integration is the normal application entry point:

```bash
python -m telegram_integration.bot
```

You can also test the ADK agent independently from the repository root:

```bash
adk run X_Agent
```

The ADK command is useful for isolating agent configuration from Telegram integration issues.

## Useful ADK commands

| Command | Purpose |
|---|---|
| `adk --version` | Display the installed ADK CLI version |
| `adk run X_Agent` | Run the agent in the terminal |
| `adk api_server X_Agent` | Start the ADK API server |
| `adk web` | Start the ADK web development interface |
| `adk web --port 8000` | Start the ADK web interface on port 8000 |

Run these commands from the repository root with the virtual environment activated.

## Security

- Keep `X_Agent/.env` out of version control.
- Never hardcode API keys or bot tokens in source files.
- Do not publish credentials in screenshots, logs, issues, or chat messages.
- Restrict bot access using the configured Telegram user ID.
- If a token or key is exposed, revoke it and generate a replacement.
- Do not commit your virtual environment.

## Known limitations

- **In-memory sessions:** conversation session state is stored using `InMemorySessionService`. It is not durable across application restarts.
- **Single configured user:** the current bot checks one configured Telegram user ID.
- **Text messages:** the current message handler processes text messages, not voice, image, or document inputs.
- **Polling mode:** the bot uses Telegram polling. A continuously running process is required while the bot is in use.
- **Dependency versions:** dependencies are not pinned in the current requirements file.

## Documentation

- [Installation, environment setup, and troubleshooting](docs/SETUP.md)
- [System architecture and message flow](docs/ARCHITECTURE.md)

## License

No license is currently specified. All rights and permissions remain with the repository owner unless a license is added.
