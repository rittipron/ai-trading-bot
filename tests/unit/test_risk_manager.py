import pytest
from core.risk_manager import RiskManager


@pytest.fixture
def risk():
    return RiskManager()


@pytest.fixture
def base_account():
    return {"balance": 1000.0, "equity": 1000.0}


@pytest.fixture
def base_session():
    return {
        "pnl_today": 0.0,
        "daily_loss_limit": 30.0,   # 3% of 1000
        "daily_profit_target": 50.0,
        "trades_today": 0,
    }


@pytest.fixture
def good_decision():
    return {
        "action": "BUY",
        "symbol": "XAUUSD",
        "lot_size": 0.02,
        "entry_price": 2345.50,
        "stop_loss": 2340.00,
        "take_profit": 2355.00,
        "confidence": 0.78,
    }


# ── clamp_daily_loss_limit ───────────────────────────────────────────────────

class TestClampDailyLossLimit:
    def test_within_range_unchanged(self, risk):
        result = risk.clamp_daily_loss_limit(40.0, 1000.0)
        assert result == 40.0

    def test_below_floor_raises_to_3pct(self, risk):
        result = risk.clamp_daily_loss_limit(10.0, 1000.0)
        assert result == 30.0

    def test_above_cap_clamps_to_5pct(self, risk):
        result = risk.clamp_daily_loss_limit(100.0, 1000.0)
        assert result == 50.0

    def test_exactly_at_floor(self, risk):
        result = risk.clamp_daily_loss_limit(30.0, 1000.0)
        assert result == 30.0

    def test_exactly_at_cap(self, risk):
        result = risk.clamp_daily_loss_limit(50.0, 1000.0)
        assert result == 50.0

    def test_scales_with_balance(self, risk):
        result = risk.clamp_daily_loss_limit(999.0, 10000.0)
        assert result == 500.0  # capped at 5% of 10000


# ── validate_order ───────────────────────────────────────────────────────────

class TestValidateOrder:
    def test_hold_always_passes(self, risk, base_session, base_account):
        ok, reason = risk.validate_order(
            {"action": "HOLD"}, base_session, [], base_account
        )
        assert ok is True
        assert reason == ""

    def test_valid_buy_order_passes(self, risk, good_decision, base_session, base_account):
        ok, reason = risk.validate_order(good_decision, base_session, [], base_account)
        assert ok is True

    def test_missing_sl_rejected(self, risk, good_decision, base_session, base_account):
        good_decision["stop_loss"] = 0
        ok, reason = risk.validate_order(good_decision, base_session, [], base_account)
        assert ok is False
        assert "stop_loss" in reason.lower()

    def test_no_sl_key_rejected(self, risk, good_decision, base_session, base_account):
        del good_decision["stop_loss"]
        ok, reason = risk.validate_order(good_decision, base_session, [], base_account)
        assert ok is False

    def test_lot_capped_at_max(self, risk, good_decision, base_session, base_account):
        good_decision["lot_size"] = 0.5
        ok, _ = risk.validate_order(good_decision, base_session, [], base_account)
        assert ok is True
        assert good_decision["lot_size"] == 0.1  # clamped in-place

    def test_daily_loss_limit_blocks_order(self, risk, good_decision, base_account):
        session = {
            "pnl_today": -30.0,  # exactly at limit
            "daily_loss_limit": 30.0,
            "daily_profit_target": 50.0,
        }
        ok, reason = risk.validate_order(good_decision, session, [], base_account)
        assert ok is False
        assert "loss" in reason.lower()

    def test_profit_target_blocks_order(self, risk, good_decision, base_account):
        session = {
            "pnl_today": 50.0,
            "daily_loss_limit": 30.0,
            "daily_profit_target": 50.0,
        }
        ok, reason = risk.validate_order(good_decision, session, [], base_account)
        assert ok is False
        assert "profit" in reason.lower()

    def test_max_positions_blocks_order(self, risk, good_decision, base_session, base_account):
        open_positions = [{"ticket": i} for i in range(3)]  # MAX_POSITIONS = 3
        ok, reason = risk.validate_order(good_decision, base_session, open_positions, base_account)
        assert ok is False
        assert "position" in reason.lower()

    def test_low_confidence_blocks_order(self, risk, good_decision, base_session, base_account):
        good_decision["confidence"] = 0.3
        ok, reason = risk.validate_order(good_decision, base_session, [], base_account)
        assert ok is False
        assert "confidence" in reason.lower()

    def test_exactly_50pct_confidence_passes(self, risk, good_decision, base_session, base_account):
        # confidence < 0.5 is blocked; 0.5 is not < 0.5, so it passes
        good_decision["confidence"] = 0.5
        ok, _ = risk.validate_order(good_decision, base_session, [], base_account)
        assert ok is True

    def test_below_50pct_confidence_blocked(self, risk, good_decision, base_session, base_account):
        good_decision["confidence"] = 0.49
        ok, reason = risk.validate_order(good_decision, base_session, [], base_account)
        assert ok is False
        assert "confidence" in reason.lower()

    def test_sell_order_passes(self, risk, base_session, base_account):
        decision = {
            "action": "SELL",
            "lot_size": 0.01,
            "stop_loss": 2350.0,
            "take_profit": 2330.0,
            "confidence": 0.7,
        }
        ok, _ = risk.validate_order(decision, base_session, [], base_account)
        assert ok is True


# ── should_stop_trading ──────────────────────────────────────────────────────

class TestShouldStopTrading:
    def test_no_stop_when_profitable_within_target(self, risk, base_account):
        session = {"pnl_today": 20.0, "daily_loss_limit": 30.0, "daily_profit_target": 50.0}
        stop, reason = risk.should_stop_trading(session, base_account)
        assert stop is False

    def test_stop_when_loss_limit_hit(self, risk, base_account):
        session = {"pnl_today": -30.0, "daily_loss_limit": 30.0, "daily_profit_target": 50.0}
        stop, reason = risk.should_stop_trading(session, base_account)
        assert stop is True
        assert "loss" in reason.lower()

    def test_stop_when_profit_target_hit(self, risk, base_account):
        session = {"pnl_today": 55.0, "daily_loss_limit": 30.0, "daily_profit_target": 50.0}
        stop, reason = risk.should_stop_trading(session, base_account)
        assert stop is True
        assert "profit" in reason.lower()

    def test_no_stop_when_pnl_zero(self, risk, base_account):
        session = {"pnl_today": 0.0, "daily_loss_limit": 30.0, "daily_profit_target": 50.0}
        stop, _ = risk.should_stop_trading(session, base_account)
        assert stop is False

    def test_no_stop_when_profit_target_zero(self, risk, base_account):
        session = {"pnl_today": 100.0, "daily_loss_limit": 30.0, "daily_profit_target": 0.0}
        stop, _ = risk.should_stop_trading(session, base_account)
        assert stop is False
