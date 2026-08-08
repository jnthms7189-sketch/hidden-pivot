import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()

_REST_BASE_URLS = {
    "demo": "https://demo.tradovateapi.com/v1",
    "live": "https://live.tradovateapi.com/v1",
}

# Market data is shared infrastructure for demo and live accounts; the
# distinction lives in the access token, not the URL.
MD_WS_URL = "wss://md.tradovateapi.com/v1/websocket"


@dataclass(frozen=True)
class TradovateConfig:
    env: str
    username: str
    password: str
    app_id: str
    app_version: str
    cid: int
    sec: str
    device_id: str

    @property
    def rest_base_url(self) -> str:
        return _REST_BASE_URLS[self.env]

    @classmethod
    def from_env(cls) -> "TradovateConfig":
        def require(name: str) -> str:
            value = os.environ.get(name)
            if not value:
                raise RuntimeError(f"Missing required environment variable: {name}")
            return value

        env = os.environ.get("TRADOVATE_ENV", "demo").lower()
        if env not in _REST_BASE_URLS:
            raise RuntimeError("TRADOVATE_ENV must be 'demo' or 'live'")

        return cls(
            env=env,
            username=require("TRADOVATE_USERNAME"),
            password=require("TRADOVATE_PASSWORD"),
            app_id=require("TRADOVATE_APP_ID"),
            app_version=os.environ.get("TRADOVATE_APP_VERSION", "1.0"),
            cid=int(require("TRADOVATE_CID")),
            sec=require("TRADOVATE_SEC"),
            device_id=require("TRADOVATE_DEVICE_ID"),
        )
