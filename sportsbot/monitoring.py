from __future__ import annotations

import asyncio
import logging
from collections.abc import Mapping
from datetime import datetime, timezone
from typing import Protocol

from sportsbot.database import Database
from sportsbot.models import Game, SportsEvent
from sportsbot.sports.base import SportsApi

logger = logging.getLogger(__name__)


class Notifier(Protocol):
    async def publish(self, event: SportsEvent) -> None: ...


class GameAlreadyFinished(RuntimeError):
    pass


class UnknownSport(RuntimeError):
    pass


class MonitorManager:
    def __init__(
        self,
        database: Database,
        apis: Mapping[str, SportsApi],
        notifier: Notifier,
        poll_interval_seconds: float = 15,
        future_poll_interval_seconds: float = 60,
    ) -> None:
        self.database = database
        self.apis = dict(apis)
        self.notifier = notifier
        self.poll_interval = poll_interval_seconds
        self.future_poll_interval = future_poll_interval_seconds
        self._tasks: dict[tuple[str, str], asyncio.Task[None]] = {}
        self._tasks_lock = asyncio.Lock()
        self._subscription_locks: dict[tuple[str, str], asyncio.Lock] = {}

    @property
    def running_games(self) -> set[tuple[str, str]]:
        return {key for key, task in self._tasks.items() if not task.done()}

    async def subscribe(
        self, game: Game, guild_id: int, channel_id: int, user_id: int
    ) -> bool:
        api = self._api(game.sport)
        key = (game.sport, game.id)
        lock = self._subscription_locks.setdefault(key, asyncio.Lock())
        async with lock:
            if await self.database.count_subscriptions(*key) == 0:
                snapshot = await api.get_snapshot(game.id)
                if snapshot.is_final:
                    raise GameAlreadyFinished("This game has already ended.")
                await self.database.seed_events(
                    game.sport,
                    game.id,
                    (event.id for event in snapshot.events),
                )
            created = await self.database.add_subscription(
                game, guild_id, channel_id, user_id
            )
            await self.ensure_monitor(*key)
            return created

    async def unsubscribe(
        self, sport: str, game_id: str, channel_id: int, user_id: int
    ) -> bool:
        removed = await self.database.remove_subscription(
            sport, game_id, channel_id, user_id
        )
        if await self.database.count_subscriptions(sport, game_id) == 0:
            await self.stop_monitor(sport, game_id)
        return removed

    async def restore(self) -> None:
        for sport, game_id in await self.database.active_games():
            if sport in self.apis:
                await self.ensure_monitor(sport, game_id)
            else:
                logger.error("No API configured for stored sport %s", sport)

    async def ensure_monitor(self, sport: str, game_id: str) -> None:
        self._api(sport)
        key = (sport, game_id)
        async with self._tasks_lock:
            current = self._tasks.get(key)
            if current is not None and not current.done():
                return
            task = asyncio.create_task(
                self._monitor(sport, game_id),
                name=f"monitor:{sport}:{game_id}",
            )
            self._tasks[key] = task
            task.add_done_callback(
                lambda completed, task_key=key: self._task_finished(
                    task_key, completed
                )
            )

    async def stop_monitor(self, sport: str, game_id: str) -> None:
        key = (sport, game_id)
        async with self._tasks_lock:
            task = self._tasks.get(key)
            if task is not None and not task.done():
                task.cancel()
        if task is not None:
            await asyncio.gather(task, return_exceptions=True)

    async def stop_all(self) -> None:
        async with self._tasks_lock:
            tasks = [task for task in self._tasks.values() if not task.done()]
            for task in tasks:
                task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

    async def _monitor(self, sport: str, game_id: str) -> None:
        api = self._api(sport)
        failures = 0
        while await self.database.count_subscriptions(sport, game_id) > 0:
            delay = self.poll_interval
            try:
                snapshot = await api.get_snapshot(game_id)
                failures = 0
                for event in snapshot.events:
                    if await self.database.claim_event(sport, game_id, event.id):
                        await self.notifier.publish(event)

                if snapshot.is_final:
                    await self.database.remove_game(sport, game_id)
                    return

                seconds_to_start = (
                    snapshot.game.start_time - datetime.now(timezone.utc)
                ).total_seconds()
                if snapshot.game.status in {"FUT", "PRE"} and seconds_to_start > 90:
                    delay = self.future_poll_interval
            except asyncio.CancelledError:
                raise
            except Exception:
                failures += 1
                delay = min(self.poll_interval * (2**failures), 120)
                logger.exception("Monitor failed for %s game %s", sport, game_id)
            await asyncio.sleep(delay)

    def _api(self, sport: str) -> SportsApi:
        try:
            return self.apis[sport]
        except KeyError as exc:
            raise UnknownSport(f"No API configured for sport: {sport}") from exc

    def _task_finished(
        self, key: tuple[str, str], completed: asyncio.Task[None]
    ) -> None:
        if self._tasks.get(key) is completed:
            self._tasks.pop(key, None)
        if not completed.cancelled() and completed.exception() is not None:
            logger.error(
                "Monitor %s stopped unexpectedly",
                key,
                exc_info=completed.exception(),
            )

