import os
from dotenv import load_dotenv

load_dotenv()

# MT5
MT5_LOGIN = int(os.getenv("MT5_LOGIN", "0"))
MT5_PASSWORD = os.getenv("MT5_PASSWORD", "")
MT5_SERVER = os.getenv("MT5_SERVER", "FBS-Demo")

# Discord
DISCORD_TOKEN = os.getenv("DISCORD_TOKEN", "")
DISCORD_CHANNEL_ID = int(os.getenv("DISCORD_CHANNEL_ID", "0"))

# Ollama
OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:7b")
OLLAMA_TIMEOUT = 60

# Trading
SYMBOLS = os.getenv("SYMBOLS", "XAUUSD,EURUSD").split(",")
POLL_INTERVAL = int(os.getenv("POLL_INTERVAL", "900"))  # seconds
MAX_LOT = float(os.getenv("MAX_LOT", "0.1"))
MAX_POSITIONS = int(os.getenv("MAX_POSITIONS", "3"))

# Risk hard limits (Ollama cannot override these)
DAILY_LOSS_MIN_PCT = 0.03   # floor: 3%
DAILY_LOSS_MAX_PCT = 0.05   # cap: 5%

# Paths
DATA_DIR = os.path.join(os.path.dirname(__file__), "data")
SESSION_FILE = os.path.join(DATA_DIR, "session.json")
TRADE_LOG_FILE = os.path.join(DATA_DIR, "trade_log.json")
LOG_FILE = os.path.join(os.path.dirname(__file__), "logs", "trading.log")

# Chart
CHART_CANDLES = 100
CHART_TIMEFRAME = "M15"
