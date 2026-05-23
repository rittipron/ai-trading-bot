import logging
from datetime import datetime, timezone
from typing import Optional

import pandas as pd

logger = logging.getLogger(__name__)

try:
    import MetaTrader5 as mt5
    MT5_AVAILABLE = True
except ImportError:
    MT5_AVAILABLE = False
    logger.warning("MetaTrader5 not installed — MT5Client will run in mock mode")

try:
    import pandas_ta as ta
    TA_AVAILABLE = True
except ImportError:
    TA_AVAILABLE = False
    logger.warning("pandas_ta not installed — indicators will use fallback calculations")


TIMEFRAME_MAP = {
    "M1": 1, "M5": 5, "M15": 15, "M30": 30,
    "H1": 16385, "H4": 16388, "D1": 16408,
} if MT5_AVAILABLE else {}

if MT5_AVAILABLE:
    TIMEFRAME_MAP = {
        "M1": mt5.TIMEFRAME_M1,
        "M5": mt5.TIMEFRAME_M5,
        "M15": mt5.TIMEFRAME_M15,
        "M30": mt5.TIMEFRAME_M30,
        "H1": mt5.TIMEFRAME_H1,
        "H4": mt5.TIMEFRAME_H4,
        "D1": mt5.TIMEFRAME_D1,
    }


class MT5Client:
    def __init__(self, login: int, password: str, server: str):
        self.login = login
        self.password = password
        self.server = server
        self._connected = False

    def connect(self) -> bool:
        if not MT5_AVAILABLE:
            logger.warning("MT5 not available — skipping connection")
            return False
        try:
            if not mt5.initialize():
                logger.error("MT5 initialize failed: %s", mt5.last_error())
                return False
            if not mt5.login(self.login, self.password, self.server):
                logger.error("MT5 login failed: %s", mt5.last_error())
                return False
            self._connected = True
            info = mt5.account_info()
            logger.info("MT5 connected: account=%s server=%s", info.login, info.server)
            return True
        except Exception as e:
            logger.error("MT5 connect error: %s", e)
            return False

    def disconnect(self):
        if MT5_AVAILABLE and self._connected:
            mt5.shutdown()
            self._connected = False

    def ensure_connected(self) -> bool:
        if not self._connected:
            return self.connect()
        if MT5_AVAILABLE:
            if mt5.account_info() is None:
                logger.warning("MT5 connection lost — reconnecting")
                self._connected = False
                return self.connect()
        return True

    def get_account_info(self) -> dict:
        if not self.ensure_connected():
            return {}
        try:
            info = mt5.account_info()
            return {
                "balance": info.balance,
                "equity": info.equity,
                "margin": info.margin,
                "free_margin": info.margin_free,
                "profit": info.profit,
                "leverage": info.leverage,
                "currency": info.currency,
            }
        except Exception as e:
            logger.error("get_account_info error: %s", e)
            return {}

    def get_ohlcv(self, symbol: str, timeframe: str = "M15", count: int = 200) -> pd.DataFrame:
        if not self.ensure_connected():
            return pd.DataFrame()
        try:
            tf = TIMEFRAME_MAP.get(timeframe, mt5.TIMEFRAME_M15)
            rates = mt5.copy_rates_from_pos(symbol, tf, 0, count)
            if rates is None or len(rates) == 0:
                logger.error("No data for %s %s", symbol, timeframe)
                return pd.DataFrame()
            df = pd.DataFrame(rates)
            df["time"] = pd.to_datetime(df["time"], unit="s", utc=True)
            df.set_index("time", inplace=True)
            df.rename(columns={"tick_volume": "volume"}, inplace=True)
            return df[["open", "high", "low", "close", "volume"]]
        except Exception as e:
            logger.error("get_ohlcv error: %s", e)
            return pd.DataFrame()

    def get_indicators(self, symbol: str) -> dict:
        df_m15 = self.get_ohlcv(symbol, "M15", 200)
        df_h1 = self.get_ohlcv(symbol, "H1", 100)

        if df_m15.empty:
            return {}

        try:
            close = df_m15["close"]
            high = df_m15["high"]
            low = df_m15["low"]

            if TA_AVAILABLE:
                rsi = ta.rsi(close, length=14)
                macd_df = ta.macd(close, fast=12, slow=26, signal=9)
                ema20 = ta.ema(close, length=20)
                ema50 = ta.ema(close, length=50)
                atr = ta.atr(high, low, close, length=14)
                bb = ta.bbands(close, length=20, std=2)

                rsi_val = float(rsi.iloc[-1]) if rsi is not None else 50.0
                macd_val = float(macd_df["MACD_12_26_9"].iloc[-1]) if macd_df is not None else 0.0
                macd_sig = float(macd_df["MACDs_12_26_9"].iloc[-1]) if macd_df is not None else 0.0
                macd_hist = float(macd_df["MACDh_12_26_9"].iloc[-1]) if macd_df is not None else 0.0
                ema20_val = float(ema20.iloc[-1]) if ema20 is not None else float(close.iloc[-1])
                ema50_val = float(ema50.iloc[-1]) if ema50 is not None else float(close.iloc[-1])
                atr_val = float(atr.iloc[-1]) if atr is not None else 0.0
                bb_upper = float(bb["BBU_20_2.0"].iloc[-1]) if bb is not None else float(close.iloc[-1])
                bb_mid = float(bb["BBM_20_2.0"].iloc[-1]) if bb is not None else float(close.iloc[-1])
                bb_lower = float(bb["BBL_20_2.0"].iloc[-1]) if bb is not None else float(close.iloc[-1])
            else:
                # simple fallback
                rsi_val = 50.0
                macd_val = macd_sig = macd_hist = 0.0
                ema20_val = float(close.rolling(20).mean().iloc[-1])
                ema50_val = float(close.rolling(50).mean().iloc[-1])
                atr_val = float((high - low).rolling(14).mean().iloc[-1])
                bb_mid = float(close.rolling(20).mean().iloc[-1])
                std = float(close.rolling(20).std().iloc[-1])
                bb_upper = bb_mid + 2 * std
                bb_lower = bb_mid - 2 * std

            # H1 trend
            h1_trend = "neutral"
            if not df_h1.empty and TA_AVAILABLE:
                h1_ema20 = ta.ema(df_h1["close"], length=20)
                h1_ema50 = ta.ema(df_h1["close"], length=50)
                if h1_ema20 is not None and h1_ema50 is not None:
                    if float(h1_ema20.iloc[-1]) > float(h1_ema50.iloc[-1]):
                        h1_trend = "bullish"
                    else:
                        h1_trend = "bearish"

            # 24h high/low
            df_h1_24 = df_h1.iloc[-24:] if len(df_h1) >= 24 else df_h1
            high_24h = float(df_h1_24["high"].max()) if not df_h1_24.empty else float(high.iloc[-1])
            low_24h = float(df_h1_24["low"].min()) if not df_h1_24.empty else float(low.iloc[-1])

            return {
                "current_price": float(close.iloc[-1]),
                "rsi": round(rsi_val, 2),
                "macd_value": round(macd_val, 5),
                "macd_signal": round(macd_sig, 5),
                "macd_hist": round(macd_hist, 5),
                "ema20": round(ema20_val, 5),
                "ema50": round(ema50_val, 5),
                "atr": round(atr_val, 5),
                "bb_upper": round(bb_upper, 5),
                "bb_middle": round(bb_mid, 5),
                "bb_lower": round(bb_lower, 5),
                "high_24h": round(high_24h, 5),
                "low_24h": round(low_24h, 5),
                "h1_trend": h1_trend,
            }
        except Exception as e:
            logger.error("get_indicators error: %s", e)
            return {}

    def get_open_positions(self) -> list:
        if not self.ensure_connected():
            return []
        try:
            positions = mt5.positions_get()
            if positions is None:
                return []
            result = []
            for p in positions:
                result.append({
                    "ticket": p.ticket,
                    "symbol": p.symbol,
                    "type": "BUY" if p.type == 0 else "SELL",
                    "lot": p.volume,
                    "open_price": p.price_open,
                    "sl": p.sl,
                    "tp": p.tp,
                    "profit": p.profit,
                    "open_time": datetime.fromtimestamp(p.time, tz=timezone.utc).isoformat(),
                })
            return result
        except Exception as e:
            logger.error("get_open_positions error: %s", e)
            return []

    def place_order(self, symbol: str, action: str, lot: float,
                    sl: float, tp: float) -> Optional[int]:
        if not self.ensure_connected():
            return None
        try:
            symbol_info = mt5.symbol_info(symbol)
            if symbol_info is None:
                logger.error("Symbol %s not found", symbol)
                return None

            price = mt5.symbol_info_tick(symbol)
            if price is None:
                logger.error("Cannot get tick for %s", symbol)
                return None

            order_type = mt5.ORDER_TYPE_BUY if action == "BUY" else mt5.ORDER_TYPE_SELL
            ask_bid = price.ask if action == "BUY" else price.bid

            request = {
                "action": mt5.TRADE_ACTION_DEAL,
                "symbol": symbol,
                "volume": lot,
                "type": order_type,
                "price": ask_bid,
                "sl": sl,
                "tp": tp,
                "deviation": 20,
                "magic": 20260101,
                "comment": "AI-bot",
                "type_time": mt5.ORDER_TIME_GTC,
                "type_filling": mt5.ORDER_FILLING_IOC,
            }

            result = mt5.order_send(request)
            if result is None or result.retcode != mt5.TRADE_RETCODE_DONE:
                code = result.retcode if result else "None"
                logger.error("place_order failed: retcode=%s", code)
                return None

            logger.info("Order placed: ticket=%s symbol=%s action=%s lot=%s",
                        result.order, symbol, action, lot)
            return result.order
        except Exception as e:
            logger.error("place_order error: %s", e)
            return None

    def close_position(self, ticket: int) -> bool:
        if not self.ensure_connected():
            return False
        try:
            positions = mt5.positions_get(ticket=ticket)
            if not positions:
                logger.error("Position %s not found", ticket)
                return False

            pos = positions[0]
            close_type = mt5.ORDER_TYPE_SELL if pos.type == 0 else mt5.ORDER_TYPE_BUY
            tick = mt5.symbol_info_tick(pos.symbol)
            price = tick.bid if pos.type == 0 else tick.ask

            request = {
                "action": mt5.TRADE_ACTION_DEAL,
                "symbol": pos.symbol,
                "volume": pos.volume,
                "type": close_type,
                "position": ticket,
                "price": price,
                "deviation": 20,
                "magic": 20260101,
                "comment": "AI-bot close",
                "type_time": mt5.ORDER_TIME_GTC,
                "type_filling": mt5.ORDER_FILLING_IOC,
            }

            result = mt5.order_send(request)
            if result is None or result.retcode != mt5.TRADE_RETCODE_DONE:
                code = result.retcode if result else "None"
                logger.error("close_position failed: ticket=%s retcode=%s", ticket, code)
                return False

            logger.info("Position closed: ticket=%s", ticket)
            return True
        except Exception as e:
            logger.error("close_position error: %s", e)
            return False

    def close_all_positions(self) -> int:
        positions = self.get_open_positions()
        closed = 0
        for p in positions:
            if self.close_position(p["ticket"]):
                closed += 1
        logger.info("close_all_positions: closed %d/%d", closed, len(positions))
        return closed
