from __future__ import annotations

from abc import ABC, abstractmethod

from sportsbot.models import Game, GameSnapshot


class SportsApi(ABC):
    sport: str

    async def start(self) -> None:
        """Allocate network resources if needed."""

    async def close(self) -> None:
        """Release network resources if needed."""

    @abstractmethod
    async def list_watchable_games(self) -> list[Game]:
        """Return live and upcoming games that users may watch."""

    @abstractmethod
    async def get_snapshot(self, game_id: str) -> GameSnapshot:
        """Return the current normalized state and important events."""

