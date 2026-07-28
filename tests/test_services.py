from unittest.mock import AsyncMock

from sportsbot.services import SubscriptionService

from tests.test_monitoring import make_game


async def test_service_routes_subscription_work() -> None:
    game = make_game()
    database = AsyncMock()
    monitors = AsyncMock()
    api = AsyncMock()
    api.list_watchable_games.return_value = [game]
    monitors.subscribe.return_value = True
    monitors.unsubscribe.return_value = True
    database.user_subscriptions.return_value = []
    service = SubscriptionService(database, monitors, {"nhl": api})

    assert await service.watchable_games("nhl") == [game]
    assert await service.subscribe(game, 1, 2, 3) is True
    assert await service.unsubscribe("nhl", game.id, 2, 3) is True
    assert await service.user_subscriptions(2, 3) == []

    api.list_watchable_games.assert_awaited_once()
    monitors.subscribe.assert_awaited_once_with(game, 1, 2, 3)
    monitors.unsubscribe.assert_awaited_once_with("nhl", game.id, 2, 3)
    database.user_subscriptions.assert_awaited_once_with(2, 3)
