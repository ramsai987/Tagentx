## WARNING DO NOT PUSH YOUR API KEYS , TELEGRAM TOKEN KEYS INTO GITHUB ---use gitignore
-------------------------
# Telegram AI Agent Name As TaGentx

## 1. Project Overview

A Telegram-based AI assistant powered by Google Agent Development Kit (ADK) and Google's Gemini model. Users can communicate with the AI agent directly through Telegram.

## 2. Requirements

### 2.1 Software Requirements

- Python
- Google ADK
- Gemini API
- Telegram account
- Visual Studio Code
- Git (optional)

### 2.2 Python Dependencies

```bash means in you vscode terminal 

pip show python
pip install google-adk
pip install python-telegram-bot
pip install python-dotenv

```

### 2.3 API Credentials

The project requires:

- Gemini API key 
- Telegram Bot Token
- Telegram User ID

Credentials are stored in the `.env` file.

### 2.4 Hardware Requirements

- Windows 10 or Windows 11
- Minimum 4 GB RAM; 8 GB or more recommended
- Sufficient storage
- Stable internet connection

### 2.5 Network Requirements

The application communicates with:

- `api.telegram.org` for Telegram communication.
- `generativelanguage.googleapis.com` for Gemini API requests.

An unstable connection may cause timeouts, DNS failures, and connection errors.

## 3. Project Structure
STRUCTURE FOR FOLDER CRETATION TO THE PROJECT

TaGentx\
│
├── .venv\
├── README.md
│
├── X_Agent\
│   ├── __init__.py
│   ├── agent.py
│   └── .env
│
└── telegram_integration\
    ├── __init__.py
    ├── bot.py
    └── requirements.txt


## 4.1 installation

Activate the virtual environment:

```powershell

.\.venv\Scripts\Activate.ps1

```

Install dependencies:

```powershell

pip install -r telegram_integration/requirements.txt

```
## 4.2 adk X_agent set_up

## step-1
'''bash

adk --version
python --version
google-adk --version 

'''
---check these versions correctly installed or not---
## step-2

adk create youragent_name ex-adk create X_Agent

- it contains the follwing
- ask the llm model 1,2,3
- selcect the llm model 1,2,3 any model...

- than ask google or openai or any other model like 1,2,3
- if you select google then create the google api key...

- it ask the google api after paste the google api key it will automatically store in the .env file...
- than after it run the agent with command ....>

- activate the virtual environment with command
- source .venv/scripts/activate

## step-3

- than run the agent with command
'''bash
        adk run youragent_name ex:-adk run X_Agent
'''
- start comunicate with your agent by hi in your terminial at root_agent.

## step-4
Google ADK CLI Commands

Command         	     --Purpose
adk run X_Agent	         --Runs the agent in terminal mode.
adk api_server X_Agent   --Starts the ADK API server.
adk web	                 --Starts the ADK web interface for testing agents.
adk web --port 8000	     --Starts the web interface on port 8000.

Uses
1. adk run X_Agent
- Chat with the agent through the terminal.
- Test agent responses.

2. adk api_server X_Agent
- Exposes agent functionality through REST API endpoints.
- Allows external applications to communicate with the agent.

3. adk web
- Opens a browser-based interface.
- Test agents and conversations.
- Inspect sessions and agent responses.

4. adk web --port 8000
- http generate the like open it in any browser in local host

## 5. Execution

Run the Telegram bot:

```powershell

python -m telegram_integration.bot

```

Press `Ctrl + C` to stop the application.

## 6. Telegram Bot API Integration

### 6.1 Introduction

The Telegram Bot API allows the application to communicate with users through Telegram. The bot receives user messages and sends AI-generated responses.

### 6.2 Bot Creation

1. Open Telegram.
2. Search for `@BotFather`.
3. Send `/newbot`.
4. Enter a bot name.
5. Choose a unique username.
6. Copy the generated bot token.

The bot token is used to authenticate the application with Telegram.

### 6.3 Telegram Python Library

The project uses `python-telegram-bot` to interact with the Telegram Bot API.

Install:

```bash
pip install python-telegram-bot
```

Main components:

| Component            |Purpose                               |

| `ApplicationBuilder` | Creates the Telegram bot application |
| `CommandHandler`     | Handles commands such as `/start`    |
| `MessageHandler`     | Handles incoming text messages       |
| `filters`            | Filters incoming updates             |
| `send_message()`     | Sends responses to users             |
| `run_polling()`      | Continuously checks for new updates  |

### 6.4 Authentication

The Telegram bot token and authorized Telegram user ID are stored in the `.env` file.

```env
TELEGRAM_BOT_TOKEN=your_bot_token
TELEGRAM_USER_ID=your_user_id
```

The application checks the user's Telegram ID before processing messages.

### 6.5 Message Communication Flow

1. User sends a message through Telegram.
2. Telegram receives the message.
3. The bot retrieves updates using polling.
4. Python processes the incoming message.
5. The message is forwarded to the Google ADK agent.
6. The generated response is sent back to Telegram.

---

## 7. Google Gemini API Integration

### 7.1 Introduction

Google Gemini is the large language model used by the AI agent to understand user messages and generate responses.

The project uses Google Agent Development Kit (ADK) to connect the application to Gemini.

### 7.2 API Key Generation

1. Open [Google AI Studio](https://aistudio.google.com/).
2. Sign in with your Google account.
3. Navigate to API keys.
4. Create an API key.
5. Copy the generated key.
6. Store it securely in the `.env` file.

```env
GOOGLE_API_KEY=your_gemini_api_key
```

Never publish the API key in public repositories.

### 7.3 Google ADK Installation

Install Google ADK:

```bash
pip install google-adk
```

### 7.4 Agent Configuration

The agent is configured in `X_Agent/agent.py`.
- it alredy gives the code automatically while create agent using adk

```python
from google.adk.agents.llm_agent import Agent

root_agent = Agent(
    model="gemini-3.5-flash",
    name="root_agent",
    description="A helpful assistant for user questions.",
    instruction="Answer user questions to the best of your knowledge."
)
```

**Configuration parameters:**

| Parameter         | Description                   |

| `model`           | Specifies the Gemini model    |
| `name`            | Defines the agent name        |
| `description`     | Describes the agent's purpose |
| `instruction`     | Defines the agent's behavior  |

### 7.5 Google ADK Components

| Component                | Purpose                                  |

| `Agent`                  | Defines the AI agent                     |
| `Runner`                 | Executes the agent                       |
| `InMemorySessionService` | Manages temporary conversation sessions  |
| `Content`                | Represents message content               |
| `Part`                   | Represents individual content parts      |

### 7.6 Request and Response Flow

1. The Telegram bot receives a user message.
2. The bot creates an ADK message.
3. The ADK Runner passes the message to the agent.
4. The agent sends the request to the configured Gemini model.
5. Gemini generates a response.
6. ADK returns the response to the Telegram bot.
7. The bot sends the response to the user.

### 7.7 API Authentication

The Gemini API key is loaded from environment variables using `python-dotenv`.

```python
from dotenv import load_dotenv
import os

load_dotenv()

api_key = os.getenv("GOOGLE_API_KEY")
```

Google ADK uses the configured environment and model integration to authenticate requests.

### 7.8 Session Management

The project uses `InMemorySessionService` to maintain temporary conversation sessions.

**Limitation:** Session data is lost when the application stops or restarts. Persistent database storage can be added in a future version.

---

## 8. Combined System Architecture

```text
Telegram User
      |
      v
Telegram Bot API
      |
      v
Python Telegram Bot
      |
      v
Google ADK Runner
      |
      v
Root Agent
      |
      v
Google Gemini Model
      |
      v
Generated Response
      |
      v
Telegram Bot API
      |
      v
Telegram User
```

## 9. API Security

- Store API credentials in `.env`.
- Never hardcode API keys in Python files.
- Add `.env` to `.gitignore`.
- Restrict bot access using Telegram user ID.
- Revoke and replace exposed tokens immediately.
- Never share credentials in screenshots, logs, or public repositories.
## end just basice agent that say hi through your telegram---you can add tools later..