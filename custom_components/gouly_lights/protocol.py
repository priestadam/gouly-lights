"""The GLMD901-1 ("classic" Gouly / X-Lights) command set, sent over Tuya DP 101.

Decoded from Gouly app Wi-Fi traffic. This module does not import Home Assistant.

Every frame is: AA <command> <payload...> <crc>, where crc is CRC-8/MAXIM over every byte
before it. The controller answers with BB <command> ... frames on the same DP.

Known frames:
    AA FC 00*8 crc                       state query -> BB FC <on> <brightness> <...>
    AA F1 01 00*7 crc                    sent before a pattern (start)
    AA F6 <pattern>                      the pattern itself (see `pattern_frame`)
    AA E5 00*8 crc                       sent after a pattern (apply / save)
"""

from __future__ import annotations

import base64
import re
from dataclasses import dataclass, field

DP_SWITCH = "20"
DP_TRANSPARENT = "101"

HEADER = 0xAA
REPLY = 0xBB

CMD_QUERY = 0xFC
CMD_START = 0xF1
CMD_PATTERN = 0xF6
CMD_APPLY = 0xE5

SHORT_LEN = 11

EFFECT_STATIC = 0x01
EFFECT_FADE = 0x03
EFFECT_FOLLOW = 0x04
EFFECT_STAR = 0x08
EFFECT_CHASE = 0x0B
EFFECT_PACMAN = EFFECT_CHASE
EFFECT_SYNC_FADE = 0x15

# The app's 24 effects and the byte each one sends, all confirmed from app captures
# (2026-12-11). The bytes follow the list order up to Sync Fade, then skip 22-24.
EFFECT_NAMES: dict[int, str] = {
    1: "Static", 2: "Breathing", 3: "Gradual", 4: "Follow", 5: "Scroll", 6: "Stream",
    7: "Encircle", 8: "Star", 9: "Layer", 10: "Phantom", 11: "Pixel Chase",
    12: "Undulation", 13: "Multi Pulse", 14: "Expanse", 15: "Spectrum", 16: "Spotlight",
    17: "Flicker", 18: "Glitch", 19: "Burst", 20: "Drift", 21: "Sync Fade", 25: "Roll",
    26: "Extend", 27: "Flame",
}

# Names for the set_pattern action: the app's names in lower case, plus the early aliases.
EFFECTS: dict[str, int] = {name.lower(): effect for effect, name in EFFECT_NAMES.items()}
EFFECTS.update({"fade": EFFECT_FADE, "chase": EFFECT_CHASE, "effect 4": EFFECT_FOLLOW})

# The editor's Direction setting (frame byte 5).
DIRECTIONS: dict[int, str] = {
    0: "Right", 1: "Left", 2: "Mid to side", 3: "Side to mid", 4: "Out in",
}
DIRECTION_IDS: dict[str, int] = {name.lower(): d for d, name in DIRECTIONS.items()}

# Sync Fade's "N on M off" option: byte 4 = 1, byte 5 = (on << 4) | off.
ON_OFF_MODE = 0x01
ON_MAX = 3
OFF_MAX = 5


def on_off_byte(on: int, off: int) -> int:
    if not (1 <= on <= ON_MAX and 1 <= off <= OFF_MAX):
        raise ValueError(f"on must be 1-{ON_MAX} and off 1-{OFF_MAX}")
    return (on << 4) | off


def parse_on_off(text: str) -> tuple[int, int]:
    """'2-1', '2 on 1 off' or '2/1' -> (2, 1)."""
    numbers = [int(n) for n in re.findall(r"\d+", text)]
    if len(numbers) != 2:
        raise ValueError(f"expected two numbers like '2-1', got {text!r}")
    on_off_byte(*numbers)
    return numbers[0], numbers[1]


# The app allows up to 16 colours ("layers") per pattern.
MAX_COLOURS = 16

SPEED_MIN = 1
SPEED_MAX = 10

RGBW = tuple[int, int, int, int]


def crc8_maxim(data: bytes) -> int:
    crc = 0
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ 0x8C if crc & 1 else crc >> 1
    return crc


def with_crc(body: bytes) -> bytes:
    return body + bytes([crc8_maxim(body)])


def short_frame(command: int, payload: bytes = b"") -> bytes:
    """A fixed 11-byte frame: AA cmd payload, zero padded, crc."""
    body = bytes([HEADER, command]) + payload
    body = body.ljust(SHORT_LEN - 1, b"\x00")
    return with_crc(body)


def verify(frame: bytes) -> bool:
    return len(frame) >= 3 and crc8_maxim(frame[:-1]) == frame[-1]


def encode_dp(frame: bytes) -> str:
    return base64.b64encode(frame).decode()


def decode_dp(value: str) -> bytes:
    try:
        return base64.b64decode(value, validate=True)
    except (ValueError, TypeError) as err:
        raise ValueError(f"not base64: {value!r}") from err


def query() -> bytes:
    return short_frame(CMD_QUERY)


def start() -> bytes:
    return short_frame(CMD_START, b"\x01")


def apply() -> bytes:
    return short_frame(CMD_APPLY)


def _byte(value: int, name: str) -> int:
    if not 0 <= int(value) <= 255:
        raise ValueError(f"{name} must be 0-255, got {value}")
    return int(value)


def pattern_frame(
    colours: list[RGBW],
    *,
    effect: int = EFFECT_STATIC,
    speed: int = 0x04,
    mode: int = 0x00,
    direction: int = 0x00,
    brightness: int = 255,
    background: RGBW = (0, 0, 0, 0),
) -> bytes:
    """AA F6 <effect> <speed> <mode> <direction> <brightness> <N> <BG rgbw> <N x RGBW> <crc>.

    `speed` is 1-10 (the app's 10%-100%); static patterns ignore it. `direction` is one of
    DIRECTIONS, except with Sync Fade's on/off option, where `mode` is 1 and `direction`
    holds (on << 4) | off. `background` is the editor's BG colour. Warm white is the W
    channel only.
    """
    if not 1 <= len(colours) <= 255:
        raise ValueError("a pattern needs 1-255 colours")
    if len(background) != 4:
        raise ValueError("background must be [r, g, b, w]")
    body = bytearray(
        [
            HEADER,
            CMD_PATTERN,
            _byte(effect, "effect"),
            _byte(speed, "speed"),
            _byte(mode, "mode"),
            _byte(direction, "direction"),
            _byte(brightness, "brightness"),
            len(colours),
        ]
    )
    body += bytes(_byte(c, "background channel") for c in background)
    for colour in colours:
        if len(colour) != 4:
            raise ValueError(f"colour {colour} must be [r, g, b, w]")
        body += bytes(_byte(c, "colour channel") for c in colour)
    return with_crc(bytes(body))


@dataclass(frozen=True)
class Pattern:
    """Everything needed to send a pattern, so it can be re-sent at another brightness."""

    colours: tuple[RGBW, ...]
    effect: int = EFFECT_STATIC
    speed: int = 0x04
    direction: int = 0x00
    background: RGBW = (0, 0, 0, 0)
    mode: int = 0x00

    @property
    def on_off(self) -> tuple[int, int] | None:
        """Sync Fade's (on, off) option, or None."""
        if self.mode != ON_OFF_MODE:
            return None
        return self.direction >> 4, self.direction & 0x0F

    def frames(self, brightness: int = 255) -> list[bytes]:
        """The full sequence the app sends: start, pattern, apply."""
        return [
            start(),
            pattern_frame(
                list(self.colours),
                effect=self.effect,
                speed=self.speed,
                mode=self.mode,
                direction=self.direction,
                brightness=brightness,
                background=self.background,
            ),
            apply(),
        ]

    @classmethod
    def from_frame(cls, frame: bytes) -> Pattern:
        """Parse an AA F6 frame (e.g. one captured from the app)."""
        if not verify(frame) or frame[0] != HEADER or frame[1] != CMD_PATTERN:
            raise ValueError("not a valid AA F6 frame")
        count = frame[7]
        colours_raw = frame[12:-1]
        if len(colours_raw) != count * 4:
            raise ValueError(f"expected {count} colours, got {len(colours_raw)} bytes")
        colours = tuple(
            tuple(colours_raw[i : i + 4]) for i in range(0, len(colours_raw), 4)
        )
        return cls(
            colours=colours,  # type: ignore[arg-type]
            effect=frame[2],
            speed=frame[3],
            mode=frame[4],
            direction=frame[5],
            background=tuple(frame[8:12]),  # type: ignore[arg-type]
        )


W100: RGBW = (0, 0, 0, 255)
W10: RGBW = (0, 0, 0, 26)
OFF: RGBW = (0, 0, 0, 0)

# Built-in patterns, shown as the light's effects.
PATTERNS: dict[str, Pattern] = {
    "Warm standard (1 bright, 3 dim)": Pattern((W100, W10, W10, W10)),
    "Warm white, all": Pattern((W100,)),
    "Warm 2 on 2 off": Pattern((W100, W100, OFF, OFF)),
    "Warm 1 on 1 off": Pattern((W100, OFF), speed=0x05),
    "Pac-Man green": Pattern(
        ((0, 255, 0, 0), (71, 168, 131, 0), (0, 201, 46, 0)),
        effect=EFFECT_CHASE,
        speed=0x08,
        direction=0x04,
        background=(0, 8, 0, 0),
    ),
    "Christmas vintage": Pattern(
        ((255, 163, 0, 0), (0, 127, 0, 0), (17, 93, 255, 0), (255, 7, 0, 0)), speed=0x09
    ),
    "Red/green/white fade": Pattern(
        ((255, 0, 0, 0), (0, 255, 0, 0), (255, 255, 255, 255)), effect=EFFECT_FADE, speed=0x07
    ),
    "Star white": Pattern(
        ((255, 255, 255, 0),) * 4,
        effect=EFFECT_STAR,
        speed=0x0A,
        background=(0x60, 0x6C, 0x67, 0x0B),
    ),
    "Star red/green/white": Pattern(
        ((0, 254, 0, 0), (255, 0, 0, 0), (255, 255, 255, 255)), effect=EFFECT_STAR, speed=0x09
    ),
    "Pixel chase green/red": Pattern(
        ((0, 255, 0, 0),) * 2 + ((255, 0, 0, 0),) * 4,
        effect=EFFECT_CHASE,
        speed=0x09,
        direction=0x04,
    ),
}


@dataclass
class StateUpdate:
    is_on: bool | None = None
    brightness: int | None = None
    report: bytes | None = None
    echoed: bytes | None = field(default=None)

    def __bool__(self) -> bool:
        return self.is_on is not None or self.brightness is not None or self.report is not None


def parse_frame(frame: bytes) -> StateUpdate:
    """Read what we understand from a controller frame."""
    update = StateUpdate()
    if len(frame) < 4:
        return update
    if frame[0] == REPLY and frame[1] == CMD_QUERY:
        update.report = frame
        update.is_on = bool(frame[2])
        update.brightness = frame[3]
    elif frame[0] == HEADER:
        update.echoed = frame
    return update


def parse_dps(dps: dict) -> StateUpdate:
    update = StateUpdate()
    raw = dps.get(DP_TRANSPARENT)
    if isinstance(raw, str):
        try:
            update = parse_frame(decode_dp(raw))
        except ValueError:
            pass
    switch = dps.get(DP_SWITCH)
    if isinstance(switch, bool):
        update.is_on = switch
    return update
