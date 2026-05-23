import logging

import discord
from discord.ext import commands

from bot.notifier import Notifier
from bot.commands import register_commands

logger = logging.getLogger(__name__)


class TradingBot(commands.Bot):
    def __init__(self, state: dict):
        intents = discord.Intents.default()
        intents.message_content = True
        super().__init__(command_prefix="!", intents=intents)
        self.state = state
        self.notifier: Notifier = None

    async def setup_hook(self):
        self.notifier = Notifier(self)
        self.state["notifier"] = self.notifier
        register_commands(self.tree, self.state)
        await self.tree.sync()
        logger.info("Discord slash commands synced")

    async def on_ready(self):
        logger.info("Discord bot ready: %s (id=%s)", self.user, self.user.id)
