import time

import requests

from .config import TradovateConfig


class TradovateAuthError(RuntimeError):
    pass


def request_access_token(cfg: TradovateConfig, max_retries: int = 3) -> dict:
    """POST /auth/accesstokenrequest and return the parsed response.

    Handles Tradovate's "time penalty" response shape ({p-ticket, p-time,
    p-captcha}), which it returns instead of a token when this endpoint has
    been hit too many times or with bad credentials recently. A captcha-gated
    penalty can't be cleared by a script — it requires waiting out the
    penalty window (Tradovate's docs say up to about an hour) and logging in
    correctly next time.
    """
    body = {
        "name": cfg.username,
        "password": cfg.password,
        "appId": cfg.app_id,
        "appVersion": cfg.app_version,
        "cid": cfg.cid,
        "sec": cfg.sec,
        "deviceId": cfg.device_id,
    }

    for _ in range(max_retries):
        resp = requests.post(f"{cfg.rest_base_url}/auth/accesstokenrequest", json=body, timeout=15)
        resp.raise_for_status()
        payload = resp.json()

        if payload.get("p-ticket"):
            if payload.get("p-captcha"):
                raise TradovateAuthError(
                    "Tradovate returned a captcha-gated time penalty on login. "
                    "This can't be resolved from a script — double-check your "
                    "credentials and wait out the penalty window before retrying."
                )
            wait_s = payload.get("p-time", 30)
            time.sleep(wait_s)
            body["p-ticket"] = payload["p-ticket"]
            continue

        if payload.get("errorText"):
            raise TradovateAuthError(payload["errorText"])

        if "accessToken" not in payload:
            raise TradovateAuthError(f"Unexpected auth response: {payload}")

        return payload

    raise TradovateAuthError("Exceeded retries while handling Tradovate's login time penalty")
