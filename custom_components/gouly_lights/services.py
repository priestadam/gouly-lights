"""Actions: set_pattern, delete_pattern and send_frame."""

from __future__ import annotations

import base64
import binascii

import voluptuous as vol

from homeassistant.const import ATTR_ENTITY_ID
from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv, entity_registry as er

from . import protocol
from .const import DOMAIN

COLOUR = vol.All(vol.Length(min=4, max=4), [vol.All(vol.Coerce(int), vol.Range(0, 255))])
_HEX_BACKGROUND = vol.All(cv.string, vol.Match(r"^\s*#?\s*([0-9a-fA-F]{2}\s*){3,4}$"))

SET_PATTERN_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_ENTITY_ID): cv.entity_ids,
        vol.Required("colours"): vol.All(
            cv.ensure_list, vol.Length(min=1, max=protocol.MAX_COLOURS), [COLOUR]
        ),
        vol.Optional("brightness"): vol.All(vol.Coerce(int), vol.Range(1, 255)),
        vol.Optional("save_as"): cv.string,
        vol.Optional("effect", default="static"): vol.All(vol.Lower, vol.In(list(protocol.EFFECTS))),
        vol.Optional("speed", default=5): vol.All(
            vol.Coerce(int), vol.Range(protocol.SPEED_MIN, protocol.SPEED_MAX)
        ),
        vol.Optional("direction", default="right"): vol.All(
            vol.Lower, vol.In(list(protocol.DIRECTION_IDS))
        ),
        vol.Optional("background"): vol.Any(COLOUR, _HEX_BACKGROUND),
        vol.Optional("on_off"): cv.string,
        # Before 0.7 the background was "params" (4 hex bytes).
        vol.Optional("params"): _HEX_BACKGROUND,
    }
)

DELETE_PATTERN_SCHEMA = vol.Schema({vol.Required("name"): cv.string})

SEND_FRAME_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_ENTITY_ID): cv.entity_ids,
        vol.Required("frames"): vol.All(cv.ensure_list, [cv.string]),
        vol.Optional("add_crc", default=False): cv.boolean,
    }
)


@callback
def async_register_services(hass: HomeAssistant) -> None:
    if hass.services.has_service(DOMAIN, "set_pattern"):
        return

    def _lights(call: ServiceCall) -> list:
        registry = er.async_get(hass)
        component = hass.data.get("entity_components", {}).get("light")
        lights = []
        for entity_id in call.data[ATTR_ENTITY_ID]:
            entry = registry.async_get(entity_id)
            if entry is None or entry.platform != DOMAIN or component is None:
                raise ServiceValidationError(f"{entity_id} is not a Gouly Lights light")
            entity = component.get_entity(entity_id)
            if entity is None:
                raise HomeAssistantError(f"{entity_id} isn't loaded")
            lights.append(entity)
        return lights

    async def set_pattern(call: ServiceCall) -> None:
        colours = tuple(tuple(c) for c in call.data["colours"])
        effect = protocol.EFFECTS[call.data["effect"]]
        mode, direction = 0, protocol.DIRECTION_IDS[call.data["direction"]]
        if call.data.get("on_off"):
            try:
                on, off = protocol.parse_on_off(call.data["on_off"])
            except ValueError as err:
                raise ServiceValidationError(str(err)) from err
            mode, direction = protocol.ON_OFF_MODE, protocol.on_off_byte(on, off)
        pattern = protocol.Pattern(
            colours=colours,  # type: ignore[arg-type]
            effect=effect,
            speed=call.data["speed"],
            direction=direction,
            background=_parse_background(call.data.get("background", call.data.get("params"))),
            mode=mode,
        )
        name = call.data.get("save_as")
        if name:
            await hass.data[DOMAIN].async_save(name, pattern)
        for light in _lights(call):
            light.apply_pattern(pattern, name, call.data.get("brightness"))

    async def delete_pattern(call: ServiceCall) -> None:
        if not await hass.data[DOMAIN].async_delete(call.data["name"]):
            raise ServiceValidationError(f"No saved pattern called {call.data['name']}")

    async def send_frame(call: ServiceCall) -> None:
        frames = [_parse_frame(text, call.data["add_crc"]) for text in call.data["frames"]]
        for light in _lights(call):
            light._connection.send_frames(frames)  # noqa: SLF001

    hass.services.async_register(DOMAIN, "set_pattern", set_pattern, SET_PATTERN_SCHEMA)
    hass.services.async_register(DOMAIN, "delete_pattern", delete_pattern, DELETE_PATTERN_SCHEMA)
    hass.services.async_register(DOMAIN, "send_frame", send_frame, SEND_FRAME_SCHEMA)


def _parse_frame(text: str, add_crc: bool) -> bytes:
    """Accept hex ("aa fc 00 ...") or base64 ("qvwAAA...")."""
    cleaned = text.replace(" ", "").replace(":", "")
    try:
        frame = bytes.fromhex(cleaned)
    except ValueError:
        try:
            frame = base64.b64decode(text, validate=True)
        except (binascii.Error, ValueError) as err:
            raise ServiceValidationError(f"Not hex or base64: {text}") from err
    if add_crc:
        frame = protocol.with_crc(frame)
    if not frame or frame[0] != protocol.HEADER or not protocol.verify(frame):
        raise ServiceValidationError(f"Frame must start with AA and end with a valid CRC: {text}")
    return frame


def _parse_background(value) -> protocol.RGBW:
    """[r, g, b, w], or hex like '#0000ff' / '0000ff00'."""
    if value is None:
        return (0, 0, 0, 0)
    if isinstance(value, list):
        return tuple(int(v) for v in value)  # type: ignore[return-value]
    raw = bytes.fromhex(value.replace(" ", "").lstrip("#"))
    return tuple(raw.ljust(4, b"\x00"))  # type: ignore[return-value]
