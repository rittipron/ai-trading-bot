import asyncio
import logging
import os
import sys
from datetime import datetime, timezone

from config import (
    MT5_LOGIN, MT5_PASSWORD, MT5_SERVER,
    DISCORD_TOKEN, OLLAMA_MODEL,
    SYMBOLS, POLL_INTERVAL, LOG_FILE,
)
from core.mt5_client import MT5Client
from core.ollama_client import OllamaClient
from core.risk_manager import RiskManager
from core.session_manager import SessionManager
from core.chart_generator import ChartGenerator
from bot.discord_bot import TradingBot

# ── Logging setup ────────────────────────────────────────────────────────────
os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.FileHandler(LOG_FILE, encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ],
)
logger = logging.getLogger(__name__)


class TradingEngine:
    def __init__(self):
        self.mt5 = MT5Client(MT5_LOGIN, MT5_PASSWORD, MT5_SERVER)
        self.ollama = OllamaClient()
        self.risk = RiskManager()
        self.session_mgr = SessionManager()
        self.chart_gen = ChartGenerator()
        self.start_time = datetime.now(timezone.utc)
        self._running = True

        # shared state passed to Discord bot commands
        self.state = {
            "mt5": self.mt5,
            "ollama": self.ollama,
            "session_mgr": self.session_mgr,
            "risk_mgr": self.risk,
            "notifier": None,  # filled after bot.setup_hook
            "start_time": self.start_time,
        }

        self.discord = TradingBot(self.state)

    async def startup(self) -> bool:
        logger.info("=== Trading Bot Starting ===")

        # 1. Connect MT5
        if not self.mt5.connect():
            logger.error("Failed to connect to MT5 — aborting")
            return False
        logger.info("MT5 connected")

        # 2. Health check Ollama
        if not self.ollama.health_check():
            logger.error("Ollama not reachable at %s", self.ollama.host)
            return False
        logger.info("Ollama OK")

        # 3. Load/reset session
        account = self.mt5.get_account_info()
        balance = account.get("balance", 0)
        session = self.session_mgr.load_or_reset(balance)
        self.ollama.sync_token_usage(session.get("token_usage", {}))
        logger.info("Session loaded: date=%s balance=%.2f", session.get("date"), balance)

        return True

    async def _notify_startup(self):
        await asyncio.sleep(2)  # wait for Discord ready
        notifier = self.state.get("notifier")
        if notifier is None:
            return
        account = self.mt5.get_account_info()
        await notifier.send_startup(
            balance=account.get("balance", 0),
            symbols=SYMBOLS,
            model=OLLAMA_MODEL,
        )
        # startup test: analyze without placing
        await self._run_analysis(dry_run=True)

    async def _run_analysis(self, dry_run: bool = False):
        notifier = self.state.get("notifier")
        account = self.mt5.get_account_info()
        if not account:
            logger.warning("Cannot get account info — skipping cycle")
            return

        session = self.session_mgr.get()

        # check if should stop
        if not dry_run:
            stop, reason = self.risk.should_stop_trading(session, account)
            if stop or session.get("paused"):
                logger.info("Trading halted: %s", reason or "paused")
                return

        for symbol in SYMBOLS:
            await self._analyze_symbol(symbol, account, session, dry_run, notifier)

    async def _analyze_symbol(self, symbol: str, account: dict, session: dict,
                               dry_run: bool, notifier):
        logger.info("Analyzing %s (dry_run=%s)", symbol, dry_run)

        indicators = self.mt5.get_indicators(symbol)
        if not indicators:
            logger.warning("No indicators for %s", symbol)
            return

        open_positions = self.mt5.get_open_positions()
        session["open_positions_summary"] = (
            str([f"{p['type']} {p['symbol']} lot={p['lot']}" for p in open_positions])
            if open_positions else "None"
        )

        decision = self.ollama.analyze(symbol, indicators, account, session)
        if decision is None:
            logger.warning("Ollama returned no decision for %s", symbol)
            return

        # update token usage
        self.session_mgr.update_token_usage(self.ollama.get_token_usage())

        action = decision.get("action", "HOLD")
        logger.info("%s decision: action=%s confidence=%.2f",
                    symbol, action, decision.get("confidence", 0))

        # update daily limits from AI (clamped by risk manager)
        ai_loss_limit = decision.get("daily_loss_limit", 0)
        ai_profit_target = decision.get("daily_profit_target", 0)
        balance = account.get("balance", 0)
        if ai_loss_limit > 0:
            clamped = self.risk.clamp_daily_loss_limit(ai_loss_limit, balance)
            self.session_mgr.update_daily_limits(clamped, ai_profit_target)
            session = self.session_mgr.get()

        if action == "HOLD":
            logger.info("%s → HOLD", symbol)
            return

        # check if AI says to stop
        if decision.get("should_stop_trading") and not dry_run:
            stop_reason = decision.get("stop_reason", "AI recommended stop")
            logger.info("AI recommends stop: %s", stop_reason)
            if notifier:
                await notifier.send_stop_trading(
                    stop_reason,
                    session.get("pnl_today", 0),
                    session.get("daily_profit_target", 0),
                )
            return

        if dry_run:
            logger.info("DRY RUN — would %s %s @ %s",
                        action, symbol, decision.get("entry_price"))
            if notifier:
                await notifier.send_text(
                    f"🧪 Startup test: {action} {symbol} @ {decision.get('entry_price')} "
                    f"(confidence={int(decision.get('confidence', 0) * 100)}%)"
                )
            return

        # validate with risk manager
        ok, reason = self.risk.validate_order(decision, session, open_positions, account)
        if not ok:
            logger.info("Order blocked by risk manager: %s", reason)
            return

        # place order
        ticket = self.mt5.place_order(
            symbol=symbol,
            action=action,
            lot=decision.get("lot_size", 0.01),
            sl=decision.get("stop_loss", 0),
            tp=decision.get("take_profit", 0),
        )

        if ticket is None:
            if notifier:
                await notifier.send_error(f"Failed to place order: {action} {symbol}")
            return

        # record in session
        self.session_mgr.record_trade_open(
            ticket=ticket,
            symbol=symbol,
            action=action,
            lot=decision.get("lot_size", 0.01),
            entry=decision.get("entry_price", 0),
            sl=decision.get("stop_loss", 0),
            tp=decision.get("take_profit", 0),
            reason_th=decision.get("reason_th", ""),
        )

        # generate chart
        df = self.mt5.get_ohlcv(symbol, "M15", 100)
        chart_bytes = self.chart_gen.generate(
            df=df,
            symbol=symbol,
            action=action,
            entry_price=decision.get("entry_price"),
            sl=decision.get("stop_loss"),
            tp=decision.get("take_profit"),
        )

        # notify Discord
        if notifier:
            await notifier.send_trade_open(
                symbol=symbol,
                action=action,
                entry=decision.get("entry_price", 0),
                sl=decision.get("stop_loss", 0),
                tp=decision.get("take_profit", 0),
                lot=decision.get("lot_size", 0.01),
                confidence=decision.get("confidence", 0),
                reason_th=decision.get("reason_th", ""),
                balance=account.get("balance", 0),
                chart_bytes=chart_bytes,
            )

        logger.info("Order placed: %s %s ticket=%s", action, symbol, ticket)

    async def _polling_loop(self):
        logger.info("Polling loop started (interval=%ds)", POLL_INTERVAL)
        while self._running:
            try:
                await self._run_analysis(dry_run=False)
            except Exception as e:
                logger.error("Polling loop error: %s", e)
                notifier = self.state.get("notifier")
                if notifier:
                    await notifier.send_error(str(e))
            await asyncio.sleep(POLL_INTERVAL)

    async def run(self):
        ok = await self.startup()
        if not ok:
            logger.error("Startup failed — exiting")
            return

        # run discord bot + polling loop concurrently
        async with self.discord:
            self.discord.loop = asyncio.get_event_loop()
            discord_task = asyncio.create_task(
                self.discord.start(DISCORD_TOKEN)
            )
            # wait for discord ready then send startup notification
            await self.discord.wait_until_ready()
            await self._notify_startup()

            poll_task = asyncio.create_task(self._polling_loop())

            try:
                await asyncio.gather(discord_task, poll_task)
            except (KeyboardInterrupt, SystemExit):
                logger.info("Shutting down...")
                self._running = False
                poll_task.cancel()
                await self.discord.close()
            finally:
                self.mt5.disconnect()


if __name__ == "__main__":
    engine = TradingEngine()
    try:
        asyncio.run(engine.run())
    except KeyboardInterrupt:
        logger.info("Bot stopped by user")
