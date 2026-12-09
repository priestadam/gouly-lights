"""Check the protocol module against frames captured from the Gouly app."""

import base64
import importlib.util
import pathlib

import pytest

_PATH = pathlib.Path(__file__).parents[1] / "custom_components" / "gouly_lights" / "protocol.py"
_spec = importlib.util.spec_from_file_location("protocol", _PATH)
protocol = importlib.util.module_from_spec(_spec)
import sys
sys.modules["protocol"] = protocol
_spec.loader.exec_module(protocol)

CAPTURED = {
    "2on2off": "qvYBBAAA/wQAAAAAAAAA/wAAAP8AAAAAAAAAAOM=",
    "1on1off": "qvYBBQAA/wIAAAAAAAAA/wAAAACW",
    "pacman": "qvYLCAAE/wMACAAAAP8AAEeogwAAyS4AsQ==",
}


def b(text: str) -> bytes:
    return base64.b64decode(text)


@pytest.mark.parametrize("name", CAPTURED)
def test_captured_frames_round_trip(name):
    frame = b(CAPTURED[name])
    assert protocol.verify(frame)
    pattern = protocol.Pattern.from_frame(frame)
    assert pattern.frames(frame[6])[1] == frame


def test_builtin_patterns_match_captures():
    p = protocol.PATTERNS
    assert p["Warm 2 on 2 off"].frames()[1] == b(CAPTURED["2on2off"])
    assert p["Warm 1 on 1 off"].frames()[1] == b(CAPTURED["1on1off"])
    assert p["Pac-Man green"].frames()[1] == b(CAPTURED["pacman"])


def test_short_frames_match_captures():
    assert protocol.query() == b("qvwAAAAAAAAAADY=")
    assert protocol.start() == b("qvEBAAAAAAAAAC4=")
    assert protocol.apply() == b("quUAAAAAAAAAAHU=")


def test_warm_standard():
    frame = protocol.PATTERNS["Warm standard (1 bright, 3 dim)"].frames()[1]
    assert protocol.encode_dp(frame) == "qvYBBAAA/wQAAAAAAAAA/wAAABoAAAAaAAAAGt0="


def test_state_report():
    report = bytes.fromhex("bbfc01ff09000078010e0100010700130092")
    update = protocol.parse_dps({"101": protocol.encode_dp(report), "20": True})
    assert update.is_on is True
    assert update.brightness == 255
    off = protocol.parse_frame(bytes.fromhex("bbfc00ff09000078010e01000107001300"))
    assert off.is_on is False
