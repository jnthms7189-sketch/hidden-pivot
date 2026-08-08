import asyncio
import logging
from typing import Optional

from .ws_client import TradovateSocket

logger = logging.getLogger(__name__)

GETCHART_TIMEOUT_S = 60.0


async def fetch_chart_bars(
    socket: TradovateSocket,
    symbol: str,
    underlying_type: str,
    element_size: int,
    element_size_unit: str = "UnderlyingUnits",
    as_much_as_elements: Optional[int] = None,
    as_far_as_timestamp: Optional[str] = None,
) -> list[dict]:
    """Fetch one batch of historical bars via md/getchart and return them.

    `as_far_as_timestamp` is included per Tradovate's own tutorial code
    (tradovate/example-api-js, EX-11a-Tick-Charts-Solution), which pairs it
    with `asMuchAsElements` in a single request under the field name
    `asFarAsTimeStamp`. That tutorial only demonstrates the two fields
    together in one call -- it does not demonstrate chaining multiple calls
    to backfill more history than a single batch returns, and this sandbox's
    network policy blocks reaching api.tradovate.com's live Swagger docs to
    confirm the exact semantics for that. Treat multi-batch --backfill mode
    in scripts/ingest_history.py as unverified until you've checked it
    against your own account's responses.
    """
    time_range: dict = {}
    if as_much_as_elements is not None:
        time_range["asMuchAsElements"] = as_much_as_elements
    if as_far_as_timestamp is not None:
        time_range["asFarAsTimeStamp"] = as_far_as_timestamp
    if not time_range:
        raise ValueError("Must specify as_much_as_elements and/or as_far_as_timestamp")

    body = {
        "symbol": symbol,
        "chartDescription": {
            "underlyingType": underlying_type,
            "elementSize": element_size,
            "elementSizeUnit": element_size_unit,
            "withHistogram": False,
        },
        "timeRange": time_range,
    }

    response = await socket.request("md/getchart", body=body)
    d = response.get("d", {})
    subscription_id = d.get("realtimeId") or d.get("subscriptionId")
    if subscription_id is None:
        raise RuntimeError(f"No subscription id in md/getchart response: {response}")

    bars: list[dict] = []
    done: asyncio.Future = asyncio.get_event_loop().create_future()

    def on_chart(chart: dict) -> None:
        if chart.get("eoh"):
            if not done.done():
                done.set_result(None)
            return
        bars.extend(chart.get("bars", []))

    socket.register_chart_listener(subscription_id, on_chart)
    try:
        await asyncio.wait_for(done, timeout=GETCHART_TIMEOUT_S)
    except asyncio.TimeoutError:
        logger.warning(
            "Timed out waiting for end-of-history on %s (subscription %s); "
            "returning %d bars received so far.",
            symbol, subscription_id, len(bars),
        )
    finally:
        socket.unregister_chart_listener(subscription_id)
        await socket.request("md/cancelChart", body={"subscriptionId": subscription_id})

    return bars
