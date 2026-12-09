"""A Pattern dropdown for each controller, mirroring its light's effect."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.const import ATTR_ENTITY_ID
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import GoulyLightsConfigEntry
from .const import CONF_DEVICE_ID, DOMAIN, device_info
from .patterns import PatternLibrary


async def async_setup_entry(
    hass: HomeAssistant,
    entry: GoulyLightsConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities([PatternSelect(entry, hass.data[DOMAIN])])


class PatternSelect(SelectEntity):
    _attr_has_entity_name = True
    _attr_translation_key = "pattern"
    _attr_icon = "mdi:led-strip-variant"
    _attr_should_poll = False

    def __init__(self, entry: GoulyLightsConfigEntry, library: PatternLibrary) -> None:
        self._library = library
        self._connection = entry.runtime_data
        self._device_id = entry.data[CONF_DEVICE_ID]
        self._attr_unique_id = f"{self._device_id}_pattern"
        self._attr_device_info = device_info(entry)

    @property
    def available(self) -> bool:
        return self._connection.available

    @property
    def options(self) -> list[str]:
        return self._library.names

    @property
    def current_option(self) -> str | None:
        light = self._connection.light
        return light.effect if light is not None else None

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self._library.add_listener(self.async_write_ha_state))
        self.async_on_remove(self._connection.add_listener(self._on_connection))
        self._connection.pattern_listeners.append(self.async_write_ha_state)
        self.async_on_remove(
            lambda: self._connection.pattern_listeners.remove(self.async_write_ha_state)
        )

    def _on_connection(self, _update) -> None:
        self.hass.loop.call_soon_threadsafe(self.async_write_ha_state)

    async def async_select_option(self, option: str) -> None:
        light = self._connection.light
        if light is None or light.entity_id is None:
            return
        await self.hass.services.async_call(
            "light", "turn_on", {ATTR_ENTITY_ID: light.entity_id, "effect": option}, blocking=True
        )
