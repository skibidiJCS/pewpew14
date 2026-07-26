from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import aiohttp

from sportsbot.models import (
    EventKind,
    Game,
    GameSnapshot,
    SportsEvent,
    Team,
)
from sportsbot.sports.base import SportsApi


class NhlApiError(RuntimeError):
    pass


class NhlApi(SportsApi):
    sport = "nhl"
    BASE_URL = "https://api-web.nhle.com/v1"
    WATCHABLE_STATES = {"FUT", "PRE", "LIVE", "CRIT"}
    LIVE_STATES = {"LIVE", "CRIT", "OFF", "FINAL"}
    FINAL_STATES = {"OFF", "FINAL"}

    def __init__(
        self,
        request_timeout_seconds: float = 10,
        session: aiohttp.ClientSession | None = None,
    ) -> None:
        self._timeout = aiohttp.ClientTimeout(total=request_timeout_seconds)
        self._session = session
        self._owns_session = session is None

    async def start(self) -> None:
        if self._session is None:
            self._session = aiohttp.ClientSession(
                timeout=self._timeout,
                headers={"User-Agent": "DiscordSportsBot/1.0"},
            )

    async def close(self) -> None:
        if self._owns_session and self._session is not None:
            await self._session.close()
            self._session = None

    async def _get_json(self, path: str) -> dict[str, Any]:
        if self._session is None:
            await self.start()
        assert self._session is not None
        try:
            async with self._session.get(f"{self.BASE_URL}{path}") as response:
                response.raise_for_status()
                return await response.json()
        except (aiohttp.ClientError, TimeoutError, ValueError) as exc:
            raise NhlApiError(f"NHL API request failed: {exc}") from exc

    async def list_watchable_games(self) -> list[Game]:
        payload = await self._get_json("/score/now")
        games = [
            self._parse_game(item)
            for item in payload.get("games", [])
            if item.get("gameState") in self.WATCHABLE_STATES
            and item.get("gameScheduleState", "OK") == "OK"
        ]
        return sorted(games, key=lambda game: game.start_time)[:25]

    async def get_snapshot(self, game_id: str) -> GameSnapshot:
        payload = await self._get_json(f"/gamecenter/{game_id}/play-by-play")
        game = self._parse_game(payload)
        events: list[SportsEvent] = []

        if game.status in self.LIVE_STATES:
            events.append(
                SportsEvent(
                    id="state:game-start",
                    game=game,
                    kind=EventKind.GAME_START,
                    title="🏒 Game started",
                    description=f"{game.away.abbreviation} 0 — 0 "
                    f"{game.home.abbreviation}",
                )
            )

        players = {
            str(player.get("playerId")): self._player_name(player)
            for player in payload.get("rosterSpots", [])
        }
        team_abbreviations = {
            str(payload.get("awayTeam", {}).get("id")): game.away.abbreviation,
            str(payload.get("homeTeam", {}).get("id")): game.home.abbreviation,
        }
        away_score = 0
        home_score = 0
        plays = sorted(
            payload.get("plays", []),
            key=lambda play: int(play.get("sortOrder", 0)),
        )

        for play in plays:
            event_id = play.get("eventId")
            if event_id is None:
                continue
            event_type = play.get("typeDescKey")
            period = play.get("periodDescriptor", {})
            period_type = str(period.get("periodType", "REG"))
            period_number = int(period.get("number", 0))
            details = play.get("details") or {}

            if event_type == "goal":
                away_score = int(details.get("awayScore", away_score))
                home_score = int(details.get("homeScore", home_score))
                team = team_abbreviations.get(
                    str(details.get("eventOwnerTeamId")), "NHL"
                )
                scorer = players.get(
                    str(details.get("scoringPlayerId")), "Unknown scorer"
                )
                if period_type == "SO":
                    title = f"🎯 Shootout goal — {team}"
                    description = scorer
                else:
                    title = f"🚨 Goal — {team}"
                    description = (
                        f"{scorer} · {self._period_label(period_type, period_number)} "
                        f"{play.get('timeInPeriod', '')}\n"
                        f"{game.away.abbreviation} {away_score} — {home_score} "
                        f"{game.home.abbreviation}"
                    )
                events.append(
                    SportsEvent(
                        id=f"play:{event_id}:goal",
                        game=game,
                        kind=EventKind.GOAL,
                        title=title,
                        description=description,
                        link=details.get("highlightClipSharingUrl"),
                    )
                )
            elif event_type == "period-end":
                events.append(
                    SportsEvent(
                        id=f"play:{event_id}:period-end",
                        game=game,
                        kind=EventKind.PERIOD_END,
                        title=f"⏱️ {self._period_end_label(period_type, period_number)}",
                        description=(
                            f"{game.away.abbreviation} {away_score} — {home_score} "
                            f"{game.home.abbreviation}"
                        ),
                    )
                )
            elif event_type == "period-start" and period_type == "OT":
                events.append(
                    SportsEvent(
                        id=f"play:{event_id}:overtime-start",
                        game=game,
                        kind=EventKind.OVERTIME,
                        title="⏳ Overtime started",
                        description=(
                            f"{game.away.abbreviation} {away_score} — {home_score} "
                            f"{game.home.abbreviation}"
                        ),
                    )
                )
            elif event_type == "period-start" and period_type == "SO":
                events.append(
                    SportsEvent(
                        id=f"play:{event_id}:shootout-start",
                        game=game,
                        kind=EventKind.SHOOTOUT,
                        title="🎯 Shootout started",
                        description=(
                            f"{game.away.abbreviation} {away_score} — {home_score} "
                            f"{game.home.abbreviation}"
                        ),
                    )
                )

        is_final = game.status in self.FINAL_STATES
        if is_final:
            final_away = int(payload.get("awayTeam", {}).get("score", away_score))
            final_home = int(payload.get("homeTeam", {}).get("score", home_score))
            ending = payload.get("gameOutcome", {}).get("lastPeriodType")
            suffix = f" ({ending})" if ending in {"OT", "SO"} else ""
            events.append(
                SportsEvent(
                    id="state:final",
                    game=game,
                    kind=EventKind.FINAL,
                    title=f"🏁 Final{suffix}",
                    description=(
                        f"{game.away.abbreviation} {final_away} — {final_home} "
                        f"{game.home.abbreviation}"
                    ),
                )
            )

        return GameSnapshot(game=game, events=tuple(events), is_final=is_final)

    def _parse_game(self, payload: dict[str, Any]) -> Game:
        return Game(
            sport=self.sport,
            id=str(payload["id"]),
            away=self._parse_team(payload["awayTeam"]),
            home=self._parse_team(payload["homeTeam"]),
            start_time=self._parse_datetime(payload["startTimeUTC"]),
            status=str(payload.get("gameState", "FUT")),
        )

    @staticmethod
    def _parse_team(payload: dict[str, Any]) -> Team:
        name_data = payload.get("name") or payload.get("commonName") or {}
        name = name_data.get("default") or payload.get("abbrev") or "Unknown"
        return Team(
            id=str(payload.get("id", "")),
            name=str(name),
            abbreviation=str(payload.get("abbrev", "NHL")),
        )

    @staticmethod
    def _parse_datetime(value: str) -> datetime:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed.astimezone(timezone.utc)

    @staticmethod
    def _player_name(player: dict[str, Any]) -> str:
        first = (player.get("firstName") or {}).get("default", "")
        last = (player.get("lastName") or {}).get("default", "")
        return f"{first} {last}".strip() or "Unknown scorer"

    @staticmethod
    def _period_label(period_type: str, number: int) -> str:
        if period_type == "OT":
            return "OT"
        if period_type == "SO":
            return "Shootout"
        return f"P{number}"

    @staticmethod
    def _period_end_label(period_type: str, number: int) -> str:
        if period_type == "OT":
            return "End of overtime"
        if period_type == "SO":
            return "End of shootout"
        return f"End of period {number}"

