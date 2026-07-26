from __future__ import annotations

import logging

import discord

from sportsbot.database import Database
from sportsbot.models import EventKind, SportsEvent

logger = logging.getLogger(__name__)

EVENT_COLOURS = {
    EventKind.GAME_START: 0x3498DB,
    EventKind.GOAL: 0xE74C3C,
    EventKind.PERIOD_END: 0x95A5A6,
    EventKind.OVERTIME: 0xF39C12,
    EventKind.SHOOTOUT: 0x9B59B6,
    EventKind.FINAL: 0x2ECC71,
}


class DiscordNotifier:
    def __init__(self, bot: discord.Client, database: Database) -> None:
        self.bot = bot
        self.database = database

    async def publish(self, event: SportsEvent) -> None:
        channel_ids = await self.database.channel_ids(
            event.game.sport, event.game.id
        )
        embed = discord.Embed(
            title=event.title,
            description=event.description,
            colour=EVENT_COLOURS[event.kind],
            url=event.link,
        )
        embed.set_footer(text=event.game.label)

        for channel_id in channel_ids:
            try:
                channel = self.bot.get_channel(channel_id)
                if channel is None:
                    channel = await self.bot.fetch_channel(channel_id)
                if not hasattr(channel, "send"):
                    raise TypeError("Subscription destination cannot receive messages")
                await channel.send(embed=embed)
            except (discord.NotFound, discord.Forbidden, TypeError):
                logger.warning(
                    "Removing unavailable subscription channel %s", channel_id
                )
                await self.database.remove_channel(channel_id)
            except discord.HTTPException:
                logger.exception(
                    "Could not send event %s to channel %s", event.id, channel_id
                )

