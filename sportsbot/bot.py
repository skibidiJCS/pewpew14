from __future__ import annotations

import asyncio
import logging

import discord
from discord.ext import commands

from sportsbot.commands import SportsCommands
from sportsbot.config import Config
from sportsbot.database import Database
from sportsbot.monitoring import MonitorManager
from sportsbot.notifications import DiscordNotifier
from sportsbot.services import SubscriptionService
from sportsbot.sports.nhl import NhlApi

logger = logging.getLogger(__name__)


class SportsBot(commands.Bot):
    def __init__(self, config: Config) -> None:
        super().__init__(
            command_prefix=commands.when_mentioned,
            intents=discord.Intents.default(),
        )
        self.config = config
        self.database = Database(config.database_path)
        self.nhl_api = NhlApi(config.request_timeout_seconds)
        self.notifier = DiscordNotifier(self, self.database)
        self.monitors = MonitorManager(
            database=self.database,
            apis={"nhl": self.nhl_api},
            notifier=self.notifier,
            poll_interval_seconds=config.poll_interval_seconds,
            future_poll_interval_seconds=config.future_poll_interval_seconds,
        )
        self.subscriptions = SubscriptionService(
            self.database,
            self.monitors,
            {"nhl": self.nhl_api},
        )
        self._restored = False

    async def setup_hook(self) -> None:
        await self.database.connect()
        await self.nhl_api.start()
        await self.add_cog(SportsCommands(self.subscriptions))

        if self.config.discord_guild_id is not None:
            guild = discord.Object(id=self.config.discord_guild_id)
            self.tree.copy_global_to(guild=guild)
            await self.tree.sync(guild=guild)
            logger.info("Synced commands to test server %s", guild.id)
        else:
            await self.tree.sync()
            logger.info("Synced global commands")

    async def on_ready(self) -> None:
        if not self._restored:
            await self.monitors.restore()
            self._restored = True
        logger.info("Logged in as %s", self.user)

    async def close(self) -> None:
        await self.monitors.stop_all()
        await self.nhl_api.close()
        await self.database.close()
        await super().close()


async def _main() -> None:
    config = Config.from_env()
    bot = SportsBot(config)
    async with bot:
        await bot.start(config.discord_token)


def run() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    try:
        asyncio.run(_main())
    except KeyboardInterrupt:
        pass
