"""A Speed slider that re-sends the current pattern at a new speed."""

from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import GoulyLightsConfigEntry, protocol
from .const import CONF_DEVICE_ID, DOMAIN


async def async_setup_entry(
    hass: HomeAssistant,
    entry: GoulyLightsConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities([SpeedNumber(entry)])


class SpeedNumber(NumberEntity):
    _attr_has_entity_name = True
    _attr_translation_key = "speed"
    _attr_icon = "mdi:speedometer"
    _attr_should_poll = False
    _attr_native_min_value = protocol.SPEED_MIN
    _attr_native_max_value = protocol.SPEED_MAX
    _attr_native_step = 1
    _attr_mode = NumberMode.SLIDER

    def __init__(self, entry: GoulyLightsConfigEntry) -> None:
        self._connection = entry.runtime_data
        device_id = entry.data[CONF_DEVICE_ID]
        self._attr_unique_id = f"{device_id}_speed"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, device_id)})

    @property
    def available(self) -> bool:
        return self._connection.available and self._connection.light is not None

    @property
    def native_value(self) -> int | None:
        light = self._connection.light
        return light.speed if light is not None else None

    async def async_added_to_hass(self) -> None:
        self._connection.pattern_listeners.append(self._changed)
        self.async_on_remove(lambda: self._connection.pattern_listeners.remove(self._changed))
        self.async_on_remove(self._connection.add_listener(self._on_connection))

    @callback
    def _changed(self) -> None:
        self.async_write_ha_state()

    def _on_connection(self, _update) -> None:
        self.hass.loop.call_soon_threadsafe(self.async_write_ha_state)

    async def async_set_native_value(self, value: float) -> None:
        light = self._connection.light
        if light is not None:
            light.set_speed(int(value))
