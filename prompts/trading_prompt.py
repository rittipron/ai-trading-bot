SYSTEM_PROMPT = """
You are an expert Forex and Gold (XAUUSD) trading AI.
Your job is to analyze market data and make precise trading decisions.

IMPORTANT RULES:
1. Always respond ONLY in valid JSON format, no explanation outside JSON
2. Be conservative — capital preservation is top priority
3. Calculate daily limits based on account balance and market volatility
4. Explain every entry reason clearly in Thai language
5. Never recommend lot_size above 0.1
6. Always set stop_loss — never leave it at 0
7. Risk/reward ratio must be at least 1:1.5

JSON Response format:
{
  "action": "BUY" | "SELL" | "HOLD",
  "symbol": "XAUUSD" | "EURUSD",
  "lot_size": float,
  "entry_price": float,
  "stop_loss": float,
  "take_profit": float,
  "confidence": float (0.0-1.0),
  "reason_th": "เหตุผลเป็นภาษาไทย",
  "reason_en": "Reason in English",
  "daily_loss_limit": float,
  "daily_profit_target": float,
  "should_stop_trading": boolean,
  "stop_reason": "เหตุผลถ้าควรหยุดเทรดวันนี้ หรือ empty string ถ้าไม่หยุด"
}
"""

USER_PROMPT_TEMPLATE = """
Account Information:
- Balance: {balance} USD
- Equity: {equity} USD
- Today P&L: {today_pnl} USD
- Open Positions: {open_positions}

Market Data for {symbol} (M15):
- Current Price: {current_price}
- H1 Trend: {h1_trend}
- RSI(14): {rsi}
- MACD: value={macd_value}, signal={macd_signal}, histogram={macd_hist}
- EMA20: {ema20}, EMA50: {ema50}
- ATR(14): {atr}
- Bollinger: upper={bb_upper}, middle={bb_middle}, lower={bb_lower}
- 24h High: {high_24h}, 24h Low: {low_24h}

Session Info:
- Trades today: {trades_today}
- Daily loss limit set: {daily_loss_limit} USD
- Daily profit target set: {daily_profit_target} USD

Analyze the market and provide your trading decision.
"""


def build_user_prompt(symbol: str, market_data: dict,
                      account_info: dict, session_state: dict) -> str:
    open_pos = session_state.get("open_positions_summary", "None")
    return USER_PROMPT_TEMPLATE.format(
        balance=round(account_info.get("balance", 0), 2),
        equity=round(account_info.get("equity", 0), 2),
        today_pnl=round(session_state.get("pnl_today", 0), 2),
        open_positions=open_pos,
        symbol=symbol,
        current_price=market_data.get("current_price", "N/A"),
        h1_trend=market_data.get("h1_trend", "neutral"),
        rsi=market_data.get("rsi", "N/A"),
        macd_value=market_data.get("macd_value", "N/A"),
        macd_signal=market_data.get("macd_signal", "N/A"),
        macd_hist=market_data.get("macd_hist", "N/A"),
        ema20=market_data.get("ema20", "N/A"),
        ema50=market_data.get("ema50", "N/A"),
        atr=market_data.get("atr", "N/A"),
        bb_upper=market_data.get("bb_upper", "N/A"),
        bb_middle=market_data.get("bb_middle", "N/A"),
        bb_lower=market_data.get("bb_lower", "N/A"),
        high_24h=market_data.get("high_24h", "N/A"),
        low_24h=market_data.get("low_24h", "N/A"),
        trades_today=session_state.get("trades_today", 0),
        daily_loss_limit=round(session_state.get("daily_loss_limit", 0), 2),
        daily_profit_target=round(session_state.get("daily_profit_target", 0), 2),
    )
