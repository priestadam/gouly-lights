"""Translating the Gouly app's preset library."""

import json

from custom_components.gouly_lights import library_import, protocol

LIBRARY = {
    "version": 1,
    "palettes": {"9": [[4, 30, 66, 0, 0, 255], [252, 76, 2, 0, 0, 255]]},
    "folders": {
        "Architectural WW": [
            {"name": "2 ON 2 OFF", "total": 800, "zones": [
                {"start": 0, "end": 799, "effect": 88, "speed": 128, "width": 2, "brightness": 255,
                 "direction": 0, "on": True, "colours": [[0, 0, 0, 255, 0], [0, 0, 0, 0, 0], [0, 0, 0, 0, 0]],
                 "palette": 0}]},
        ],
        "Edmonton Oilers": [
            {"name": "Oilers", "total": 800, "zones": [
                {"start": 0, "end": 99, "effect": 0, "speed": 10, "width": 1, "brightness": 255,
                 "direction": 0, "on": True, "colours": [[255, 0, 0, 0, 0], [0, 0, 0, 0, 0], [0, 0, 0, 0, 0]],
                 "palette": 0},
                {"start": 100, "end": 799, "effect": 154, "speed": 255, "width": 0, "brightness": 128,
                 "direction": 0, "on": True, "colours": [[0, 0, 0, 0, 0]] * 3, "palette": 9}]},
            {"name": "Oilers", "total": 800, "zones": [
                {"start": 0, "end": 799, "effect": 109, "speed": 51, "width": 0, "brightness": 255,
                 "direction": 0, "on": True, "colours": [[0, 0, 0, 0, 255], [4, 30, 66, 0, 0], [0, 0, 0, 0, 0]],
                 "palette": 0}]},
        ],
    },
}


def test_load(tmp_path):
    (tmp_path / "gouly_presets.json").write_text(json.dumps(LIBRARY))
    (tmp_path / "gouly_custom_presets.json").write_text(json.dumps({"version": 1, "presets": [
        {"name": "Maman WW", "total": 300, "zones": [
            {"start": 0, "end": 299, "effect": 88, "speed": 0, "width": 1, "brightness": 255, "direction": 0,
             "on": True, "colours": [[0, 0, 0, 255, 0], [0, 0, 0, 26, 0], [0, 0, 0, 0, 0]], "palette": 0}]}]}))
    folders = library_import.load(str(tmp_path))
    assert list(folders) == ["Custom", "Architectural WW", "Edmonton Oilers"]

    two_on = folders["Architectural WW"]["2 ON 2 OFF"]
    assert two_on.effect == protocol.EFFECT_STATIC
    assert two_on.colours == ((0, 0, 0, 255), (0, 0, 0, 255), (0, 0, 0, 0), (0, 0, 0, 0))

    # The bigger zone wins: Pac-Man with the palette at half brightness.
    oilers = folders["Edmonton Oilers"]["Oilers"]
    assert oilers.effect == protocol.EFFECT_CHASE and oilers.params == b"\x00\x08\x00\x00"
    assert oilers.speed == 10 and oilers.flags == 4
    assert oilers.colours == ((2, 15, 33, 0), (126, 38, 1, 0))

    # Same name, different scene: numbered. Cold white folds into RGB.
    twinkle = folders["Edmonton Oilers"]["Oilers (2)"]
    assert twinkle.effect == protocol.EFFECT_STAR and twinkle.speed == 2
    assert twinkle.colours == ((255, 255, 255, 0), (4, 30, 66, 0))

    assert folders["Custom"]["Maman WW"].colours == ((0, 0, 0, 255), (0, 0, 0, 26))
    # Every translated pattern builds a valid frame.
    for patterns in folders.values():
        for pattern in patterns.values():
            assert protocol.verify(pattern.frames()[1])


def test_no_files(tmp_path):
    assert library_import.load(str(tmp_path)) == {}


def test_effect_mapping():
    assert library_import.classic_effect(27) == protocol.EFFECT_FADE      # Fade
    assert library_import.classic_effect(141) == protocol.EFFECT_FADE     # Breathing
    assert library_import.classic_effect(147) == protocol.EFFECT_STAR     # Star
    assert library_import.classic_effect(105) == protocol.EFFECT_CHASE    # Theater Chase
    assert library_import.classic_effect(31) == protocol.EFFECT_STAR     # Fire 2012 -> flicker
    assert library_import.classic_effect(88) == protocol.EFFECT_STATIC
