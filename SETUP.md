# Setup Guide

## Requirements

- Windows 10/11 (MetaTrader5 Python library is Windows-only)
- Python 3.10+
- MetaTrader 5 terminal installed and logged in
- Ollama running locally (`ollama serve`)
- Discord bot token + channel ID

## 1. Install dependencies

```bash
pip install -r requirements.txt
```

## 2. Pull Ollama model

```bash
ollama pull qwen2.5:7b
```

## 3. Configure environment

```bash
cp .env.example .env
```

Edit `.env` and fill in:
- `MT5_LOGIN` — your MT5 account number
- `MT5_PASSWORD` — your MT5 password
- `MT5_SERVER` — your broker server name (check in MT5 terminal)
- `DISCORD_TOKEN` — Discord bot token from discord.com/developers
- `DISCORD_CHANNEL_ID` — right-click channel → Copy ID (enable Developer Mode first)

## 4. Create Discord bot

1. Go to https://discord.com/developers/applications
2. New Application → Bot → Reset Token → copy token
3. Bot permissions: `Send Messages`, `Embed Links`, `Attach Files`, `Use Slash Commands`
4. OAuth2 → URL Generator → bot + applications.commands → invite to server

## 5. Run

```bash
python main.py
```

## File structure

```
trading-bot/
├── main.py                  # Entry point
├── config.py                # Config loader
├── requirements.txt
├── SETUP.md
├── .env.example
├── .env                     # Your credentials (never commit)
├── core/
│   ├── mt5_client.py        # MT5 connection + data + orders
│   ├── ollama_client.py     # Ollama API
│   ├── risk_manager.py      # Hard rules (Ollama cannot override)
│   ├── session_manager.py   # Daily state (JSON)
│   └── chart_generator.py   # mplfinance chart → PNG bytes
├── bot/
│   ├── discord_bot.py       # Discord bot setup
│   ├── commands.py          # Slash commands
│   └── notifier.py          # Send embeds + charts
├── prompts/
│   └── trading_prompt.py    # Ollama prompt templates
├── data/
│   ├── session.json         # Daily state (auto-created)
│   └── trade_log.json       # Trade history (auto-created)
└── logs/
    └── trading.log          # Application log
```

## Risk settings (hardcoded in config.py)

| Setting | Value | Note |
|---------|-------|------|
| Max lot per order | 0.1 | Ollama cannot exceed this |
| Max open positions | 3 | Hard limit |
| Daily loss limit | 3%–5% of balance | Ollama sets it, clamped to this range |
| Min confidence | 50% | Orders below this threshold are skipped |
| SL required | Always | Orders without SL are rejected |
