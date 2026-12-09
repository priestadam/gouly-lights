"""A Pattern dropdown for each controller, mirroring its light's effect."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.const import ATTR_ENTITY_ID
from homeassistant.core import Event, EventStateChangedData, HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.event import async_track_state_change_event

from . import GoulyLightsConfigEntry
from .const import CONF_DEVICE_ID, DOMAIN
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
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, self._device_id)})
        self._attr_current_option = None

    @property
    def available(self) -> bool:
        return self._connection.available

    @property
    def options(self) -> list[str]:
        return self._library.names

    def _light_entity_id(self) -> str | None:
        return er.async_get(self.hass).async_get_entity_id("light", DOMAIN, self._device_id)

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self._library.add_listener(self.async_write_ha_state))
        self.async_on_remove(self._connection.add_listener(self._on_connection))
        if (light := self._light_entity_id()) is None:
            return
        self._sync(light)
        self.async_on_remove(async_track_state_change_event(self.hass, light, self._on_light))

    def _on_connection(self, _update) -> None:
        self.hass.loop.call_soon_threadsafe(self.async_write_ha_state)

    @callback
    def _sync(self, light: str) -> None:
        state = self.hass.states.get(light)
        self._attr_current_option = state.attributes.get("effect") if state else None

    @callback
    def _on_light(self, event: Event[EventStateChangedData]) -> None:
        self._sync(event.data["entity_id"])
        self.async_write_ha_state()

    async def async_select_option(self, option: str) -> None:
        light = self._light_entity_id()
        if light is None:
            return
        await self.hass.services.async_call(
            "light", "turn_on", {ATTR_ENTITY_ID: light, "effect": option}, blocking=True
        )
