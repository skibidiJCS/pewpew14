import asyncio
from datetime import datetime, timedelta, timezone

from sportsbot.database import Database
from sportsbot.models import (
    EventKind,
    Game,
    GameSnapshot,
    SportsEvent,
    Team,
)
from sportsbot.monitoring import MonitorManager
from sportsbot.sports.base import SportsApi


def make_game(status: str = "FUT") -> Game:
    return Game(
        sport="nhl",
        id="123",
        away=Team("1", "Canadiens", "MTL"),
        home=Team("2", "Maple Leafs", "TOR"),
        start_time=datetime.now(timezone.utc) + timedelta(hours=1),
        status=status,
    )


def make_event(game: Game, event_id: str = "state:game-start") -> SportsEvent:
    return SportsEvent(
        id=event_id,
        game=game,
        kind=EventKind.GAME_START,
        title="Started",
        description="MTL 0 — 0 TOR",
    )


class StaticApi(SportsApi):
    sport = "nhl"

    def __init__(self, snapshot: GameSnapshot) -> None:
        self.snapshot = snapshot
        self.calls = 0

    async def list_watchable_games(self) -> list[Game]:
        return [self.snapshot.game]

    async def get_snapshot(self, game_id: str) -> GameSnapshot:
        self.calls += 1
        return self.snapshot


class RecordingNotifier:
    def __init__(self) -> None:
        self.events: list[SportsEvent] = []

    async def publish(self, event: SportsEvent) -> None:
        self.events.append(event)


async def test_midgame_subscription_seeds_old_events(tmp_path) -> None:
    database = Database(tmp_path / "bot.db")
    await database.connect()
    game = make_game(status="LIVE")
    old_event = make_event(game)
    api = StaticApi(GameSnapshot(game, (old_event,), False))
    notifier = RecordingNotifier()
    manager = MonitorManager(
        database,
        {"nhl": api},
        notifier,
        poll_interval_seconds=0.01,
        future_poll_interval_seconds=0.01,
    )

    await manager.subscribe(game, 10, 20, 30)
    await asyncio.sleep(0.03)

    assert "state:game-start" in await database.processed_event_ids("nhl", "123")
    assert notifier.events == []
    assert manager.running_games == {("nhl", "123")}
    await manager.stop_all()
    await database.close()


async def test_restore_starts_only_one_monitor_per_game(tmp_path) -> None:
    path = tmp_path / "bot.db"
    first_database = Database(path)
    await first_database.connect()
    game = make_game()
    await first_database.add_subscription(game, 10, 20, 30)
    await first_database.close()

    database = Database(path)
    await database.connect()
    api = StaticApi(GameSnapshot(game, (), False))
    manager = MonitorManager(
        database,
        {"nhl": api},
        RecordingNotifier(),
        poll_interval_seconds=1,
        future_poll_interval_seconds=1,
    )

    await manager.restore()
    await manager.restore()
    for _ in range(20):
        if api.calls:
            break
        await asyncio.sleep(0.01)

    assert manager.running_games == {("nhl", "123")}
    assert api.calls == 1
    await manager.stop_all()
    await database.close()


async def test_final_event_stops_monitor_and_clears_subscriptions(tmp_path) -> None:
    database = Database(tmp_path / "bot.db")
    await database.connect()
    game = make_game(status="OFF")
    final_event = SportsEvent(
        id="state:final",
        game=game,
        kind=EventKind.FINAL,
        title="Final",
        description="MTL 2 — 1 TOR",
    )
    await database.add_subscription(game, 10, 20, 30)
    notifier = RecordingNotifier()
    manager = MonitorManager(
        database,
        {"nhl": StaticApi(GameSnapshot(game, (final_event,), True))},
        notifier,
        poll_interval_seconds=0.01,
    )

    await manager.restore()
    for _ in range(20):
        if not manager.running_games:
            break
        await asyncio.sleep(0.01)

    assert [event.id for event in notifier.events] == ["state:final"]
    assert await database.count_subscriptions("nhl", "123") == 0
    assert manager.running_games == set()
    await database.close()
