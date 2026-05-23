# AI Trading Bot

Automated trading bot for XAUUSD and EURUSD using MetaTrader 5, Ollama (local LLM), and Discord.

## Architecture

```
main.py          — TradingEngine: startup, polling loop, orchestration
config.py        — All env vars and constants
core/
  mt5_client.py      — MT5 connection, market data, order placement
  ollama_client.py   — Ollama LLM inference, JSON parsing, token tracking
  risk_manager.py    — Lot clamping, order validation, daily limits
  session_manager.py — Daily session state, trade history (JSON)
  chart_generator.py — Candlestick PNG charts via mplfinance
bot/
  discord_bot.py  — discord.py Bot subclass, command tree setup
  commands.py     — Slash commands: /status /balance /positions /chat etc.
  notifier.py     — Discord embeds for trade open/close/error
prompts/
  trading_prompt.py — SYSTEM_PROMPT and USER_PROMPT_TEMPLATE for Ollama
data/            — session.json, trade_log.json (auto-created)
logs/            — Application logs (auto-created)
tests/
  conftest.py        — MT5 stub (Windows-only lib), env setup
  unit/              — pytest unit tests
```

## Requirements

| Component | Version |
|-----------|---------|
| Python | 3.10+ |
| MetaTrader 5 | Windows only |
| Ollama | Running locally |
| Discord Bot | Token required |

## Dependencies

```
MetaTrader5>=5.0.45
discord.py>=2.3.2
mplfinance>=0.12.10b0
pandas>=2.0.0
pandas-ta>=0.3.14b
python-dotenv>=1.0.0
apscheduler>=3.10.4
matplotlib>=3.7.0
requests>=2.31.0
```

## Installation

### 1. Python environment

```bash
# From the trading-bot directory
pip install -r requirements.txt
```

> **Note:** `MetaTrader5` only installs on Windows. On macOS/Linux the bot runs in stub mode (no real trades).

### 2. Ollama

Install Ollama from https://ollama.com then pull the model:

```bash
ollama pull qwen2.5:7b
```

Verify it is running:

```bash
ollama list   # should show qwen2.5:7b
```

### 3. MetaTrader 5

- Install MT5 terminal from your broker (e.g. FBS, XM, ICMarkets)
- Enable **Algo Trading** in the terminal settings
- Create a demo account and note login / password / server

### 4. Discord Bot

1. Go to https://discord.com/developers/applications
2. Create a new application → Bot section → copy the Token
3. Enable **Message Content Intent** and **Server Members Intent**
4. Invite the bot to your server with `applications.commands` + `bot` scopes

### 5. Environment variables

```bash
cp .env.example .env
```

Edit `.env`:

```
MT5_LOGIN=123456
MT5_PASSWORD=your_password
MT5_SERVER=FBS-Demo

DISCORD_TOKEN=your_bot_token_here
DISCORD_CHANNEL_ID=1234567890

OLLAMA_HOST=http://localhost:11434
OLLAMA_MODEL=qwen2.5:7b

SYMBOLS=XAUUSD,EURUSD
POLL_INTERVAL=900
MAX_LOT=0.1
MAX_POSITIONS=3
```

## Running the Bot

```bash
# From the trading-bot directory
python main.py
```

The bot will:
1. Connect to MT5 and verify account
2. Check Ollama health
3. Load or reset today's session
4. Send a startup message to Discord with a dry-run analysis
5. Start the polling loop every `POLL_INTERVAL` seconds (default 15 min)

## Risk Settings

| Parameter | Default | Description |
|-----------|---------|-------------|
| `MAX_LOT` | `0.1` | Maximum lot size per order (hard cap) |
| `MAX_POSITIONS` | `3` | Maximum concurrent open positions |
| `DAILY_LOSS_MIN_PCT` | `3%` | Minimum daily loss limit |
| `DAILY_LOSS_MAX_PCT` | `5%` | Maximum daily loss limit |
| `POLL_INTERVAL` | `900s` | Seconds between market analysis cycles |

The AI-suggested `daily_loss_limit` is always clamped between 3% and 5% of balance.

## Discord Commands

| Command | Description |
|---------|-------------|
| `/status` | Show today's session summary (PnL, trades, limits) |
| `/balance` | Show current MT5 account balance and equity |
| `/positions` | List all open positions |
| `/close <ticket>` | Close a specific position by ticket number |
| `/closeall` | Close all open positions |
| `/tokens` | Show today's Ollama token usage |
| `/pause` | Pause the trading loop (no new orders) |
| `/resume` | Resume the trading loop |
| `/chat <message>` | Send a free-text message to the LLM |
| `/limit` | Show current daily loss limit and profit target |

## Running Tests

### Install test dependencies

```bash
pip install pytest
```

### Run all tests

```bash
# From the trading-bot directory
pytest tests/ -v
```

### Run a specific test file

```bash
pytest tests/unit/test_risk_manager.py -v
pytest tests/unit/test_session_manager.py -v
pytest tests/unit/test_ollama_client.py -v
pytest tests/unit/test_prompts.py -v
pytest tests/unit/test_regression.py -v
```

### Run a specific test class or test

```bash
pytest tests/unit/test_risk_manager.py::TestValidateOrder -v
pytest tests/unit/test_regression.py::TestBug1MutableDefault -v
```

### Expected result

```
81 passed in Xs
```

### Test coverage by module

| Test file | Module tested | Tests |
|-----------|--------------|-------|
| `test_risk_manager.py` | `core/risk_manager.py` | 23 |
| `test_session_manager.py` | `core/session_manager.py` | 12 |
| `test_ollama_client.py` | `core/ollama_client.py` | 19 |
| `test_prompts.py` | `prompts/trading_prompt.py` | 17 |
| `test_regression.py` | session + risk (bug regression) | 10 |

### Platform note

On macOS/Linux, `MetaTrader5` is stubbed out in `tests/conftest.py`. All unit tests pass on any platform.

## Project Structure

```
trading-bot/
├── .env.example         # Environment variable template
├── .gitignore
├── config.py            # Constants and env loading
├── main.py              # Entry point — TradingEngine
├── requirements.txt     # Python dependencies
├── SETUP.md             # Detailed step-by-step setup guide
├── bot/
│   ├── commands.py      # Discord slash commands
│   ├── discord_bot.py   # Bot class and setup hook
│   └── notifier.py      # Discord message formatting
├── core/
│   ├── chart_generator.py
│   ├── mt5_client.py
│   ├── ollama_client.py
│   ├── risk_manager.py
│   └── session_manager.py
├── data/                # Runtime data (session.json, trade_log.json)
├── logs/                # Application logs
├── prompts/
│   └── trading_prompt.py
└── tests/
    ├── conftest.py
    └── unit/
        ├── test_ollama_client.py
        ├── test_prompts.py
        ├── test_regression.py
        ├── test_risk_manager.py
        └── test_session_manager.py
```
