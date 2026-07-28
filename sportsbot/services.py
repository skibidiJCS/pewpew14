from __future__ import annotations

from collections.abc import Mapping

from sportsbot.database import Database
from sportsbot.models import Game, Subscription
from sportsbot.monitoring import MonitorManager
from sportsbot.sports.base import SportsApi


class SubscriptionService:
    def __init__(
        self,
        database: Database,
        monitors: MonitorManager,
        apis: Mapping[str, SportsApi],
    ) -> None:
        self.database = database
        self.monitors = monitors
        self.apis = dict(apis)

    async def watchable_games(self, sport: str) -> list[Game]:
        return await self.apis[sport].list_watchable_games()

    async def subscribe(
        self,
        game: Game,
        guild_id: int,
        channel_id: int,
        user_id: int,
    ) -> bool:
        return await self.monitors.subscribe(
            game, guild_id, channel_id, user_id
        )

    async def unsubscribe(
        self,
        sport: str,
        game_id: str,
        channel_id: int,
        user_id: int,
    ) -> bool:
        return await self.monitors.unsubscribe(
            sport, game_id, channel_id, user_id
        )

    async def user_subscriptions(
        self, channel_id: int, user_id: int
    ) -> list[Subscription]:
        return await self.database.user_subscriptions(channel_id, user_id)
