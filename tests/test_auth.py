from unittest.mock import MagicMock, patch

import pytest

from hidden_pivot.auth import TradovateAuthError, request_access_token
from hidden_pivot.config import TradovateConfig

CFG = TradovateConfig(
    env="demo",
    username="user",
    password="pw",
    app_id="app",
    app_version="1.0",
    cid=1,
    sec="secret",
    device_id="device-1",
)


def _mock_response(payload: dict) -> MagicMock:
    resp = MagicMock()
    resp.json.return_value = payload
    resp.raise_for_status.return_value = None
    return resp


@patch("hidden_pivot.auth.requests.post")
def test_successful_auth_returns_payload(mock_post):
    mock_post.return_value = _mock_response({"accessToken": "tok", "expirationTime": "later", "name": "user"})

    result = request_access_token(CFG)

    assert result["accessToken"] == "tok"
    mock_post.assert_called_once()


@patch("hidden_pivot.auth.requests.post")
def test_error_text_raises(mock_post):
    mock_post.return_value = _mock_response({"errorText": "invalid credentials"})

    with pytest.raises(TradovateAuthError, match="invalid credentials"):
        request_access_token(CFG)


@patch("hidden_pivot.auth.requests.post")
def test_captcha_time_penalty_raises_immediately(mock_post):
    mock_post.return_value = _mock_response({"p-ticket": "abc", "p-time": 30, "p-captcha": True})

    with pytest.raises(TradovateAuthError, match="captcha"):
        request_access_token(CFG)

    mock_post.assert_called_once()


@patch("hidden_pivot.auth.time.sleep", return_value=None)
@patch("hidden_pivot.auth.requests.post")
def test_non_captcha_time_penalty_retries(mock_post, mock_sleep):
    mock_post.side_effect = [
        _mock_response({"p-ticket": "abc", "p-time": 5}),
        _mock_response({"accessToken": "tok", "expirationTime": "later", "name": "user"}),
    ]

    result = request_access_token(CFG)

    assert result["accessToken"] == "tok"
    assert mock_post.call_count == 2
    mock_sleep.assert_called_once_with(5)
