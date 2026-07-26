from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


@dataclass(frozen=True, slots=True)
class Config:
    discord_token: str
    database_path: Path
    poll_interval_seconds: float = 15
    future_poll_interval_seconds: float = 60
    request_timeout_seconds: float = 10
    discord_guild_id: int | None = None

    @classmethod
    def from_env(cls) -> "Config":
        load_dotenv()
        token = os.getenv("DISCORD_TOKEN", "").strip()
        if not token:
            raise RuntimeError(
                "DISCORD_TOKEN is missing. Copy .env.example to .env and add your token."
            )

        guild_id_value = os.getenv("DISCORD_GUILD_ID", "").strip()
        return cls(
            discord_token=token,
            database_path=Path(os.getenv("DATABASE_PATH", "sportsbot.db")),
            poll_interval_seconds=float(
                os.getenv("POLL_INTERVAL_SECONDS", "15")
            ),
            discord_guild_id=int(guild_id_value) if guild_id_value else None,
        )

