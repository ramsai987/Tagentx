# Setup and Configuration

This guide explains how to install and run the current TaGentx implementation on a local Windows machine.

## 1. Prerequisites

Install the following:

- Python (use a version supported by the Google ADK release you install).
- Git.
- Visual Studio Code (recommended).
- A Google Gemini API key.
- A Telegram account.

You need an active internet connection for Telegram and Gemini API requests.

## 2. Clone the repository

Open a terminal:

```bash
git clone https://github.com/ramsai987/Tagentx.git
cd Tagentx
```

## 3. Create a virtual environment

From the repository root:

```bash
python -m venv .venv
```

Activate it in PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

If script execution is blocked, activate it from Command Prompt:

```bat
.venv\Scripts\activate.bat
```

Confirm Python and pip:

```bash
python --version
python -m pip --version
```

## 4. Install dependencies

```bash
python -m pip install --upgrade pip
pip install -r telegram_integration/requirements.txt
```

The requirements file currently lists:

- `google-adk`
- `python-telegram-bot`
- `python-dotenv`

## 5. Create a Telegram bot

1. Open Telegram and search for [@BotFather](https://t.me/BotFather).
2. Send `/newbot`.
3. Follow the prompts to choose a display name and username.
4. Copy the token BotFather provides.
5. Keep the token private.

Obtain your numeric Telegram user ID using a trusted Telegram ID lookup method. The application compares this value with the sender's Telegram ID.

## 6. Get a Gemini API key

1. Open [Google AI Studio](https://aistudio.google.com/).
2. Sign in.
3. Open the API key section.
4. Create or select an API key.
5. Store it securely.

## 7. Configure the environment

Create this file:

```text
X_Agent/.env
```

Add:

```env
GOOGLE_API_KEY=your_gemini_api_key
TELEGRAM_BOT_TOKEN=your_telegram_bot_token
TELEGRAM_USER_ID=your_numeric_telegram_user_id
```

The Telegram integration loads this exact file path. Do not rename the variables without updating the application code.

**Important:** Never commit `.env` or share its contents.

## 8. Check the agent configuration

Open `X_Agent/agent.py`.

The current agent configuration uses:

- Model: `gemini-3.5-flash`
- Agent name: `root_agent`
- A general-purpose assistant description and instruction.

The configured model must be available to your Gemini API account. If the model identifier is unavailable, replace it with a currently supported model identifier and test the agent.

## 9. Test the ADK agent independently

With the virtual environment activated, run this from the repository root:

```bash
adk run X_Agent
```

Send a simple prompt in the terminal. If this fails, resolve the ADK or Gemini configuration issue before debugging Telegram.

Optional development commands:

```bash
adk web
adk web --port 8000
adk api_server X_Agent
```

## 10. Run the Telegram integration

From the repository root:

```bash
python -m telegram_integration.bot
```

Then:

1. Open your bot in Telegram.
2. Send `/start`.
3. Send a text message.
4. Check the terminal if the bot reports an agent error.

Stop the application with `Ctrl + C`.

## 11. Troubleshooting

| Symptom | What to check |
|---|---|
| Missing Telegram token | Confirm `TELEGRAM_BOT_TOKEN` exists in `X_Agent/.env`. |
| Missing Telegram user ID | Confirm `TELEGRAM_USER_ID` is set to your numeric Telegram ID. |
| Gemini authentication error | Check `GOOGLE_API_KEY`, key validity, and API access. |
| Model not found or unavailable | Check the model identifier in `X_Agent/agent.py` against the models available to your API account. |
| ADK import error | Activate the correct virtual environment and reinstall the requirements. |
| Bot does not respond | Confirm the process is running, the token is correct, and you have started the correct bot. Inspect terminal logs. |
| Unauthorized user | Confirm the Telegram account sending the message matches `TELEGRAM_USER_ID`. |
| Network timeout | Check internet connectivity and access to Telegram and Google API services. |
| Conversation resets after restart | This is expected with the current in-memory session service. |

## 12. Before deployment

- Verify the agent independently with `adk run X_Agent`.
- Verify Telegram `/start` and a normal text-message exchange.
- Keep credentials in environment variables or a deployment secret manager.
- Configure persistent session storage if conversation continuity across restarts is required.
- Pin tested dependency versions.
- Run the bot under a process manager or deployment platform that can restart it after failures.
- Review logging so that secrets and private user messages are not exposed.
