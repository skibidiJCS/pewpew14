from datetime import datetime, timezone

from sportsbot.database import Database
from sportsbot.models import Game, Team


def make_game() -> Game:
    return Game(
        sport="nhl",
        id="123",
        away=Team("1", "Canadiens", "MTL"),
        home=Team("2", "Maple Leafs", "TOR"),
        start_time=datetime(2026, 1, 1, tzinfo=timezone.utc),
        status="FUT",
    )


async def test_subscriptions_and_event_ids_survive_restart(tmp_path) -> None:
    path = tmp_path / "bot.db"
    first = Database(path)
    await first.connect()
    assert await first.add_subscription(make_game(), 10, 20, 30) is True
    assert await first.claim_event("nhl", "123", "goal:1") is True
    await first.close()

    reopened = Database(path)
    await reopened.connect()
    assert await reopened.active_games() == [("nhl", "123")]
    assert await reopened.channel_ids("nhl", "123") == [20]
    assert await reopened.claim_event("nhl", "123", "goal:1") is False
    await reopened.close()


async def test_channel_notifications_are_deduplicated(tmp_path) -> None:
    database = Database(tmp_path / "bot.db")
    await database.connect()
    game = make_game()
    await database.add_subscription(game, 10, 20, 30)
    await database.add_subscription(game, 10, 20, 31)
    await database.add_subscription(game, 11, 21, 32)

    assert await database.count_subscriptions("nhl", "123") == 3
    assert await database.channel_ids("nhl", "123") == [20, 21]
    await database.close()

