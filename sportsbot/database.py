from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

import aiosqlite

from sportsbot.models import Game, Subscription


class Database:
    def __init__(self, path: Path | str) -> None:
        self.path = str(path)
        self._connection: aiosqlite.Connection | None = None

    @property
    def connection(self) -> aiosqlite.Connection:
        if self._connection is None:
            raise RuntimeError("Database is not connected")
        return self._connection

    async def connect(self) -> None:
        self._connection = await aiosqlite.connect(self.path)
        self._connection.row_factory = aiosqlite.Row
        await self._connection.execute("PRAGMA foreign_keys = ON")
        await self._connection.execute("PRAGMA journal_mode = WAL")
        await self._connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS subscriptions (
                sport TEXT NOT NULL,
                game_id TEXT NOT NULL,
                guild_id INTEGER NOT NULL,
                channel_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                game_label TEXT NOT NULL,
                start_time TEXT NOT NULL,
                created_at TEXT NOT NULL,
                PRIMARY KEY (sport, game_id, channel_id, user_id)
            );

            CREATE INDEX IF NOT EXISTS idx_subscriptions_game
                ON subscriptions (sport, game_id);

            CREATE TABLE IF NOT EXISTS processed_events (
                sport TEXT NOT NULL,
                game_id TEXT NOT NULL,
                event_id TEXT NOT NULL,
                processed_at TEXT NOT NULL,
                PRIMARY KEY (sport, game_id, event_id)
            );
            """
        )
        await self._connection.commit()

    async def close(self) -> None:
        if self._connection is not None:
            await self._connection.close()
            self._connection = None

    async def add_subscription(
        self,
        game: Game,
        guild_id: int,
        channel_id: int,
        user_id: int,
    ) -> bool:
        cursor = await self.connection.execute(
            """
            INSERT OR IGNORE INTO subscriptions (
                sport, game_id, guild_id, channel_id, user_id,
                game_label, start_time, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                game.sport,
                game.id,
                guild_id,
                channel_id,
                user_id,
                game.label,
                game.start_time.isoformat(),
                datetime.now(timezone.utc).isoformat(),
            ),
        )
        await self.connection.commit()
        return cursor.rowcount == 1

    async def remove_subscription(
        self, sport: str, game_id: str, channel_id: int, user_id: int
    ) -> bool:
        cursor = await self.connection.execute(
            """
            DELETE FROM subscriptions
            WHERE sport = ? AND game_id = ? AND channel_id = ? AND user_id = ?
            """,
            (sport, game_id, channel_id, user_id),
        )
        await self.connection.commit()
        return cursor.rowcount > 0

    async def remove_game(self, sport: str, game_id: str) -> None:
        await self.connection.execute(
            "DELETE FROM subscriptions WHERE sport = ? AND game_id = ?",
            (sport, game_id),
        )
        await self.connection.commit()

    async def remove_channel(self, channel_id: int) -> None:
        await self.connection.execute(
            "DELETE FROM subscriptions WHERE channel_id = ?", (channel_id,)
        )
        await self.connection.commit()

    async def count_subscriptions(self, sport: str, game_id: str) -> int:
        cursor = await self.connection.execute(
            """
            SELECT COUNT(*) FROM subscriptions
            WHERE sport = ? AND game_id = ?
            """,
            (sport, game_id),
        )
        row = await cursor.fetchone()
        return int(row[0])

    async def channel_ids(self, sport: str, game_id: str) -> list[int]:
        cursor = await self.connection.execute(
            """
            SELECT DISTINCT channel_id FROM subscriptions
            WHERE sport = ? AND game_id = ?
            """,
            (sport, game_id),
        )
        return [int(row[0]) for row in await cursor.fetchall()]

    async def active_games(self) -> list[tuple[str, str]]:
        cursor = await self.connection.execute(
            "SELECT DISTINCT sport, game_id FROM subscriptions"
        )
        return [(str(row[0]), str(row[1])) for row in await cursor.fetchall()]

    async def user_subscriptions(
        self, channel_id: int, user_id: int
    ) -> list[Subscription]:
        cursor = await self.connection.execute(
            """
            SELECT sport, game_id, guild_id, channel_id, user_id,
                   game_label, start_time
            FROM subscriptions
            WHERE channel_id = ? AND user_id = ?
            ORDER BY start_time
            """,
            (channel_id, user_id),
        )
        rows = await cursor.fetchall()
        return [
            Subscription(
                sport=str(row["sport"]),
                game_id=str(row["game_id"]),
                guild_id=int(row["guild_id"]),
                channel_id=int(row["channel_id"]),
                user_id=int(row["user_id"]),
                game_label=str(row["game_label"]),
                start_time=datetime.fromisoformat(str(row["start_time"])),
            )
            for row in rows
        ]

    async def seed_events(
        self, sport: str, game_id: str, event_ids: Iterable[str]
    ) -> None:
        now = datetime.now(timezone.utc).isoformat()
        await self.connection.executemany(
            """
            INSERT OR IGNORE INTO processed_events (
                sport, game_id, event_id, processed_at
            ) VALUES (?, ?, ?, ?)
            """,
            ((sport, game_id, event_id, now) for event_id in event_ids),
        )
        await self.connection.commit()

    async def claim_event(self, sport: str, game_id: str, event_id: str) -> bool:
        cursor = await self.connection.execute(
            """
            INSERT OR IGNORE INTO processed_events (
                sport, game_id, event_id, processed_at
            ) VALUES (?, ?, ?, ?)
            """,
            (
                sport,
                game_id,
                event_id,
                datetime.now(timezone.utc).isoformat(),
            ),
        )
        await self.connection.commit()
        return cursor.rowcount == 1

    async def processed_event_ids(self, sport: str, game_id: str) -> set[str]:
        cursor = await self.connection.execute(
            """
            SELECT event_id FROM processed_events
            WHERE sport = ? AND game_id = ?
            """,
            (sport, game_id),
        )
        return {str(row[0]) for row in await cursor.fetchall()}

