"""Translate the Gouly app's preset library (from mikemaat/ha-gouly) into patterns.

The library, `gouly_presets.json`, and ha-gouly's `gouly_custom_presets.json` sit in the Home
Assistant config folder; they are Gouly's content and never shipped with this integration.
Their presets are scenes for Gouly "Pro" controllers: zones along the string, each with one of
~150 effects, up to 3 colours or a palette, a width, speed and brightness. The GLMD901-1 plays
one repeating list of colours with one of 24 effects, so this is an approximation:

* the zone covering the most LEDs is used;
* its colours come from its palette when it has one, otherwise from its colour list;
* static-style effects repeat each colour `width` times (so "2 ON 2 OFF" stays 2 on, 2 off);
* Pro effects 141-162 are the classic effects renamed and map one to one; WLED-style effects
  are matched by name to the closest classic effect; speed 1-255 becomes 1-10.

This module does not import Home Assistant.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

from . import app_library, protocol

_LOGGER = logging.getLogger(__name__)

PRESETS_FILE = "gouly_presets.json"
CUSTOM_PRESETS_FILE = "gouly_custom_presets.json"
CUSTOM_FOLDER = "Custom"
MAX_SLOTS = protocol.MAX_COLOURS

# Gouly Pro effects 141-162 are the classic controller's own effects under other names (the
# Pro list keeps the classic order: Breathing, Gradual, Chase, Marquee, Flowing, Around, Star,
# Stack ... match Breathing, Gradual, Follow, Scroll, Stream, Encircle, Star, Layer ...).
_PRO_TO_CLASSIC: dict[int, int] = {
    0: 1, 87: 1, 88: 1,  # Static, Solid Pattern Tri, Solid Pattern
    141: 2, 142: 3, 143: 4, 144: 5, 145: 6, 146: 7, 147: 8, 148: 9,
    149: 19,  # Fireworks -> Burst
    150: 10,  # Ghost -> Phantom
    151: 13, 152: 14,
    153: 12,  # Wave -> Undulation
    154: 11,  # Pacman -> Pixel Chase
    155: 21,  # IsoFade -> Sync Fade
    156: 15,  # Gradient -> Spectrum
    157: 16, 158: 17, 159: 18,
    160: 20,  # Sway -> Drift
    161: 25, 162: 26,
}

# The rest of the Pro list is WLED's effects, which the classic controller doesn't have; each
# is matched by name to the closest classic effect (first match wins).
_WORDS: list[tuple[tuple[str, ...], int]] = [
    (("fire 2012", "fire flicker", "candle"), 27),  # Flame
    (("firework", "star burst", "popcorn"), 19),  # Burst
    (("strobe", "lightning", "blink", "glitch"), 18),  # Glitch
    (("flicker", "tv"), 17),  # Flicker
    (("twinkle", "sparkle", "glitter", "fairy", "spots"), 8),  # Star
    (("breath", "heart", "pulse"), 2),  # Breathing
    (("pacman",), 11),  # Pixel Chase
    (("chase", "running", "marquee", "theater", "railway", "traffic", "police"), 4),  # Follow
    (("scan", "sinelon", "meteor", "comet", "two dots", "bouncing", "juggle", "light house",
      "drip", "rain", "icu", "chun", "android"), 6),  # Stream
    (("wipe", "sweep", "loading", "percent", "tetrix", "stack"), 9),  # Layer
    (("wave", "sine", "sway", "oscillate", "ripple", "dancing", "pacifica", "lake"), 12),
    (("rainbow", "palette", "gradient", "colorful", "pride", "noise", "plasma", "aurora",
      "phased", "perlin", "flow", "stream", "saw", "bpm", "washing"), 5),  # Scroll
    (("fade", "blends", "dissolve", "dynamic", "random color", "sunrise"), 3),  # Gradual
]

# Pro effect names, copied from ha-gouly (only needed to pick an effect).
_NAMES: dict[int, str] = {
    0: "Static", 1: "Android", 2: "Aurora", 3: "Blends", 4: "Blink", 5: "Blink Rainbow",
    6: "Bouncing Balls", 7: "BPM", 8: "Breath", 9: "Candle", 10: "Candle Multi",
    11: "Chase Color", 12: "Running Color", 13: "Tricolor Chase", 14: "Chase Flash",
    15: "Chase Flash Random", 16: "Chase Rainbow", 17: "Chase Random", 18: "Chun Chun",
    19: "Colorful", 20: "Color Twinkle", 21: "Color Waves", 22: "Dancing Shadows",
    23: "Dissolve", 24: "Dissolve Random", 25: "Dynamic", 26: "Dynamic Smooth", 27: "Fade",
    28: "Fairy", 29: "Fairy Twinkle", 30: "Fill Noise", 31: "Fire 2012", 32: "Fire Flicker",
    33: "Fireworks 1d", 34: "Star Burst", 35: "Fireworks", 36: "Flow", 37: "Flow Stripe",
    38: "Glitter", 39: "Gradient", 40: "Halloween", 41: "Halloween Eyes", 42: "Heart Beat",
    43: "ICU", 44: "Juggle", 45: "Lake", 46: "Light House", 47: "Lightning",
    48: "Light Loading", 49: "Meteor Smooth", 50: "Meteor", 51: "Multi Comet", 52: "Noise 1",
    53: "Noise 2", 54: "Noise 3", 55: "Noise 4", 56: "Noise Pal", 57: "Oscillate",
    58: "Pacifica", 59: "Palette", 60: "Percent", 61: "Perlin Move", 62: "Phased",
    63: "Phased Noise", 64: "Plasma", 65: "Police", 66: "Popcorn", 67: "Pride 2015",
    68: "Railway", 69: "Rain", 70: "Rainbow Runner", 71: "Rainbow", 72: "Random Color",
    73: "Ripple", 74: "Ripple Rainbow", 75: "Running Dual", 76: "Running", 77: "Saw",
    78: "Dual Scan", 79: "Scan", 80: "Scanner", 81: "Dual Scanner", 82: "Sine",
    83: "Sinelon", 84: "Sinelon Dual", 85: "Sinelon Rainbow", 86: "Solid Glitter",
    87: "Solid Pattern Tri", 88: "Solid Pattern", 89: "Sparkle Dark", 90: "Hyper Sparkle",
    91: "Sparkle", 92: "Spots Fade", 93: "Spots", 94: "Stream", 95: "Stream2",
    96: "Strobe Mega", 97: "Strobe Rainbow", 98: "Strobe", 99: "Sunrise", 100: "Sweep Random",
    101: "Sweep", 102: "TV Simulator", 103: "Tetrix", 104: "Theater Chase Rainbow",
    105: "Theater Chase", 106: "Traffice Light", 107: "Tricolor Fade", 108: "Tricolor wipe",
    109: "Twinkle", 110: "Twinkle Cat", 111: "Twinkle Fox", 112: "Twinkle Up", 113: "Two Dots",
    114: "Washing Machine", 115: "Wavesins", 116: "Wipe Random", 117: "Wipe",
    141: "Breathing", 142: "Gradual", 143: "Chase", 144: "Marquee", 145: "Flowing",
    146: "Around", 147: "Star", 148: "Stack", 149: "Fireworks", 150: "Ghost",
    151: "Multi Pulse", 152: "Expanse", 153: "Wave", 154: "Pacman", 155: "IsoFade",
    156: "Gradient", 157: "Spotlight", 158: "Flicker", 159: "Glitch", 160: "Sway",
    161: "Roll", 162: "Extend",
}


def classic_effect(pro_effect: int) -> int:
    """The closest GLMD901-1 effect for a Gouly Pro effect id."""
    if pro_effect in _PRO_TO_CLASSIC:
        return _PRO_TO_CLASSIC[pro_effect]
    name = _NAMES.get(pro_effect, "").lower()
    for words, effect in _WORDS:
        if any(word in name for word in words):
            return effect
    return protocol.EFFECT_STATIC


def classic_speed(pro_speed: int) -> int:
    return max(protocol.SPEED_MIN, min(protocol.SPEED_MAX, round((pro_speed or 0) / 255 * 10)))


def _rgbw(colour: list, scale: float = 1.0) -> protocol.RGBW:
    """[R, G, B, warm white, cold white(, brightness)] -> (R, G, B, W).

    Cold white has no channel of its own here, so it is mixed into RGB.
    """
    values = [int(v) for v in colour] + [0] * 6
    r, g, b, ww, cw = values[:5]
    if len(colour) >= 6:
        scale *= values[5] / 255
    def clamp(v: float) -> int:
        return max(0, min(255, round(v * scale)))
    return (clamp(r + cw), clamp(g + cw), clamp(b + cw), clamp(ww))


def zone_to_pattern(zone: dict, palettes: dict[str, list]) -> protocol.Pattern:
    scale = zone.get("brightness", 255) / 255
    palette = zone.get("palette_colours")
    if palette is None and zone.get("palette"):
        palette = palettes.get(str(zone["palette"]))
    if palette:
        colours = [_rgbw(c, scale) for c in palette]
    else:
        raw = list(zone.get("colours") or [])
        effect_id = int(zone.get("effect", 0))
        if effect_id == 88:
            # Solid Pattern: foreground then background, and an "off" background is real.
            raw = raw[:2]
        elif effect_id == 87:
            raw = raw[:3]
        else:
            # Trailing unused colour slots are all zero; keep zeros between colours.
            while len(raw) > 1 and not any(raw[-1]):
                raw.pop()
        colours = [_rgbw(c, scale) for c in raw] or [(0, 0, 0, 0)]

    effect_id = int(zone.get("effect", 0))
    effect = classic_effect(effect_id)
    width = max(1, int(zone.get("width") or 1))
    if effect == protocol.EFFECT_STATIC and width > 1:
        colours = [c for c in colours for _ in range(width)]
    colours = colours[:MAX_SLOTS]

    return protocol.Pattern(
        colours=tuple(colours),
        effect=effect,
        speed=classic_speed(int(zone.get("speed", 128))),
        # Pro direction 1 is reversed; the classic "Left" is the reverse of the default.
        direction=1 if int(zone.get("direction") or 0) == 1 else 0,
    )


def preset_to_pattern(preset: dict, palettes: dict[str, list]) -> protocol.Pattern | None:
    zones = [z for z in preset.get("zones", []) if z.get("on", True)]
    if not zones:
        return None
    largest = max(zones, key=lambda z: int(z.get("end", 0)) - int(z.get("start", 0)))
    return zone_to_pattern(largest, palettes)


def load(config_dir: str) -> dict[str, dict[str, protocol.Pattern]]:
    """Folders of patterns from the Gouly files in the config folder, if any.

    The app's own library for these controllers (GOULY-DB_*.db) is used when it's there; the
    Gouly Pro library (gouly_presets.json) is translated only when it isn't.
    """
    folders: dict[str, dict[str, protocol.Pattern]] = {}
    palettes: dict[str, list] = {}

    app_db = app_library.find(config_dir)
    library_path = Path(config_dir) / PRESETS_FILE
    sources: list[tuple[str, list]] = []
    if app_db is None and library_path.is_file():
        try:
            data = json.loads(library_path.read_text(encoding="utf-8"))
            palettes = data.get("palettes", {}) or {}
            sources += sorted((data.get("folders") or {}).items())
        except (OSError, ValueError) as err:
            _LOGGER.warning("Couldn't read %s: %s", library_path, err)

    custom_path = Path(config_dir) / CUSTOM_PRESETS_FILE
    if custom_path.is_file():
        try:
            custom = json.loads(custom_path.read_text(encoding="utf-8"))
            if isinstance(custom, dict):
                custom = custom.get("presets", [])
            sources.insert(0, (CUSTOM_FOLDER, custom))
        except (OSError, ValueError) as err:
            _LOGGER.warning("Couldn't read %s: %s", custom_path, err)

    if app_db is not None:
        app_folders = app_library.load(app_db)
    else:
        app_folders = {}

    for folder, presets in sources:
        if not isinstance(presets, list):
            continue
        out: dict[str, protocol.Pattern] = {}
        seen: set[protocol.Pattern] = set()
        for preset in presets:
            try:
                pattern = preset_to_pattern(preset, palettes)
            except (KeyError, TypeError, ValueError) as err:
                _LOGGER.debug("Skipping preset %s / %s: %s", folder, preset.get("name"), err)
                continue
            if pattern is None or pattern in seen:
                continue
            seen.add(pattern)
            base = str(preset.get("name") or "Unnamed")
            name, count = base, 1
            while name in out:
                count += 1
                name = f"{base} ({count})"
            out[name] = pattern
        if out:
            folders.setdefault(folder, {}).update(out)
    for folder, patterns in app_folders.items():
        folders.setdefault(folder, {}).update(patterns)
    return folders
