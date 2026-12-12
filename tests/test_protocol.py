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

# Captured 2026-12-08 as hex from the integration's debug log.
HEX = {
    "Christmas vintage": "aaf6010900 00ff04 00000000 ffa30000 007f0000 115dff00 ff070000 15",
    "Red/green/white fade": "aaf6030700 00ff03 00000000 ff000000 00ff0000 ffffffff 80",
    "Star white": "aaf6080a00 00ff04 606c670b ffffff00 ffffff00 ffffff00 ffffff00 0a",
    "Star red/green/white": "aaf6080900 00ff03 00000000 00fe0000 ff000000 ffffffff 36",
    "Pixel chase green/red": "aaf60b0900 04ff06 00000000 00ff0000 00ff0000 ff000000 ff000000 ff000000 ff000000 cf",
}


@pytest.mark.parametrize("name", HEX)
def test_app_patterns(name):
    frame = bytes.fromhex(HEX[name].replace(" ", ""))
    assert protocol.verify(frame)
    assert protocol.PATTERNS[name].frames()[1] == frame


def test_pacman_speeds():
    """The app's 100/50/10% speeds are 10/5/1 in byte 3."""
    import dataclasses
    for speed, crc in ((10, 0x7C), (5, 0xC7), (1, 0x44)):
        frame = dataclasses.replace(protocol.PATTERNS["Pac-Man green"], speed=speed).frames()[1]
        assert frame[3] == speed and frame[-1] == crc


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


def test_effect_names():
    assert protocol.EFFECTS["static"] == 1
    assert protocol.EFFECTS["gradual"] == protocol.EFFECTS["fade"] == 3
    assert protocol.EFFECTS["star"] == 8
    assert protocol.EFFECTS["pixel chase"] == protocol.EFFECTS["chase"] == 11
    assert protocol.EFFECTS["follow"] == 4
    assert protocol.EFFECTS["sync fade"] == 21
    assert protocol.EFFECTS["roll"] == 25
    assert protocol.EFFECTS["flame"] == 27
    assert len(protocol.EFFECT_NAMES) == 24


# Captured 2026-12-11 from the app's demo folder and editor (back controller).
DEMO = {
    "follow": ("aaf6040600 00ff03 00000000 ff000000 00ff0000 0000ff00 a8", {}),
    "roll": ("aaf6190800 00ff05 00000000 ff000000 0000ff00 eeece100 ffff3a00 ff000000 67", {}),
    "flame": ("aaf61b0900 02ff06 00000000 ff1e0200 ffff3a00 ff000000 00afee00 0000ff00 eeece100 08",
              {"direction": 2}),
    "sync fade 2 on 1 off": ("aaf6150501 21ff02 00000000 ff000000 00ff0000 32", {"on_off": (2, 1)}),
    "scroll left": ("aaf6050500 01ff02 00000000 ff000000 00ff0000 41", {"direction": 1}),
    "scroll out in": ("aaf6050500 04ff02 00000000 ff000000 00ff0000 f3", {"direction": 4}),
    "scroll bg blue": ("aaf6050500 00ff02 0000ff00 ff000000 00ff0000 10", {"background": (0, 0, 255, 0)}),
    "scroll bg green": ("aaf6050500 00ff02 00ff0000 ff000000 00ff0000 c8", {"background": (0, 255, 0, 0)}),
}


@pytest.mark.parametrize("name", DEMO)
def test_demo_frames(name):
    text, expected = DEMO[name]
    frame = bytes.fromhex(text.replace(" ", ""))
    assert protocol.verify(frame)
    pattern = protocol.Pattern.from_frame(frame)
    assert pattern.frames(frame[6])[1] == frame
    for key, value in expected.items():
        assert getattr(pattern, key) == value


def test_build_sync_fade_on_off():
    pattern = protocol.Pattern(
        ((255, 0, 0, 0), (0, 255, 0, 0)), effect=protocol.EFFECT_SYNC_FADE, speed=5,
        mode=protocol.ON_OFF_MODE, direction=protocol.on_off_byte(*protocol.parse_on_off("2 on 1 off")),
    )
    assert pattern.frames()[1].hex() == "aaf615050121ff0200000000ff00000000ff000032"
    with pytest.raises(ValueError):
        protocol.on_off_byte(4, 1)

