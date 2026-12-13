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
    assert oilers.effect == protocol.EFFECT_CHASE
    assert oilers.speed == 10 and oilers.direction == 0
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
    effect = library_import.classic_effect
    names = protocol.EFFECT_NAMES
    # Pro 141-162 are the classic effects renamed.
    assert names[effect(141)] == "Breathing"
    assert names[effect(143)] == "Follow"        # Chase
    assert names[effect(148)] == "Layer"         # Stack
    assert names[effect(150)] == "Phantom"       # Ghost
    assert names[effect(154)] == "Pixel Chase"   # Pacman
    assert names[effect(155)] == "Sync Fade"     # IsoFade
    assert names[effect(161)] == "Roll"
    assert names[effect(162)] == "Extend"
    # WLED-style effects by name.
    assert names[effect(27)] == "Gradual"        # Fade
    assert names[effect(105)] == "Follow"        # Theater Chase
    assert names[effect(31)] == "Flame"          # Fire 2012
    assert names[effect(109)] == "Star"          # Twinkle
    assert effect(88) == protocol.EFFECT_STATIC
    # Every Pro effect lands on a real classic effect.
    for pro in library_import._NAMES:
        assert effect(pro) in names


def _app_db(path):
    """A tiny GOULY-DB file in the app's schema, with rows copied from the app's Demo folder."""
    import sqlite3
    db = sqlite3.connect(path)
    db.executescript("""
    CREATE TABLE GOULY_DEFAULT_FOLDER (Folder_Id integer, FOLDER_NAME TEXT, FOLDER_ICON integer NOT NULL, SORT_ID INTEGER);
    CREATE TABLE GOULY_DEFAULT_PATTERN (_id INTEGER, FOLDER_ID INTEGER NOT NULL, BUILDER_NAME TEXT,
      BACKGROUND_RED INTEGER NOT NULL, BACKGROUND_GREEN INTEGER NOT NULL, BACKGROUND_BLUE INTEGER NOT NULL,
      BACKGROUND_WHITE INTEGER NOT NULL, ANIMATION INTEGER NOT NULL, ANIMATION_SPEED INTEGER NOT NULL,
      DIRECTION INTEGER NOT NULL, BRIGHTNESS INTEGER NOT NULL, WHITETYPE INTEGER NOT NULL, FAVS integer NOT NULL DEFAULT 0,
      DOWNLOAD_ID text, BACKGROUND_BRIGHT integer NOT NULL DEFAULT 255, BACKGROUND_COLD_WHITE integer NOT NULL DEFAULT 0);
    CREATE TABLE GOULY_DEFAULT_PATTERN_COLOR (ID INTEGER PRIMARY KEY AUTOINCREMENT, BUILDER_ID INTEGER NOT NULL,
      RED INTEGER NOT NULL, GREEN INTEGER NOT NULL, BLUE INTEGER NOT NULL, WHITE INTEGER NOT NULL,
      WHITETYPE INTEGER NOT NULL, BRIGHT integer NOT NULL DEFAULT 255, COLD_WHITE integer NOT NULL DEFAULT 0);
    INSERT INTO GOULY_DEFAULT_FOLDER VALUES (40, 'Demo Patterns', 40, 11), (1, 'Architectural W', 1, 1);
    INSERT INTO GOULY_DEFAULT_PATTERN VALUES
      (851, 40, 'Chase'||char(0)||char(0), 0,0,0,0, 3, 170, 0, 255, 0, 0, NULL, 255, 0),
      (865, 40, 'Glitch', 255,0,1,0, 17, 244, 0, 255, 0, 0, NULL, 255, 0),
      (1153, 40, 'Roll', 0,0,0,0, 24, 8, 0, 255, 0, 0, NULL, 0, 0),
      (1155, 40, 'Flame', 0,0,0,0, 26, 9, 2, 255, 0, 0, NULL, 0, 0),
      (1200, 40, 'Fade', 0,0,0,0, 20, 5, 5, 255, 0, 0, NULL, 0, 0),
      (1480, 1, '1 ON 1OFF', 0,0,0,0, 0, 5, 0, 0, 0, 0, NULL, 255, 0),
      (9999, 77, 'Hidden', 0,0,0,0, 0, 5, 0, 0, 0, 0, NULL, 255, 0);
    INSERT INTO GOULY_DEFAULT_PATTERN_COLOR (BUILDER_ID, RED, GREEN, BLUE, WHITE, WHITETYPE, BRIGHT) VALUES
      (851,255,0,0,0,0,255),(851,0,255,0,0,0,255),(851,0,0,255,0,0,255),
      (865,255,0,0,0,0,255),
      (1153,255,0,0,0,0,255),(1153,0,0,255,0,0,255),(1153,238,236,225,0,0,255),(1153,255,255,58,0,0,255),(1153,255,0,0,0,0,255),
      (1155,255,30,2,0,0,255),(1155,255,255,58,0,0,255),(1155,255,0,0,0,0,255),(1155,0,175,238,0,0,255),(1155,0,0,255,0,0,255),(1155,238,236,225,0,0,255),
      (1200,255,0,0,0,0,255),(1200,0,255,0,0,0,87),
      (1480,248,241,190,255,2,255),(1480,0,0,0,0,0,255),
      (9999,255,0,0,0,0,255);
    """)
    db.commit()
    db.close()


# The same patterns as the app sent them (2026-12-11 captures).
APP_SENDS = {
    "Chase": "aaf6040600 00ff03 00000000 ff000000 00ff0000 0000ff00 a8",
    "Glitch": "aaf6120900 00ff01 ff000100 ff000000 1e",
    "Roll": "aaf6190800 00ff05 00000000 ff000000 0000ff00 eeece100 ffff3a00 ff000000 67",
    "Flame": "aaf61b0900 02ff06 00000000 ff1e0200 ffff3a00 ff000000 00afee00 0000ff00 eeece100 08",
}


def test_app_library(tmp_path):
    _app_db(tmp_path / "GOULY-DB_06.db")
    # The Pro library is ignored when the app's own library is there.
    (tmp_path / "gouly_presets.json").write_text(json.dumps(LIBRARY))
    folders = library_import.load(str(tmp_path))
    assert list(folders) == ["Architectural W", "Demo Patterns"]
    demo = folders["Demo Patterns"]
    for name, text in APP_SENDS.items():
        assert demo[name].frames()[1] == bytes.fromhex(text.replace(" ", "")), name
    # Sync Fade: direction is the on/off option's index (5 = 2 on 1 off); BRIGHT scales.
    fade = demo["Fade"]
    assert fade.effect == protocol.EFFECT_SYNC_FADE and fade.on_off == (2, 1)
    assert fade.colours == ((255, 0, 0, 0), (0, 87, 0, 0))
    # Warm white is the W channel only.
    assert folders["Architectural W"]["1 ON 1OFF"].colours == ((0, 0, 0, 255), (0, 0, 0, 0))
