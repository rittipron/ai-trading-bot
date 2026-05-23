import logging

from config import MAX_LOT, MAX_POSITIONS, DAILY_LOSS_MIN_PCT, DAILY_LOSS_MAX_PCT

logger = logging.getLogger(__name__)


class RiskViolation(Exception):
    pass


class RiskManager:
    """Hard rules that Ollama cannot override."""

    def __init__(self):
        self.max_lot = MAX_LOT
        self.max_positions = MAX_POSITIONS
        self.daily_loss_min_pct = DAILY_LOSS_MIN_PCT
        self.daily_loss_max_pct = DAILY_LOSS_MAX_PCT

    def clamp_daily_loss_limit(self, ai_limit: float, balance: float) -> float:
        """
        Enforce daily loss limit is between 3%–5% of balance.
        If Ollama sets below 3% → use 3%. Above 5% → cap at 5%.
        """
        min_limit = round(balance * self.daily_loss_min_pct, 2)
        max_limit = round(balance * self.daily_loss_max_pct, 2)
        clamped = max(min_limit, min(max_limit, ai_limit))
        if clamped != ai_limit:
            logger.info(
                "Daily loss limit clamped: ai=%.2f → enforced=%.2f (balance=%.2f)",
                ai_limit, clamped, balance
            )
        return clamped

    def validate_order(self, decision: dict, session_state: dict,
                       open_positions: list, account_info: dict) -> tuple[bool, str]:
        """
        Returns (ok, reason).
        Called before every place_order.
        """
        action = decision.get("action", "HOLD")
        if action == "HOLD":
            return True, ""

        balance = account_info.get("balance", 0)
        pnl_today = session_state.get("pnl_today", 0)
        daily_loss_limit = session_state.get("daily_loss_limit", balance * self.daily_loss_min_pct)
        daily_profit_target = session_state.get("daily_profit_target", 0)

        # 1. Daily loss exceeded
        if pnl_today < 0 and abs(pnl_today) >= daily_loss_limit:
            msg = f"Daily loss limit reached: P&L={pnl_today:.2f}, limit={daily_loss_limit:.2f}"
            logger.warning(msg)
            return False, msg

        # 2. Daily profit target reached
        if daily_profit_target > 0 and pnl_today >= daily_profit_target:
            msg = f"Daily profit target reached: P&L={pnl_today:.2f}, target={daily_profit_target:.2f}"
            logger.info(msg)
            return False, msg

        # 3. Max open positions
        if len(open_positions) >= self.max_positions:
            msg = f"Max positions reached: {len(open_positions)}/{self.max_positions}"
            logger.warning(msg)
            return False, msg

        # 4. Lot size cap
        lot = decision.get("lot_size", 0)
        if lot > self.max_lot:
            logger.warning("Lot size capped: ai=%.3f → %.3f", lot, self.max_lot)
            decision["lot_size"] = self.max_lot

        # 5. SL must exist
        sl = decision.get("stop_loss", 0)
        if not sl or sl == 0:
            msg = "No stop_loss in decision — order rejected"
            logger.error(msg)
            return False, msg

        # 6. Confidence threshold
        confidence = decision.get("confidence", 0)
        if confidence < 0.5:
            msg = f"Confidence too low: {confidence:.2f} < 0.5"
            logger.info(msg)
            return False, msg

        return True, ""

    def should_stop_trading(self, session_state: dict, account_info: dict) -> tuple[bool, str]:
        """Check if trading should halt for today."""
        balance = account_info.get("balance", 0)
        pnl_today = session_state.get("pnl_today", 0)
        daily_loss_limit = session_state.get("daily_loss_limit", balance * self.daily_loss_min_pct)
        daily_profit_target = session_state.get("daily_profit_target", 0)

        if pnl_today < 0 and abs(pnl_today) >= daily_loss_limit:
            return True, f"บรรลุ loss limit วันนี้ (P&L: {pnl_today:.2f} USD)"

        if daily_profit_target > 0 and pnl_today >= daily_profit_target:
            return True, f"บรรลุ profit target วันนี้ (P&L: +{pnl_today:.2f} USD)"

        return False, ""
