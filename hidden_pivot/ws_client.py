import asyncio
import json
import logging
import time
from typing import Any, Callable, Optional

import websockets

logger = logging.getLogger(__name__)

# Matches the heartbeat cadence used by Tradovate's own example client
# (tradovate/example-api-js): respond with an empty-array frame whenever
# more than this long has passed since the last one, checked on every
# incoming message rather than on a separate timer.
HEARTBEAT_INTERVAL_S = 2.5


class TradovateRequestError(RuntimeError):
    def __init__(self, url: str, body: Any, payload: Any):
        super().__init__(f"Tradovate request '{url}' failed: {payload}")
        self.url = url
        self.body = body
        self.payload = payload


def _parse_frame(raw: str) -> tuple[str, list]:
    frame_type = raw[:1]
    payload = raw[1:]
    data = json.loads(payload) if payload else []
    return frame_type, data


class TradovateSocket:
    """Client for Tradovate's real-time WebSocket protocol.

    Frames are newline-delimited text: requests are sent as
    ``f"{endpoint}\\n{id}\\n{query or ''}\\n{json body or ''}"``; the server
    replies with 'o' (open, once), 'h' (heartbeat), 'c' (close) and 'a'
    (a JSON array of response/event objects) frames. Response objects carry
    the request's id and a status in 's'; event objects (e.g. streamed chart
    data) carry an 'e' type instead. This mirrors the protocol implemented
    in Tradovate's own tradovate/example-api-js reference client.
    """

    def __init__(self, url: str, debug_label: str = "tvsocket"):
        self.url = url
        self.debug_label = debug_label
        self._ws: Optional[websockets.WebSocketClientProtocol] = None
        self._send_lock = asyncio.Lock()
        self._counter = 0
        self._pending: dict[int, asyncio.Future] = {}
        self._chart_listeners: dict[int, Callable[[dict], None]] = {}
        self._last_heartbeat = 0.0
        self._recv_task: Optional[asyncio.Task] = None

    def _next_id(self) -> int:
        self._counter += 1
        return self._counter

    async def connect(self, access_token: str) -> None:
        self._ws = await websockets.connect(self.url, max_size=None)
        first = await self._ws.recv()
        if first[:1] != "o":
            raise RuntimeError(f"Expected Tradovate 'open' frame, got: {first!r}")
        self._last_heartbeat = time.monotonic()
        self._recv_task = asyncio.create_task(self._receive_loop())
        await self.request("authorize", body=access_token)
        logger.info("[%s] connected and authorized", self.debug_label)

    async def close(self) -> None:
        if self._recv_task:
            self._recv_task.cancel()
        if self._ws:
            await self._ws.close()

    async def _receive_loop(self) -> None:
        assert self._ws is not None
        async for raw in self._ws:
            if time.monotonic() - self._last_heartbeat >= HEARTBEAT_INTERVAL_S:
                async with self._send_lock:
                    await self._ws.send("[]")
                self._last_heartbeat = time.monotonic()

            frame_type, data = _parse_frame(raw)
            if frame_type != "a" or not data:
                continue

            for item in data:
                if "i" in item and item["i"] in self._pending:
                    fut = self._pending.pop(item["i"])
                    if fut.done():
                        continue
                    if item.get("s") == 200:
                        fut.set_result(item)
                    else:
                        fut.set_exception(TradovateRequestError("?", None, item.get("d")))
                elif item.get("e") == "chart":
                    for chart in item.get("d", {}).get("charts", []):
                        listener = self._chart_listeners.get(chart.get("id"))
                        if listener:
                            listener(chart)

    async def request(self, url: str, body: Any = None, query: Optional[str] = None) -> dict:
        assert self._ws is not None
        req_id = self._next_id()
        fut: asyncio.Future = asyncio.get_event_loop().create_future()
        self._pending[req_id] = fut
        frame = f"{url}\n{req_id}\n{query or ''}\n{json.dumps(body) if body is not None else ''}"

        async with self._send_lock:
            await self._ws.send(frame)

        try:
            response = await fut
        except TradovateRequestError as exc:
            raise TradovateRequestError(url, body, exc.payload) from None

        penalty = response.get("d") if isinstance(response.get("d"), dict) else None
        if penalty and penalty.get("p-ticket"):
            wait_s = penalty.get("p-time", 30)
            logger.info("[%s] time penalty on %s; retrying in %ss", self.debug_label, url, wait_s)
            await asyncio.sleep(wait_s)
            retried_body = {**(body or {}), "p-ticket": penalty["p-ticket"]}
            return await self.request(url, body=retried_body, query=query)

        return response

    def register_chart_listener(self, subscription_id: int, callback: Callable[[dict], None]) -> None:
        self._chart_listeners[subscription_id] = callback

    def unregister_chart_listener(self, subscription_id: int) -> None:
        self._chart_listeners.pop(subscription_id, None)
