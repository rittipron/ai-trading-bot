import json
import logging
import os
from datetime import datetime, timezone, timedelta
from typing import Optional

from config import SESSION_FILE, TRADE_LOG_FILE, DATA_DIR

logger = logging.getLogger(__name__)

TZ_OFFSET = timedelta(hours=7)  # GMT+7 Bangkok


def _today_bkk() -> str:
    return (datetime.now(timezone.utc) + TZ_OFFSET).strftime("%Y-%m-%d")


def _now_bkk_iso() -> str:
    return (datetime.now(timezone.utc) + TZ_OFFSET).isoformat()


DEFAULT_SESSION = {
    "date": "",
    "starting_balance": 0.0,
    "daily_loss_limit": 0.0,
    "daily_profit_target": 0.0,
    "trades_today": 0,
    "pnl_today": 0.0,
    "paused": False,
    # mutable fields are always set explicitly in _reset() — not stored here
}


class SessionManager:
    def __init__(self):
        os.makedirs(DATA_DIR, exist_ok=True)
        self._session: dict = {}
        self._load()

    def _load(self):
        if os.path.exists(SESSION_FILE):
            try:
                with open(SESSION_FILE, "r") as f:
                    self._session = json.load(f)
            except (json.JSONDecodeError, OSError) as e:
                logger.error("Failed to load session: %s", e)
                self._session = {}

    def _save(self):
        try:
            with open(SESSION_FILE, "w") as f:
                json.dump(self._session, f, indent=2, ensure_ascii=False)
        except OSError as e:
            logger.error("Failed to save session: %s", e)

    def load_or_reset(self, balance: float) -> dict:
        today = _today_bkk()
        if self._session.get("date") != today:
            logger.info("New day detected — resetting session (date=%s)", today)
            self._reset(today, balance)
        return dict(self._session)

    def _reset(self, date: str, balance: float):
        self._session = {
            **DEFAULT_SESSION,
            "date": date,
            "starting_balance": balance,
            "trade_history": [],
            "token_usage": {"prompt_tokens": 0, "completion_tokens": 0, "total": 0},
        }
        self._save()

    def get(self) -> dict:
        return dict(self._session)

    def update_daily_limits(self, loss_limit: float, profit_target: float):
        self._session["daily_loss_limit"] = loss_limit
        self._session["daily_profit_target"] = profit_target
        self._save()

    def record_trade_open(self, ticket: int, symbol: str, action: str,
                          lot: float, entry: float, sl: float, tp: float,
                          reason_th: str):
        trade = {
            "ticket": ticket,
            "symbol": symbol,
            "action": action,
            "lot": lot,
            "entry": entry,
            "sl": sl,
            "tp": tp,
            "reason_th": reason_th,
            "open_time": _now_bkk_iso(),
            "close_time": None,
            "close_price": None,
            "pnl": None,
        }
        self._session["trade_history"].append(trade)
        self._session["trades_today"] = self._session.get("trades_today", 0) + 1
        self._save()
        self._append_trade_log(trade)

    def record_trade_close(self, ticket: int, close_price: float, pnl: float):
        for trade in self._session.get("trade_history", []):
            if trade["ticket"] == ticket and trade["close_time"] is None:
                trade["close_time"] = _now_bkk_iso()
                trade["close_price"] = close_price
                trade["pnl"] = pnl
                break
        self._session["pnl_today"] = round(
            self._session.get("pnl_today", 0) + pnl, 2
        )
        self._save()

    def update_token_usage(self, token_usage: dict):
        self._session["token_usage"] = token_usage
        self._save()

    def set_paused(self, paused: bool):
        self._session["paused"] = paused
        self._save()

    def is_paused(self) -> bool:
        return self._session.get("paused", False)

    def _append_trade_log(self, trade: dict):
        log = []
        if os.path.exists(TRADE_LOG_FILE):
            try:
                with open(TRADE_LOG_FILE, "r") as f:
                    log = json.load(f)
            except (json.JSONDecodeError, OSError):
                log = []
        log.append(trade)
        try:
            with open(TRADE_LOG_FILE, "w") as f:
                json.dump(log, f, indent=2, ensure_ascii=False)
        except OSError as e:
            logger.error("Failed to write trade_log: %s", e)
