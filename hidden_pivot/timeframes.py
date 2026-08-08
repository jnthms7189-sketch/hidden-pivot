# Maps a short timeframe name to a Tradovate md/getchart chartDescription.
# "1h" is expressed as a 60-element-size MinuteBar rather than a distinct
# underlyingType -- Tradovate doesn't have a separate HourBar type.
TIMEFRAMES = {
    "1m": {"underlyingType": "MinuteBar", "elementSize": 1},
    "5m": {"underlyingType": "MinuteBar", "elementSize": 5},
    "15m": {"underlyingType": "MinuteBar", "elementSize": 15},
    "30m": {"underlyingType": "MinuteBar", "elementSize": 30},
    "1h": {"underlyingType": "MinuteBar", "elementSize": 60},
    "1d": {"underlyingType": "DailyBar", "elementSize": 1},
}


def resolve_timeframe(name: str) -> dict:
    try:
        return TIMEFRAMES[name]
    except KeyError:
        raise ValueError(f"Unknown timeframe '{name}'. Supported: {', '.join(TIMEFRAMES)}") from None
