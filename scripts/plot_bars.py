#!/usr/bin/env python3
"""Render stored bars as a candlestick chart, to visually sanity-check
ingestion against a known chart (e.g. compare against Tradovate's own
charting) before trusting the data for pattern-detection work.

    python scripts/plot_bars.py --symbol ESZ5 --timeframe 1m --limit 300
"""
import argparse
import sqlite3

import mplfinance as mpf
import pandas as pd


def load_bars(db_path: str, symbol: str, timeframe: str, limit: int) -> pd.DataFrame:
    conn = sqlite3.connect(db_path)
    try:
        df = pd.read_sql_query(
            """
            SELECT ts, open, high, low, close, up_volume, down_volume
            FROM bars
            WHERE symbol = ? AND timeframe = ?
            ORDER BY ts DESC
            LIMIT ?
            """,
            conn,
            params=(symbol, timeframe, limit),
        )
    finally:
        conn.close()

    df = df.sort_values("ts")
    df["ts"] = pd.to_datetime(df["ts"])
    df = df.set_index("ts")
    df["volume"] = df[["up_volume", "down_volume"]].fillna(0).sum(axis=1)
    return df[["open", "high", "low", "close", "volume"]]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--db", default="data/bars.sqlite3")
    parser.add_argument("--symbol", required=True)
    parser.add_argument("--timeframe", required=True)
    parser.add_argument("--limit", type=int, default=300, help="Most recent N bars to plot")
    parser.add_argument("--out", help="Save to this PNG path instead of opening a window")
    args = parser.parse_args()

    df = load_bars(args.db, args.symbol, args.timeframe, args.limit)
    if df.empty:
        raise SystemExit(f"No bars found for {args.symbol}/{args.timeframe} in {args.db}")

    title = f"{args.symbol} {args.timeframe} ({len(df)} bars)"
    if args.out:
        mpf.plot(df, type="candle", volume=True, title=title, savefig=args.out)
    else:
        mpf.plot(df, type="candle", volume=True, title=title)


if __name__ == "__main__":
    main()
