import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Optional, Union

SCHEMA = """
CREATE TABLE IF NOT EXISTS bars (
    symbol TEXT NOT NULL,
    timeframe TEXT NOT NULL,
    ts TEXT NOT NULL,
    open REAL NOT NULL,
    high REAL NOT NULL,
    low REAL NOT NULL,
    close REAL NOT NULL,
    up_volume INTEGER,
    down_volume INTEGER,
    PRIMARY KEY (symbol, timeframe, ts)
);
"""


@contextmanager
def open_db(path: Union[str, Path]) -> Iterator[sqlite3.Connection]:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    try:
        conn.execute(SCHEMA)
        yield conn
        conn.commit()
    finally:
        conn.close()


def upsert_bars(conn: sqlite3.Connection, symbol: str, timeframe: str, bars: list[dict]) -> int:
    rows = [
        (
            symbol,
            timeframe,
            bar["timestamp"],
            bar["open"],
            bar["high"],
            bar["low"],
            bar["close"],
            bar.get("upVolume"),
            bar.get("downVolume"),
        )
        for bar in bars
    ]
    conn.executemany(
        """
        INSERT INTO bars (symbol, timeframe, ts, open, high, low, close, up_volume, down_volume)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(symbol, timeframe, ts) DO UPDATE SET
            open=excluded.open, high=excluded.high, low=excluded.low, close=excluded.close,
            up_volume=excluded.up_volume, down_volume=excluded.down_volume
        """,
        rows,
    )
    return len(rows)


def earliest_timestamp(conn: sqlite3.Connection, symbol: str, timeframe: str) -> Optional[str]:
    row = conn.execute(
        "SELECT MIN(ts) FROM bars WHERE symbol = ? AND timeframe = ?", (symbol, timeframe)
    ).fetchone()
    return row[0] if row else None


def count_bars(conn: sqlite3.Connection, symbol: str, timeframe: str) -> int:
    row = conn.execute(
        "SELECT COUNT(*) FROM bars WHERE symbol = ? AND timeframe = ?", (symbol, timeframe)
    ).fetchone()
    return row[0]
