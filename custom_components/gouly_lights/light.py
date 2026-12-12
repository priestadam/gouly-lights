"""The light entity for a Gouly GLMD901-1 controller."""

from __future__ import annotations

import logging
import dataclasses
from typing import Any

from homeassistant.components.light import (
    ATTR_BRIGHTNESS,
    ATTR_EFFECT,
    ATTR_RGBW_COLOR,
    ColorMode,
    LightEntity,
    LightEntityFeature,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from . import GoulyLightsConfigEntry, protocol
from .const import CONF_DEVICE_ID, DOMAIN, MANUFACTURER, MODEL
from .patterns import PatternLibrary

_LOGGER = logging.getLogger(__name__)

DEFAULT_PATTERN = "Warm standard (1 bright, 3 dim)"


async def async_setup_entry(
    hass: HomeAssistant,
    entry: GoulyLightsConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities([GoulyLight(entry, hass.data[DOMAIN])])


class GoulyLight(LightEntity, RestoreEntity):
    """One controller and its whole pixel string, as a light whose effects are patterns."""

    _attr_has_entity_name = True
    _attr_name = None
    _attr_should_poll = False
    _attr_color_mode = ColorMode.RGBW
    _attr_supported_color_modes = {ColorMode.RGBW}
    _attr_supported_features = LightEntityFeature.EFFECT

    def __init__(self, entry: GoulyLightsConfigEntry, library: PatternLibrary) -> None:
        self._connection = entry.runtime_data
        self._library = library
        device_id = entry.data[CONF_DEVICE_ID]
        self._attr_unique_id = device_id
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, device_id)},
            name=entry.title,
            manufacturer=MANUFACTURER,
            model=MODEL,
        )
        self._attr_is_on = None
        self._attr_brightness = None
        self._attr_effect = None
        # The pattern HA last sent; brightness changes re-send it at the new level.
        self._pattern: protocol.Pattern | None = None
        entry.runtime_data.light = self

    @property
    def available(self) -> bool:
        return self._connection.available

    @property
    def effect_list(self) -> list[str]:
        names = self._library.names
        # A library pattern isn't in the list (there are hundreds); show it while it plays.
        if self._attr_effect and self._attr_effect not in names:
            return [*names, self._attr_effect]
        return names

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        pattern = self._pattern
        return {
            "speed": self.speed,
            "pattern_effect": _effect_name(pattern.effect) if pattern else None,
            "pattern_colours": [list(c) for c in pattern.colours] if pattern else None,
            "pattern_direction": _direction_name(pattern) if pattern else None,
            "pattern_background": list(pattern.background) if pattern else None,
            "pattern_on_off": "{}-{}".format(*pattern.on_off) if pattern and pattern.on_off else None,
            "last_report": self._connection.last_report,
            "last_frame": self._connection.last_frame,
        }

    async def async_added_to_hass(self) -> None:
        if (last := await self.async_get_last_state()) is not None:
            name = last.attributes.get(ATTR_EFFECT)
            if name and (pattern := self._library.get(name)) is not None:
                self._attr_effect = name
                self._pattern = pattern
        self._attr_is_on = self._connection.is_on
        self._attr_brightness = self._connection.brightness
        self.async_on_remove(self._connection.add_listener(self._on_update))
        # Ask again in case the first report came before this entity existed.
        self._connection.request_state()
        self.async_on_remove(self._library.add_listener(self.async_write_ha_state))
        for listener in list(self._connection.pattern_listeners):
            listener()

    def _on_update(self, update: protocol.StateUpdate | None) -> None:
        """Called from the connection thread."""
        if update is not None:
            if update.is_on is not None:
                self._attr_is_on = update.is_on
            if update.brightness is not None:
                self._attr_brightness = update.brightness
        self.hass.loop.call_soon_threadsafe(self._write)

    @callback
    def _write(self) -> None:
        if self.hass is not None:
            self.async_write_ha_state()

    @property
    def rgbw_color(self) -> tuple[int, int, int, int] | None:
        """The first colour of the current pattern."""
        if self._pattern is None:
            return None
        return tuple(self._pattern.colours[0])  # type: ignore[return-value]

    async def async_turn_on(self, **kwargs: Any) -> None:
        brightness = kwargs.get(ATTR_BRIGHTNESS)
        effect = kwargs.get(ATTR_EFFECT)
        rgbw = kwargs.get(ATTR_RGBW_COLOR)

        if not self.is_on:
            self._connection.set_power(True)

        if effect is not None:
            pattern = self._library.get(effect)
            if pattern is None:
                raise ValueError(f"Unknown pattern: {effect}")
            self.apply_pattern(pattern, effect, brightness)
        elif rgbw is not None:
            # One colour on every pixel.
            self.apply_pattern(protocol.Pattern((tuple(int(c) for c in rgbw),)), None, brightness)
        elif brightness is not None:
            if self._pattern is None:
                self._pattern = self._library.get(DEFAULT_PATTERN)
                self._attr_effect = DEFAULT_PATTERN
            self.apply_pattern(self._pattern, self._attr_effect, brightness)

        self._attr_is_on = True
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs: Any) -> None:
        self._connection.set_power(False)
        self._attr_is_on = False
        self.async_write_ha_state()

    @property
    def speed(self) -> int | None:
        return self._pattern.speed if self._pattern is not None else None

    @callback
    def set_speed(self, speed: int) -> None:
        """Re-send the current pattern at a new speed."""
        if self._pattern is None:
            return
        pattern = dataclasses.replace(self._pattern, speed=int(speed))
        self.apply_pattern(pattern, self._attr_effect)

    @callback
    def apply_pattern(
        self, pattern: protocol.Pattern, name: str | None, brightness: int | None = None
    ) -> None:
        if brightness is None:
            brightness = self._attr_brightness or 255
        brightness = max(1, min(255, int(brightness)))
        self._pattern = pattern
        self._attr_effect = name
        self._attr_brightness = brightness
        self._connection.send_frames(pattern.frames(brightness))
        self.async_write_ha_state()
        for listener in list(self._connection.pattern_listeners):
            listener()


def _effect_name(effect: int) -> str:
    return protocol.EFFECT_NAMES.get(effect, f"Effect {effect}").lower()


def _direction_name(pattern: protocol.Pattern) -> str | None:
    if pattern.on_off:
        return None
    return protocol.DIRECTIONS.get(pattern.direction, str(pattern.direction))
