import io
import logging
from datetime import datetime, timezone, timedelta
from typing import Optional

import discord

from config import DISCORD_CHANNEL_ID

logger = logging.getLogger(__name__)
TZ_OFFSET = timedelta(hours=7)


def _now_bkk() -> str:
    return (datetime.now(timezone.utc) + TZ_OFFSET).strftime("%d/%m/%Y %H:%M")


class Notifier:
    def __init__(self, bot: discord.Client):
        self.bot = bot
        self.channel_id = DISCORD_CHANNEL_ID
        self._channel: Optional[discord.TextChannel] = None

    async def _get_channel(self) -> Optional[discord.TextChannel]:
        if self._channel is None:
            self._channel = self.bot.get_channel(self.channel_id)
        return self._channel

    async def _send(self, content: str = "", embed: Optional[discord.Embed] = None,
                    file: Optional[discord.File] = None):
        ch = await self._get_channel()
        if ch is None:
            logger.error("Discord channel %s not found", self.channel_id)
            return
        try:
            kwargs = {}
            if content:
                kwargs["content"] = content
            if embed:
                kwargs["embed"] = embed
            if file:
                kwargs["file"] = file
            await ch.send(**kwargs)
        except Exception as e:
            logger.error("Discord send error: %s", e)

    async def send_startup(self, balance: float, symbols: list, model: str):
        embed = discord.Embed(color=0x00e676)
        embed.title = "🚀 Trading Bot Online"
        embed.add_field(name="💰 Balance", value=f"${balance:,.2f}", inline=True)
        embed.add_field(name="📊 Symbols", value=", ".join(symbols), inline=True)
        embed.add_field(name="🤖 Model", value=model, inline=True)
        embed.add_field(name="⏰ Started", value=_now_bkk(), inline=True)
        embed.set_footer(text="🧪 Running startup analysis...")
        await self._send(embed=embed)

    async def send_trade_open(self, symbol: str, action: str, entry: float,
                              sl: float, tp: float, lot: float, confidence: float,
                              reason_th: str, balance: float,
                              chart_bytes: Optional[bytes] = None):
        color = 0x26a69a if action == "BUY" else 0xef5350
        icon = "🟢" if action == "BUY" else "🔴"
        sl_diff = abs(entry - sl)
        tp_diff = abs(tp - entry)

        embed = discord.Embed(color=color)
        embed.title = f"{icon} {action} {symbol}"
        embed.add_field(name="📍 Entry", value=f"{entry:,.5f}", inline=True)
        embed.add_field(name="🛑 SL", value=f"{sl:,.5f}  (-${sl_diff * lot * 100:.2f})", inline=True)
        embed.add_field(name="🎯 TP", value=f"{tp:,.5f}  (+${tp_diff * lot * 100:.2f})", inline=True)
        embed.add_field(name="📦 Lot", value=str(lot), inline=True)
        embed.add_field(name="🎯 Confidence", value=f"{int(confidence * 100)}%", inline=True)
        embed.add_field(name="💰 Balance", value=f"${balance:,.2f}", inline=True)
        embed.add_field(name="🧠 เหตุผล", value=reason_th or "—", inline=False)
        embed.timestamp = datetime.now(timezone.utc)

        file = None
        if chart_bytes:
            file = discord.File(io.BytesIO(chart_bytes), filename="chart.png")
            embed.set_image(url="attachment://chart.png")

        await self._send(embed=embed, file=file)

    async def send_trade_close(self, symbol: str, action: str, entry: float,
                               exit_price: float, pnl: float, duration_min: int,
                               pnl_today: float):
        color = 0x26a69a if pnl >= 0 else 0xef5350
        icon = "✅" if pnl >= 0 else "❌"

        embed = discord.Embed(color=color)
        embed.title = f"🔴 CLOSED {symbol} {action}"
        embed.add_field(name=f"💵 P&L", value=f"{'+' if pnl >= 0 else ''}{pnl:.2f} {icon}", inline=True)
        embed.add_field(name="📍 Entry", value=f"{entry:,.5f}", inline=True)
        embed.add_field(name="📍 Exit", value=f"{exit_price:,.5f}", inline=True)
        embed.add_field(name="⏱ Duration", value=f"{duration_min} min", inline=True)
        embed.add_field(name="📊 Today P&L", value=f"{'+' if pnl_today >= 0 else ''}{pnl_today:.2f}", inline=True)
        embed.timestamp = datetime.now(timezone.utc)
        await self._send(embed=embed)

    async def send_stop_trading(self, reason: str, pnl_today: float, target: float):
        embed = discord.Embed(color=0xff9800)
        embed.title = "⛔ หยุดเทรดวันนี้แล้ว"
        embed.add_field(name="📊 สาเหตุ", value=reason, inline=False)
        embed.add_field(name="💰 P&L วันนี้", value=f"{'+' if pnl_today >= 0 else ''}{pnl_today:.2f} USD", inline=True)
        embed.add_field(name="🎯 Target", value=f"{target:.2f} USD", inline=True)
        embed.add_field(name="✅ กลับมา", value="พรุ่งนี้ 00:00 GMT+7", inline=True)
        embed.timestamp = datetime.now(timezone.utc)
        await self._send(embed=embed)

    async def send_error(self, error_msg: str):
        embed = discord.Embed(color=0xf44336, title="⚠️ Bot Error")
        embed.description = f"```{error_msg[:1000]}```"
        embed.timestamp = datetime.now(timezone.utc)
        await self._send(embed=embed)

    async def send_text(self, text: str):
        await self._send(content=text)
