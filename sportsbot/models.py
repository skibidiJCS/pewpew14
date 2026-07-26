from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


class EventKind(StrEnum):
    GAME_START = "game_start"
    GOAL = "goal"
    PERIOD_END = "period_end"
    OVERTIME = "overtime"
    SHOOTOUT = "shootout"
    FINAL = "final"


@dataclass(frozen=True, slots=True)
class Team:
    id: str
    name: str
    abbreviation: str


@dataclass(frozen=True, slots=True)
class Game:
    sport: str
    id: str
    away: Team
    home: Team
    start_time: datetime
    status: str

    @property
    def label(self) -> str:
        return f"{self.away.abbreviation} at {self.home.abbreviation}"


@dataclass(frozen=True, slots=True)
class SportsEvent:
    id: str
    game: Game
    kind: EventKind
    title: str
    description: str
    link: str | None = None


@dataclass(frozen=True, slots=True)
class GameSnapshot:
    game: Game
    events: tuple[SportsEvent, ...]
    is_final: bool


@dataclass(frozen=True, slots=True)
class Subscription:
    sport: str
    game_id: str
    guild_id: int
    channel_id: int
    user_id: int
    game_label: str
    start_time: datetime

