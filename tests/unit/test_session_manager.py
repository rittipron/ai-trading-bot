import json
import os
import tempfile
from unittest.mock import patch
import pytest

from core.session_manager import SessionManager, _today_bkk


@pytest.fixture
def tmp_session(tmp_path):
    """SessionManager backed by temp files."""
    session_file = str(tmp_path / "session.json")
    trade_log_file = str(tmp_path / "trade_log.json")
    with (
        patch("core.session_manager.SESSION_FILE", session_file),
        patch("core.session_manager.TRADE_LOG_FILE", trade_log_file),
        patch("core.session_manager.DATA_DIR", str(tmp_path)),
    ):
        yield SessionManager()


# ── load_or_reset ─────────────────────────────────────────────────────────────

class TestLoadOrReset:
    def test_creates_new_session_on_first_run(self, tmp_session):
        session = tmp_session.load_or_reset(balance=1000.0)
        assert session["date"] == _today_bkk()
        assert session["starting_balance"] == 1000.0
        assert session["pnl_today"] == 0.0
        assert session["trades_today"] == 0

    def test_resets_session_on_new_day(self, tmp_session):
        tmp_session._session = {
            "date": "2020-01-01",
            "pnl_today": 99.0,
            "starting_balance": 500.0,
            "trades_today": 5,
        }
        session = tmp_session.load_or_reset(balance=1200.0)
        assert session["date"] == _today_bkk()
        assert session["pnl_today"] == 0.0
        assert session["starting_balance"] == 1200.0

    def test_keeps_same_day_session(self, tmp_session):
        today = _today_bkk()
        tmp_session._session = {
            "date": today,
            "pnl_today": 25.0,
            "starting_balance": 1000.0,
            "trades_today": 3,
            "daily_loss_limit": 30.0,
            "daily_profit_target": 50.0,
            "paused": False,
            "token_usage": {},
            "trade_history": [],
        }
        session = tmp_session.load_or_reset(balance=1025.0)
        assert session["pnl_today"] == 25.0
        assert session["trades_today"] == 3


# ── update_daily_limits ───────────────────────────────────────────────────────

class TestUpdateDailyLimits:
    def test_stores_loss_limit_and_profit_target(self, tmp_session):
        tmp_session.load_or_reset(1000.0)
        tmp_session.update_daily_limits(35.0, 60.0)
        sess = tmp_session.get()
        assert sess["daily_loss_limit"] == 35.0
        assert sess["daily_profit_target"] == 60.0


# ── record_trade_open / close ─────────────────────────────────────────────────

class TestTradeRecording:
    def test_record_open_increments_trades_today(self, tmp_session):
        tmp_session.load_or_reset(1000.0)
        tmp_session.record_trade_open(
            ticket=12345, symbol="XAUUSD", action="BUY",
            lot=0.02, entry=2345.5, sl=2340.0, tp=2355.0,
            reason_th="EMA cross",
        )
        sess = tmp_session.get()
        assert sess["trades_today"] == 1

    def test_record_open_appends_to_history(self, tmp_session):
        tmp_session.load_or_reset(1000.0)
        tmp_session.record_trade_open(
            ticket=99, symbol="EURUSD", action="SELL",
            lot=0.01, entry=1.085, sl=1.090, tp=1.075,
            reason_th="MACD negative",
        )
        history = tmp_session.get()["trade_history"]
        assert len(history) == 1
        assert history[0]["ticket"] == 99
        assert history[0]["action"] == "SELL"

    def test_record_close_updates_pnl(self, tmp_session):
        tmp_session.load_or_reset(1000.0)
        tmp_session.record_trade_open(
            ticket=100, symbol="XAUUSD", action="BUY",
            lot=0.02, entry=2345.5, sl=2340.0, tp=2355.0,
            reason_th="test",
        )
        tmp_session.record_trade_close(ticket=100, close_price=2355.0, pnl=9.5)
        sess = tmp_session.get()
        assert sess["pnl_today"] == 9.5

    def test_record_close_sets_close_fields(self, tmp_session):
        tmp_session.load_or_reset(1000.0)
        tmp_session.record_trade_open(
            ticket=200, symbol="XAUUSD", action="BUY",
            lot=0.02, entry=2345.5, sl=2340.0, tp=2355.0,
            reason_th="test",
        )
        tmp_session.record_trade_close(ticket=200, close_price=2340.0, pnl=-5.5)
        trade = tmp_session.get()["trade_history"][0]
        assert trade["close_price"] == 2340.0
        assert trade["pnl"] == -5.5
        assert trade["close_time"] is not None

    def test_multiple_closes_accumulate_pnl(self, tmp_session):
        tmp_session.load_or_reset(1000.0)
        tmp_session.record_trade_open(1, "XAUUSD", "BUY", 0.01, 2345, 2340, 2355, "r1")
        tmp_session.record_trade_open(2, "EURUSD", "SELL", 0.01, 1.085, 1.090, 1.075, "r2")
        tmp_session.record_trade_close(1, 2355.0, 10.0)
        tmp_session.record_trade_close(2, 1.075, 8.0)
        assert tmp_session.get()["pnl_today"] == 18.0


# ── paused flag ───────────────────────────────────────────────────────────────

class TestPausedFlag:
    def test_default_not_paused(self, tmp_session):
        tmp_session.load_or_reset(1000.0)
        assert tmp_session.is_paused() is False

    def test_set_paused_true(self, tmp_session):
        tmp_session.load_or_reset(1000.0)
        tmp_session.set_paused(True)
        assert tmp_session.is_paused() is True

    def test_set_paused_false(self, tmp_session):
        tmp_session.load_or_reset(1000.0)
        tmp_session.set_paused(True)
        tmp_session.set_paused(False)
        assert tmp_session.is_paused() is False
