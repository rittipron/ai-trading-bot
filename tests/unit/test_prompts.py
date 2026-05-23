import pytest
from prompts.trading_prompt import build_user_prompt, SYSTEM_PROMPT, USER_PROMPT_TEMPLATE


@pytest.fixture
def market_data():
    return {
        "current_price": 2345.50,
        "h1_trend": "bullish",
        "rsi": 42.5,
        "macd_value": 0.00123,
        "macd_signal": 0.00098,
        "macd_hist": 0.00025,
        "ema20": 2340.0,
        "ema50": 2330.0,
        "atr": 5.20,
        "bb_upper": 2360.0,
        "bb_middle": 2345.0,
        "bb_lower": 2330.0,
        "high_24h": 2370.0,
        "low_24h": 2310.0,
    }


@pytest.fixture
def account_info():
    return {"balance": 1024.50, "equity": 1030.00}


@pytest.fixture
def session_state():
    return {
        "pnl_today": 15.50,
        "trades_today": 3,
        "daily_loss_limit": 30.0,
        "daily_profit_target": 50.0,
        "open_positions_summary": "None",
    }


class TestBuildUserPrompt:
    def test_contains_symbol(self, market_data, account_info, session_state):
        result = build_user_prompt("XAUUSD", market_data, account_info, session_state)
        assert "XAUUSD" in result

    def test_contains_balance(self, market_data, account_info, session_state):
        result = build_user_prompt("XAUUSD", market_data, account_info, session_state)
        assert "1024.5" in result

    def test_contains_current_price(self, market_data, account_info, session_state):
        result = build_user_prompt("XAUUSD", market_data, account_info, session_state)
        assert "2345.5" in result

    def test_contains_rsi(self, market_data, account_info, session_state):
        result = build_user_prompt("EURUSD", market_data, account_info, session_state)
        assert "42.5" in result

    def test_contains_pnl_today(self, market_data, account_info, session_state):
        result = build_user_prompt("XAUUSD", market_data, account_info, session_state)
        assert "15.5" in result

    def test_contains_daily_loss_limit(self, market_data, account_info, session_state):
        result = build_user_prompt("XAUUSD", market_data, account_info, session_state)
        assert "30.0" in result

    def test_contains_profit_target(self, market_data, account_info, session_state):
        result = build_user_prompt("XAUUSD", market_data, account_info, session_state)
        assert "50.0" in result

    def test_contains_h1_trend(self, market_data, account_info, session_state):
        result = build_user_prompt("XAUUSD", market_data, account_info, session_state)
        assert "bullish" in result

    def test_eurusd_symbol_included(self, market_data, account_info, session_state):
        result = build_user_prompt("EURUSD", market_data, account_info, session_state)
        assert "EURUSD" in result
        assert "XAUUSD" not in result

    def test_missing_market_key_uses_na(self, account_info, session_state):
        result = build_user_prompt("XAUUSD", {}, account_info, session_state)
        assert "N/A" in result

    def test_zero_balance_rendered(self, market_data, session_state):
        result = build_user_prompt("XAUUSD", market_data, {"balance": 0, "equity": 0}, session_state)
        assert "0" in result

    def test_trades_today_rendered(self, market_data, account_info, session_state):
        session_state["trades_today"] = 7
        result = build_user_prompt("XAUUSD", market_data, account_info, session_state)
        assert "7" in result


class TestSystemPrompt:
    def test_json_instruction_present(self):
        assert "JSON" in SYSTEM_PROMPT

    def test_action_values_defined(self):
        assert "BUY" in SYSTEM_PROMPT
        assert "SELL" in SYSTEM_PROMPT
        assert "HOLD" in SYSTEM_PROMPT

    def test_confidence_field_defined(self):
        assert "confidence" in SYSTEM_PROMPT

    def test_stop_loss_required_mentioned(self):
        assert "stop_loss" in SYSTEM_PROMPT

    def test_thai_language_instruction(self):
        assert "Thai" in SYSTEM_PROMPT or "ภาษาไทย" in SYSTEM_PROMPT
