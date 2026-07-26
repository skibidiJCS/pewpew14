from __future__ import annotations

from datetime import timezone

import discord
from discord import app_commands
from discord.ext import commands

from sportsbot.database import Database
from sportsbot.models import Game, Subscription
from sportsbot.monitoring import GameAlreadyFinished, MonitorManager
from sportsbot.sports.base import SportsApi


class WatchGameSelect(discord.ui.Select):
    def __init__(
        self,
        games: list[Game],
        manager: MonitorManager,
        invoking_user_id: int,
    ) -> None:
        self.games = {game.id: game for game in games}
        self.manager = manager
        self.invoking_user_id = invoking_user_id
        options = [
            discord.SelectOption(
                label=game.label,
                value=game.id,
                description=game.start_time.astimezone(timezone.utc).strftime(
                    "%Y-%m-%d %H:%M UTC"
                ),
            )
            for game in games
        ]
        super().__init__(
            placeholder="Choose an NHL game",
            min_values=1,
            max_values=1,
            options=options,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        if interaction.user.id != self.invoking_user_id:
            await interaction.response.send_message(
                "Run `/watch` yourself to subscribe.", ephemeral=True
            )
            return
        if interaction.channel_id is None:
            await interaction.response.send_message(
                "This channel cannot receive game updates.", ephemeral=True
            )
            return

        await interaction.response.defer(ephemeral=True)
        game = self.games[self.values[0]]
        try:
            created = await self.manager.subscribe(
                game=game,
                guild_id=interaction.guild_id or 0,
                channel_id=interaction.channel_id,
                user_id=interaction.user.id,
            )
        except GameAlreadyFinished:
            await interaction.edit_original_response(
                content="That game has already ended.", view=None
            )
            return
        except Exception:
            await interaction.edit_original_response(
                content="I could not start that subscription. Please try again.",
                view=None,
            )
            raise

        message = (
            f"Watching **{game.label}** in this channel."
            if created
            else f"You are already watching **{game.label}** here."
        )
        await interaction.edit_original_response(content=message, view=None)


class WatchGameView(discord.ui.View):
    def __init__(
        self, games: list[Game], manager: MonitorManager, invoking_user_id: int
    ) -> None:
        super().__init__(timeout=120)
        self.add_item(WatchGameSelect(games, manager, invoking_user_id))


class UnwatchGameSelect(discord.ui.Select):
    def __init__(
        self,
        subscriptions: list[Subscription],
        manager: MonitorManager,
        invoking_user_id: int,
    ) -> None:
        self.subscriptions = {
            f"{item.sport}:{item.game_id}": item for item in subscriptions
        }
        self.manager = manager
        self.invoking_user_id = invoking_user_id
        options = [
            discord.SelectOption(
                label=item.game_label,
                value=f"{item.sport}:{item.game_id}",
            )
            for item in subscriptions[:25]
        ]
        super().__init__(
            placeholder="Choose a subscription to stop",
            min_values=1,
            max_values=1,
            options=options,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        if interaction.user.id != self.invoking_user_id:
            await interaction.response.send_message(
                "Run `/unwatch` yourself to unsubscribe.", ephemeral=True
            )
            return
        if interaction.channel_id is None:
            return

        item = self.subscriptions[self.values[0]]
        await self.manager.unsubscribe(
            item.sport, item.game_id, interaction.channel_id, interaction.user.id
        )
        await interaction.response.edit_message(
            content=f"Stopped watching **{item.game_label}**.", view=None
        )


class UnwatchGameView(discord.ui.View):
    def __init__(
        self,
        subscriptions: list[Subscription],
        manager: MonitorManager,
        invoking_user_id: int,
    ) -> None:
        super().__init__(timeout=120)
        self.add_item(
            UnwatchGameSelect(subscriptions, manager, invoking_user_id)
        )


class SportsCommands(commands.Cog):
    def __init__(
        self,
        manager: MonitorManager,
        database: Database,
        nhl_api: SportsApi,
    ) -> None:
        self.manager = manager
        self.database = database
        self.nhl_api = nhl_api

    @app_commands.command(
        name="watch", description="Subscribe this channel to an NHL game"
    )
    async def watch(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            games = await self.nhl_api.list_watchable_games()
        except Exception:
            await interaction.followup.send(
                "I could not load NHL games. Please try again shortly.",
                ephemeral=True,
            )
            raise

        if not games:
            await interaction.followup.send(
                "There are no live or upcoming NHL games available.",
                ephemeral=True,
            )
            return

        await interaction.followup.send(
            "Select a game:",
            view=WatchGameView(games, self.manager, interaction.user.id),
            ephemeral=True,
        )

    @app_commands.command(
        name="unwatch", description="Stop one of your subscriptions in this channel"
    )
    async def unwatch(self, interaction: discord.Interaction) -> None:
        if interaction.channel_id is None:
            await interaction.response.send_message(
                "This channel has no subscriptions.", ephemeral=True
            )
            return
        subscriptions = await self.database.user_subscriptions(
            interaction.channel_id, interaction.user.id
        )
        if not subscriptions:
            await interaction.response.send_message(
                "You have no subscriptions in this channel.", ephemeral=True
            )
            return
        await interaction.response.send_message(
            "Select a game:",
            view=UnwatchGameView(
                subscriptions, self.manager, interaction.user.id
            ),
            ephemeral=True,
        )

