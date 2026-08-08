from hidden_pivot.ws_client import _parse_frame


def test_parse_open_frame():
    assert _parse_frame("o") == ("o", [])


def test_parse_heartbeat_frame():
    assert _parse_frame("h") == ("h", [])


def test_parse_array_frame():
    frame_type, data = _parse_frame('a[{"i":1,"s":200,"d":{"ok":true}}]')
    assert frame_type == "a"
    assert data == [{"i": 1, "s": 200, "d": {"ok": True}}]


def test_parse_close_frame_with_no_payload():
    assert _parse_frame("c") == ("c", [])
