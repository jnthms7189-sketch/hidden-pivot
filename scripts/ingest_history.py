#!/usr/bin/env python3
"""Fetch historical bars for one Tradovate contract/timeframe into SQLite.

Examples (ESU6 = the Sep 2026 ES contract, current front month as of
Aug 2026 -- ES rolls quarterly, H/M/U/Z; check yours before running):

    # One-shot pull of the most recent 5000 1-minute bars.
    python scripts/ingest_history.py --symbol ESU6 --timeframe 1m

    # Keep paging further back (unverified chaining, see historical.py).
    python scripts/ingest_history.py --symbol ESU6 --timeframe 1m \\
        --backfill --start 2026-06-01T00:00:00Z --max-batches 40

Run this on a schedule (cron, etc.) without --backfill to accumulate history
day over day -- upserts are idempotent on (symbol, timeframe, ts), so
re-running never duplicates bars.
"""
import argparse
import asyncio
import logging

from hidden_pivot.auth import request_access_token
from hidden_pivot.config import MD_WS_URL, TradovateConfig
from hidden_pivot.historical import fetch_chart_bars
from hidden_pivot.storage import count_bars, open_db, upsert_bars
from hidden_pivot.timeframes import resolve_timeframe
from hidden_pivot.ws_client import TradovateSocket

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("ingest")


async def run(args: argparse.Namespace) -> None:
    cfg = TradovateConfig.from_env()
    auth = request_access_token(cfg)
    logger.info("Authenticated as %s (%s environment)", auth.get("name"), cfg.env)

    tf = resolve_timeframe(args.timeframe)
    socket = TradovateSocket(MD_WS_URL, debug_label="md")
    await socket.connect(auth["accessToken"])

    try:
        with open_db(args.db) as conn:
            far_ts = None
            total_inserted = 0
            for batch_num in range(1, args.max_batches + 1):
                bars = await fetch_chart_bars(
                    socket,
                    symbol=args.symbol,
                    underlying_type=tf["underlyingType"],
                    element_size=tf["elementSize"],
                    as_much_as_elements=args.batch_size,
                    as_far_as_timestamp=far_ts,
                )
                if not bars:
                    logger.info("No bars returned; stopping.")
                    break

                inserted = upsert_bars(conn, args.symbol, args.timeframe, bars)
                total_inserted += inserted
                oldest = min(bar["timestamp"] for bar in bars)
                logger.info(
                    "Batch %d: %d bars back to %s. Total stored for %s/%s: %d",
                    batch_num, inserted, oldest, args.symbol, args.timeframe,
                    count_bars(conn, args.symbol, args.timeframe),
                )

                if not args.backfill:
                    break
                if args.start and oldest <= args.start:
                    logger.info("Reached --start (%s); stopping.", args.start)
                    break
                if oldest == far_ts:
                    logger.warning("Oldest timestamp stopped moving; stopping to avoid looping.")
                    break
                far_ts = oldest
            else:
                logger.warning("Hit --max-batches (%d); stopping.", args.max_batches)

        logger.info("Done. %d bar-rows upserted this run.", total_inserted)
    finally:
        await socket.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--symbol", required=True, help="Tradovate contract symbol, e.g. ESU6")
    parser.add_argument("--timeframe", required=True, help="One of: 1m, 5m, 15m, 30m, 1h, 1d")
    parser.add_argument("--db", default="data/bars.sqlite3", help="Path to the SQLite file")
    parser.add_argument("--batch-size", type=int, default=5000, help="Bars requested per md/getchart call")
    parser.add_argument(
        "--backfill", action="store_true",
        help="Keep paging further back with asFarAsTimestamp (unverified chaining -- see historical.py)",
    )
    parser.add_argument("--start", help="ISO8601 timestamp to backfill down to (used with --backfill)")
    parser.add_argument("--max-batches", type=int, default=1, help="Safety cap on requests per run")
    args = parser.parse_args()

    asyncio.run(run(args))


if __name__ == "__main__":
    main()
