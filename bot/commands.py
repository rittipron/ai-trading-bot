import logging
from datetime import datetime, timezone, timedelta

import discord
from discord import app_commands

logger = logging.getLogger(__name__)
TZ_OFFSET = timedelta(hours=7)


def register_commands(tree: app_commands.CommandTree, state: dict):
    """
    state keys: mt5, ollama, session_mgr, risk_mgr, notifier, start_time, paused_flag
    All commands read/write via these shared references.
    """
    mt5 = state["mt5"]
    ollama = state["ollama"]
    session_mgr = state["session_mgr"]
    notifier = state["notifier"]

    @tree.command(name="status", description="สถานะบอท P&L วันนี้")
    async def cmd_status(interaction: discord.Interaction):
        await interaction.response.defer()
        sess = session_mgr.get()
        uptime_sec = (datetime.now(timezone.utc) - state["start_time"]).seconds
        h, rem = divmod(uptime_sec, 3600)
        m = rem // 60
        embed = discord.Embed(color=0x29b6f6, title="📊 Bot Status")
        embed.add_field(name="⏱ Uptime", value=f"{h}h {m}m", inline=True)
        embed.add_field(name="💰 P&L Today", value=f"{'+' if sess['pnl_today'] >= 0 else ''}{sess['pnl_today']:.2f} USD", inline=True)
        embed.add_field(name="📈 Trades Today", value=str(sess["trades_today"]), inline=True)
        embed.add_field(name="⏸ Paused", value="Yes" if sess.get("paused") else "No", inline=True)
        embed.add_field(name="📅 Date", value=sess.get("date", "—"), inline=True)
        await interaction.followup.send(embed=embed)

    @tree.command(name="balance", description="ยอด balance, equity, margin")
    async def cmd_balance(interaction: discord.Interaction):
        await interaction.response.defer()
        info = mt5.get_account_info()
        if not info:
            await interaction.followup.send("❌ ไม่สามารถดึงข้อมูล MT5 ได้")
            return
        embed = discord.Embed(color=0x66bb6a, title="💰 Account Info")
        embed.add_field(name="Balance", value=f"${info['balance']:,.2f}", inline=True)
        embed.add_field(name="Equity", value=f"${info['equity']:,.2f}", inline=True)
        embed.add_field(name="Margin", value=f"${info['margin']:,.2f}", inline=True)
        embed.add_field(name="Free Margin", value=f"${info['free_margin']:,.2f}", inline=True)
        embed.add_field(name="Profit", value=f"${info['profit']:+,.2f}", inline=True)
        embed.add_field(name="Leverage", value=f"1:{info['leverage']}", inline=True)
        await interaction.followup.send(embed=embed)

    @tree.command(name="positions", description="Open positions ทั้งหมด")
    async def cmd_positions(interaction: discord.Interaction):
        await interaction.response.defer()
        positions = mt5.get_open_positions()
        if not positions:
            await interaction.followup.send("📭 ไม่มี open positions ในขณะนี้")
            return
        embed = discord.Embed(color=0xffa726, title=f"📋 Open Positions ({len(positions)})")
        for p in positions:
            embed.add_field(
                name=f"{p['type']} {p['symbol']} #{p['ticket']}",
                value=f"Lot: {p['lot']} | Entry: {p['open_price']:,.5f} | P&L: {p['profit']:+.2f}",
                inline=False,
            )
        await interaction.followup.send(embed=embed)

    @tree.command(name="close", description="ปิด position ตาม ticket")
    @app_commands.describe(ticket="Ticket number")
    async def cmd_close(interaction: discord.Interaction, ticket: int):
        await interaction.response.defer()
        ok = mt5.close_position(ticket)
        if ok:
            await interaction.followup.send(f"✅ ปิด position #{ticket} เรียบร้อย")
        else:
            await interaction.followup.send(f"❌ ปิด position #{ticket} ไม่สำเร็จ")

    @tree.command(name="closeall", description="ปิดทุก position")
    async def cmd_closeall(interaction: discord.Interaction):
        await interaction.response.defer()
        # simple confirmation via follow-up
        count = mt5.close_all_positions()
        await interaction.followup.send(f"✅ ปิด {count} position เรียบร้อย")

    @tree.command(name="tokens", description="Ollama token usage วันนี้")
    async def cmd_tokens(interaction: discord.Interaction):
        await interaction.response.defer()
        usage = ollama.get_token_usage()
        embed = discord.Embed(color=0xab47bc, title="🤖 Token Usage Today")
        embed.add_field(name="Prompt Tokens", value=f"{usage['prompt_tokens']:,}", inline=True)
        embed.add_field(name="Completion Tokens", value=f"{usage['completion_tokens']:,}", inline=True)
        embed.add_field(name="Total", value=f"{usage['total']:,}", inline=True)
        await interaction.followup.send(embed=embed)

    @tree.command(name="pause", description="หยุดเปิดไม้ใหม่ชั่วคราว")
    async def cmd_pause(interaction: discord.Interaction):
        session_mgr.set_paused(True)
        await interaction.response.send_message("⏸ Bot paused — จะไม่เปิดไม้ใหม่จนกว่าจะ /resume")

    @tree.command(name="resume", description="เปิด bot ต่อ")
    async def cmd_resume(interaction: discord.Interaction):
        session_mgr.set_paused(False)
        await interaction.response.send_message("▶️ Bot resumed — กลับมาเทรดปกติ")

    @tree.command(name="chat", description="คุยกับ Ollama โดยตรง")
    @app_commands.describe(message="ข้อความที่ต้องการถาม")
    async def cmd_chat(interaction: discord.Interaction, message: str):
        await interaction.response.defer()
        reply = ollama.chat(message)
        # truncate if too long for Discord
        if len(reply) > 1900:
            reply = reply[:1900] + "…"
        await interaction.followup.send(f"🤖 {reply}")

    @tree.command(name="limit", description="แสดง daily loss limit และ profit target")
    async def cmd_limit(interaction: discord.Interaction):
        await interaction.response.defer()
        sess = session_mgr.get()
        embed = discord.Embed(color=0xef5350, title="⚠️ Daily Limits")
        embed.add_field(name="🛑 Loss Limit", value=f"${sess.get('daily_loss_limit', 0):.2f}", inline=True)
        embed.add_field(name="🎯 Profit Target", value=f"${sess.get('daily_profit_target', 0):.2f}", inline=True)
        embed.add_field(name="💰 P&L Today", value=f"${sess.get('pnl_today', 0):+.2f}", inline=True)
        await interaction.followup.send(embed=embed)
