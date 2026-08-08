from hidden_pivot.storage import count_bars, earliest_timestamp, open_db, upsert_bars

BARS = [
    {"timestamp": "2026-08-07T13:30:00.000Z", "open": 5500.0, "high": 5502.0, "low": 5499.5, "close": 5501.0, "upVolume": 120, "downVolume": 80},
    {"timestamp": "2026-08-07T13:31:00.000Z", "open": 5501.0, "high": 5503.0, "low": 5500.5, "close": 5502.5, "upVolume": 90, "downVolume": 110},
]


def test_upsert_and_query_roundtrip(tmp_path):
    db_path = tmp_path / "bars.sqlite3"

    with open_db(db_path) as conn:
        inserted = upsert_bars(conn, "ESZ5", "1m", BARS)
        assert inserted == 2
        assert count_bars(conn, "ESZ5", "1m") == 2
        assert earliest_timestamp(conn, "ESZ5", "1m") == "2026-08-07T13:30:00.000Z"

    # Re-opening and re-inserting the same bars must not create duplicates.
    with open_db(db_path) as conn:
        upsert_bars(conn, "ESZ5", "1m", BARS)
        assert count_bars(conn, "ESZ5", "1m") == 2

    # A different timeframe for the same symbol is tracked independently.
    with open_db(db_path) as conn:
        upsert_bars(conn, "ESZ5", "5m", BARS[:1])
        assert count_bars(conn, "ESZ5", "5m") == 1
        assert count_bars(conn, "ESZ5", "1m") == 2


def test_upsert_updates_existing_row(tmp_path):
    db_path = tmp_path / "bars.sqlite3"
    revised = dict(BARS[0])
    revised["close"] = 9999.0

    with open_db(db_path) as conn:
        upsert_bars(conn, "ESZ5", "1m", [BARS[0]])
        upsert_bars(conn, "ESZ5", "1m", [revised])
        row = conn.execute(
            "SELECT close FROM bars WHERE symbol = ? AND timeframe = ? AND ts = ?",
            ("ESZ5", "1m", BARS[0]["timestamp"]),
        ).fetchone()
        assert row[0] == 9999.0
