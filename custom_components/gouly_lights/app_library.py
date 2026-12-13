"""Read the Gouly app's own pattern library for these controllers.

The Gouly Lighting app ships the library for "classic" controllers like the GLMD901-1 as an
SQLite file inside the app: `assets/GOULY-DB_06.db` in the APK (an APK is a zip). Copied into
the Home Assistant config folder, its patterns play exactly as the app sends them: the same
effects, colours, speed, direction and background. The file is Gouly's content and is never
shipped with this integration.

Tables used:
    GOULY_DEFAULT_FOLDER         Folder_Id, FOLDER_NAME, SORT_ID
    GOULY_DEFAULT_PATTERN        _id, FOLDER_ID, BUILDER_NAME, BACKGROUND_RED/GREEN/BLUE/WHITE,
                                 BACKGROUND_BRIGHT, ANIMATION, ANIMATION_SPEED, DIRECTION
    GOULY_DEFAULT_PATTERN_COLOR  BUILDER_ID, RED, GREEN, BLUE, WHITE, WHITETYPE, BRIGHT

Checked against the app's own sends of its "Demo Patterns" folder:
* ANIMATION is 0-based: the effect byte is ANIMATION + 1 (so 24-26 are Roll, Extend, Flame).
* ANIMATION_SPEED is either the app's 1-10 already, or 0-255 in older rows (230 was sent as 9,
  170 as 6).
* For Sync Fade, DIRECTION is the index of the "N on M off" option (0 = 1 on 1 off, ...,
  14 = 3 on 5 off).
* WHITETYPE 2 is warm white: only the W channel is sent (RGB there is just the app's swatch).
* BRIGHT (per colour) and BACKGROUND_BRIGHT scale the colour, as the app does.

Six of the seven demo patterns checked rebuild byte for byte. The exception is Extend, stored
with DIRECTION 1 but sent with direction 0, so some effects may number their directions
differently.

This module does not import Home Assistant.
"""

from __future__ import annotations

import logging
import sqlite3
from pathlib import Path

from . import protocol

_LOGGER = logging.getLogger(__name__)

DB_GLOB = "GOULY-DB_*.db"
WARM_WHITE = 2


def find(config_dir: str) -> Path | None:
    """The newest GOULY-DB_*.db in the config folder, if any."""
    files = sorted(Path(config_dir).glob(DB_GLOB))
    return files[-1] if files else None


def speed(value: int) -> int:
    value = int(value or 0)
    if value > protocol.SPEED_MAX:
        value = value * protocol.SPEED_MAX // 255
    return max(protocol.SPEED_MIN, min(protocol.SPEED_MAX, value))


def _scale(channels: tuple[int, int, int, int], bright: int) -> protocol.RGBW:
    return tuple(max(0, min(255, round(c * bright / 255))) for c in channels)  # type: ignore[return-value]


def colour(red: int, green: int, blue: int, white: int, white_type: int, bright: int) -> protocol.RGBW:
    if white_type == WARM_WHITE:
        red = green = blue = 0
    return _scale((red, green, blue, white), bright)


def to_pattern(row: sqlite3.Row, colours: list[protocol.RGBW]) -> protocol.Pattern:
    effect = int(row["ANIMATION"]) + 1
    direction, mode = int(row["DIRECTION"] or 0), 0
    if effect == protocol.EFFECT_SYNC_FADE:
        index = max(0, min(protocol.ON_MAX * protocol.OFF_MAX - 1, direction))
        on, off = divmod(index, protocol.OFF_MAX)
        mode, direction = protocol.ON_OFF_MODE, protocol.on_off_byte(on + 1, off + 1)
    background = _scale(
        (row["BACKGROUND_RED"], row["BACKGROUND_GREEN"], row["BACKGROUND_BLUE"], row["BACKGROUND_WHITE"]),
        int(row["BACKGROUND_BRIGHT"]),
    )
    return protocol.Pattern(
        colours=tuple(colours[: protocol.MAX_COLOURS]) or ((0, 0, 0, 0),),
        effect=effect,
        speed=speed(row["ANIMATION_SPEED"]),
        direction=direction,
        background=background,
        mode=mode,
    )


def _clean(name: str | bytes | None) -> str:
    if isinstance(name, bytes):  # a few names are stored as blobs
        name = name.decode("utf-8", "ignore")
    return (name or "").replace("\x00", "").strip() or "Unnamed"


def load(path: Path) -> dict[str, dict[str, protocol.Pattern]]:
    """Folders of patterns, in the app's order. Patterns in hidden folders are left out."""
    folders: dict[str, dict[str, protocol.Pattern]] = {}
    try:
        db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    except sqlite3.Error as err:
        _LOGGER.warning("Couldn't open %s: %s", path, err)
        return folders
    try:
        db.row_factory = sqlite3.Row
        colours: dict[int, list[protocol.RGBW]] = {}
        for c in db.execute("SELECT * FROM GOULY_DEFAULT_PATTERN_COLOR ORDER BY BUILDER_ID, ID"):
            colours.setdefault(c["BUILDER_ID"], []).append(
                colour(c["RED"], c["GREEN"], c["BLUE"], c["WHITE"], c["WHITETYPE"], c["BRIGHT"])
            )
        names = {
            f["Folder_Id"]: _clean(f["FOLDER_NAME"])
            for f in db.execute("SELECT * FROM GOULY_DEFAULT_FOLDER ORDER BY SORT_ID, Folder_Id")
        }
        for folder in names.values():
            folders.setdefault(folder, {})
        for row in db.execute("SELECT * FROM GOULY_DEFAULT_PATTERN ORDER BY FOLDER_ID, _id"):
            folder = names.get(row["FOLDER_ID"])
            if folder is None:
                continue
            try:
                pattern = to_pattern(row, colours.get(row["_id"], []))
            except (TypeError, ValueError) as err:
                _LOGGER.debug("Skipping pattern %s: %s", row["_id"], err)
                continue
            out = folders[folder]
            base = _clean(row["BUILDER_NAME"])
            name, count = base, 1
            while name in out:
                count += 1
                name = f"{base} ({count})"
            out[name] = pattern
    except sqlite3.Error as err:
        _LOGGER.warning("Couldn't read %s: %s", path, err)
    finally:
        db.close()
    return {folder: patterns for folder, patterns in folders.items() if patterns}
