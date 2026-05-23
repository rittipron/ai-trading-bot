import sys
import os

# make trading-bot root importable
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

# stub MetaTrader5 so tests run on non-Windows machines
import types

mt5_stub = types.ModuleType("MetaTrader5")
mt5_stub.initialize = lambda: True
mt5_stub.login = lambda *a, **kw: True
mt5_stub.shutdown = lambda: None
mt5_stub.account_info = lambda: None
mt5_stub.last_error = lambda: (0, "")
mt5_stub.TIMEFRAME_M1 = 1
mt5_stub.TIMEFRAME_M5 = 5
mt5_stub.TIMEFRAME_M15 = 15
mt5_stub.TIMEFRAME_M30 = 30
mt5_stub.TIMEFRAME_H1 = 16385
mt5_stub.TIMEFRAME_H4 = 16388
mt5_stub.TIMEFRAME_D1 = 16408
mt5_stub.ORDER_TYPE_BUY = 0
mt5_stub.ORDER_TYPE_SELL = 1
mt5_stub.TRADE_ACTION_DEAL = 1
mt5_stub.ORDER_TIME_GTC = 0
mt5_stub.ORDER_FILLING_IOC = 1
mt5_stub.TRADE_RETCODE_DONE = 10009
mt5_stub.positions_get = lambda **kw: []
mt5_stub.symbol_info = lambda s: None
mt5_stub.symbol_info_tick = lambda s: None
mt5_stub.order_send = lambda r: None
mt5_stub.copy_rates_from_pos = lambda *a: None
sys.modules.setdefault("MetaTrader5", mt5_stub)

# stub pandas_ta
try:
    import pandas_ta  # noqa: F401
except ImportError:
    ta_stub = types.ModuleType("pandas_ta")
    sys.modules.setdefault("pandas_ta", ta_stub)

# provide a minimal .env so config.py doesn't fail
os.environ.setdefault("MT5_LOGIN", "0")
os.environ.setdefault("MT5_PASSWORD", "test")
os.environ.setdefault("MT5_SERVER", "Demo")
os.environ.setdefault("DISCORD_TOKEN", "test_token")
os.environ.setdefault("DISCORD_CHANNEL_ID", "0")
