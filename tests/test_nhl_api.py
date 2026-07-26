from sportsbot.models import EventKind
from sportsbot.sports.nhl import NhlApi


class StubNhlApi(NhlApi):
    def __init__(self, payload: dict) -> None:
        self.payload = payload

    async def _get_json(self, path: str) -> dict:
        return self.payload


def game_payload(*, state: str = "OFF") -> dict:
    return {
        "id": 2025020485,
        "startTimeUTC": "2025-12-11T00:00:00Z",
        "gameState": state,
        "gameScheduleState": "OK",
        "awayTeam": {
            "id": 12,
            "name": {"default": "Hurricanes"},
            "commonName": {"default": "Hurricanes"},
            "abbrev": "CAR",
            "score": 2,
        },
        "homeTeam": {
            "id": 15,
            "name": {"default": "Capitals"},
            "commonName": {"default": "Capitals"},
            "abbrev": "WSH",
            "score": 1,
        },
        "gameOutcome": {"lastPeriodType": "SO"},
        "rosterSpots": [
            {
                "playerId": 101,
                "firstName": {"default": "Alex"},
                "lastName": {"default": "Example"},
            }
        ],
        "plays": [
            {
                "eventId": 1,
                "sortOrder": 1,
                "typeDescKey": "goal",
                "timeInPeriod": "10:03",
                "periodDescriptor": {"number": 1, "periodType": "REG"},
                "details": {
                    "scoringPlayerId": 101,
                    "eventOwnerTeamId": 12,
                    "awayScore": 1,
                    "homeScore": 0,
                },
            },
            {
                "eventId": 2,
                "sortOrder": 2,
                "typeDescKey": "period-end",
                "timeInPeriod": "20:00",
                "periodDescriptor": {"number": 1, "periodType": "REG"},
            },
            {
                "eventId": 3,
                "sortOrder": 3,
                "typeDescKey": "period-start",
                "timeInPeriod": "00:00",
                "periodDescriptor": {"number": 4, "periodType": "OT"},
            },
            {
                "eventId": 4,
                "sortOrder": 4,
                "typeDescKey": "period-end",
                "timeInPeriod": "05:00",
                "periodDescriptor": {"number": 4, "periodType": "OT"},
            },
            {
                "eventId": 5,
                "sortOrder": 5,
                "typeDescKey": "period-start",
                "timeInPeriod": "00:00",
                "periodDescriptor": {"number": 5, "periodType": "SO"},
            },
            {
                "eventId": 6,
                "sortOrder": 6,
                "typeDescKey": "goal",
                "timeInPeriod": "00:00",
                "periodDescriptor": {"number": 5, "periodType": "SO"},
                "details": {
                    "scoringPlayerId": 101,
                    "eventOwnerTeamId": 12,
                    "awayScore": 1,
                    "homeScore": 0,
                },
            },
        ],
    }


async def test_parses_every_mvp_event_type() -> None:
    snapshot = await StubNhlApi(game_payload()).get_snapshot("2025020485")

    assert snapshot.is_final is True
    assert [event.kind for event in snapshot.events] == [
        EventKind.GAME_START,
        EventKind.GOAL,
        EventKind.PERIOD_END,
        EventKind.OVERTIME,
        EventKind.PERIOD_END,
        EventKind.SHOOTOUT,
        EventKind.GOAL,
        EventKind.FINAL,
    ]
    assert "Alex Example" in snapshot.events[1].description
    assert snapshot.events[2].description == "CAR 1 — 0 WSH"
    assert snapshot.events[-1].description == "CAR 2 — 1 WSH"
    assert snapshot.events[-1].title == "🏁 Final (SO)"


async def test_lists_only_watchable_games_in_start_order() -> None:
    first = game_payload(state="FUT")
    first["id"] = 2
    first["startTimeUTC"] = "2026-01-02T00:00:00Z"
    second = game_payload(state="LIVE")
    second["id"] = 1
    second["startTimeUTC"] = "2026-01-01T00:00:00Z"
    finished = game_payload(state="OFF")
    finished["id"] = 3

    api = StubNhlApi({"games": [first, finished, second]})
    games = await api.list_watchable_games()

    assert [game.id for game in games] == ["1", "2"]

