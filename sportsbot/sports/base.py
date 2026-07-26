from __future__ import annotations

from abc import ABC, abstractmethod

from sportsbot.models import Game, GameSnapshot


class SportsApi(ABC):
    sport: str

    async def start(self) -> None:
        pass

    async def close(self) -> None:
        pass

    @abstractmethod
    async def list_watchable_games(self) -> list[Game]:
        pass

    @abstractmethod
    async def get_snapshot(self, game_id: str) -> GameSnapshot:
        pass
