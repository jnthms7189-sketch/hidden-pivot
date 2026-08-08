import pytest

from hidden_pivot.timeframes import resolve_timeframe


def test_resolves_known_timeframes():
    assert resolve_timeframe("1m") == {"underlyingType": "MinuteBar", "elementSize": 1}
    assert resolve_timeframe("1h") == {"underlyingType": "MinuteBar", "elementSize": 60}
    assert resolve_timeframe("1d") == {"underlyingType": "DailyBar", "elementSize": 1}


def test_unknown_timeframe_raises():
    with pytest.raises(ValueError):
        resolve_timeframe("3m")
