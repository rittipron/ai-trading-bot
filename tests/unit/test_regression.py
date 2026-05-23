"""
Regression tests for bugs found during QA.

Bug 1: DEFAULT_SESSION mutable objects shared across resets
  - Symptom: trade_history from reset A leaked into reset B
  - Fix: removed trade_history/token_usage from DEFAULT_SESSION template
  - File: core/session_manager.py

Bug 2: confidence threshold boundary — test had contradictory assertions
  - Symptom: test asserted both False and True for confidence=0.5
  - Fix: split into two tests; clarified threshold is strictly < 0.5
  - File: core/risk_manager.py (validate_order)
"""

import pytest
from unittest.mock import patch
from core.session_manager import SessionManager, DEFAULT_SESSION
from core.risk_manager import RiskManager


# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture
def tmp_session(tmp_path):
    session_file = str(tmp_path / "session.json")
    trade_log_file = str(tmp_path / "trade_log.json")
    with (
        patch("core.session_manager.SESSION_FILE", session_file),
        patch("core.session_manager.TRADE_LOG_FILE", trade_log_file),
        patch("core.session_manager.DATA_DIR", str(tmp_path)),
    ):
        yield SessionManager()


@pytest.fixture
def risk():
    return RiskManager()


@pytest.fixture
def base_account():
    return {"balance": 1000.0, "equity": 1000.0}


@pytest.fixture
def buy_decision():
    return {
        "action": "BUY",
        "lot_size": 0.02,
        "entry_price": 2345.50,
        "stop_loss": 2340.00,
        "take_profit": 2355.00,
        "confidence": 0.75,
    }


# ── Bug 1: mutable default shared across resets ───────────────────────────────

class TestBug1MutableDefault:
    def test_default_session_has_no_mutable_objects(self):
        """DEFAULT_SESSION must not contain list or dict values."""
        for key, value in DEFAULT_SESSION.items():
            assert not isinstance(value, (list, dict)), (
                f"DEFAULT_SESSION['{key}'] is mutable {type(value).__name__} — "
                "use primitives only to prevent shared-reference bugs"
            )

    def test_two_resets_get_independent_trade_history_lists(self, tmp_path):
        """Two separate SessionManager instances must not share trade_history."""
        sf1 = str(tmp_path / "s1.json")
        sf2 = str(tmp_path / "s2.json")
        tl = str(tmp_path / "tl.json")

        with patch("core.session_manager.SESSION_FILE", sf1), \
             patch("core.session_manager.TRADE_LOG_FILE", tl), \
             patch("core.session_manager.DATA_DIR", str(tmp_path)):
            sm1 = SessionManager()
            sm1.load_or_reset(1000.0)
            sm1.record_trade_open(1, "XAUUSD", "BUY", 0.01, 2345, 2340, 2355, "r1")

        with patch("core.session_manager.SESSION_FILE", sf2), \
             patch("core.session_manager.TRADE_LOG_FILE", tl), \
             patch("core.session_manager.DATA_DIR", str(tmp_path)):
            sm2 = SessionManager()
            sm2.load_or_reset(1000.0)
            assert sm2.get()["trade_history"] == [], (
                "sm2's trade_history should be empty — not inherited from sm1"
            )

    def test_reset_on_new_day_clears_trade_history(self, tmp_session):
        """Resetting on a new day must not carry over previous trade_history."""
        tmp_session._session = {
            "date": "2020-01-01",
            "trade_history": [{"ticket": 99, "action": "BUY"}],
            "pnl_today": 50.0,
        }
        tmp_session.load_or_reset(1000.0)
        assert tmp_session.get()["trade_history"] == []

    def test_reset_on_new_day_clears_token_usage(self, tmp_session):
        """Resetting on a new day must produce a fresh token_usage dict."""
        tmp_session._session = {
            "date": "2020-01-01",
            "token_usage": {"prompt_tokens": 9999, "completion_tokens": 9999, "total": 9999},
        }
        tmp_session.load_or_reset(1000.0)
        usage = tmp_session.get()["token_usage"]
        assert usage == {"prompt_tokens": 0, "completion_tokens": 0, "total": 0}

    def test_trade_history_not_shared_after_multiple_resets(self, tmp_session):
        """Multiple resets on the same instance must each produce a new list."""
        tmp_session.load_or_reset(1000.0)
        h1 = tmp_session.get()["trade_history"]
        tmp_session._session["date"] = "2000-01-01"  # force next reset
        tmp_session.load_or_reset(2000.0)
        h2 = tmp_session.get()["trade_history"]
        assert h1 is not h2, "Each reset must create a new list object"


# ── Bug 2: confidence threshold boundary ─────────────────────────────────────

class TestBug2ConfidenceBoundary:
    def test_confidence_0_49_is_blocked(self, risk, buy_decision, base_account):
        """0.49 < 0.5 → rejected."""
        session = {"pnl_today": 0, "daily_loss_limit": 30, "daily_profit_target": 50}
        buy_decision["confidence"] = 0.49
        ok, reason = risk.validate_order(buy_decision, session, [], base_account)
        assert ok is False
        assert "confidence" in reason.lower()

    def test_confidence_0_50_passes(self, risk, buy_decision, base_account):
        """0.50 is NOT < 0.5 → accepted."""
        session = {"pnl_today": 0, "daily_loss_limit": 30, "daily_profit_target": 50}
        buy_decision["confidence"] = 0.50
        ok, _ = risk.validate_order(buy_decision, session, [], base_account)
        assert ok is True

    def test_confidence_0_51_passes(self, risk, buy_decision, base_account):
        """0.51 > 0.5 → accepted."""
        session = {"pnl_today": 0, "daily_loss_limit": 30, "daily_profit_target": 50}
        buy_decision["confidence"] = 0.51
        ok, _ = risk.validate_order(buy_decision, session, [], base_account)
        assert ok is True

    def test_confidence_0_0_is_blocked(self, risk, buy_decision, base_account):
        """confidence=0 (Ollama silent / missing) → rejected."""
        session = {"pnl_today": 0, "daily_loss_limit": 30, "daily_profit_target": 50}
        buy_decision["confidence"] = 0.0
        ok, reason = risk.validate_order(buy_decision, session, [], base_account)
        assert ok is False

    def test_confidence_1_0_passes(self, risk, buy_decision, base_account):
        """confidence=1.0 (maximum) → accepted."""
        session = {"pnl_today": 0, "daily_loss_limit": 30, "daily_profit_target": 50}
        buy_decision["confidence"] = 1.0
        ok, _ = risk.validate_order(buy_decision, session, [], base_account)
        assert ok is True
