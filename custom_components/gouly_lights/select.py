"""Pattern folder and Pattern dropdowns for each controller.

The "Gouly Lights" folder holds the built-in and saved patterns. The other folders are the
Gouly app's preset library, translated for this controller (see library_import.py).
"""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.const import ATTR_ENTITY_ID
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from . import GoulyLightsConfigEntry
from .const import CONF_DEVICE_ID, CONF_GOULY_LIBRARY, DOMAIN, device_info
from .patterns import OWN_FOLDER, PatternLibrary


async def async_setup_entry(
    hass: HomeAssistant,
    entry: GoulyLightsConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    library: PatternLibrary = hass.data[DOMAIN]
    entities: list[SelectEntity] = [PatternSelect(entry, library)]
    if library.library and entry.options.get(CONF_GOULY_LIBRARY, False):
        entities.insert(0, FolderSelect(entry, library))
    async_add_entities(entities)


class _Base(SelectEntity):
    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, entry: GoulyLightsConfigEntry, library: PatternLibrary, key: str) -> None:
        self._library = library
        self._connection = entry.runtime_data
        self._attr_translation_key = key
        self._attr_unique_id = f"{entry.data[CONF_DEVICE_ID]}_{key}"
        self._attr_device_info = device_info(entry)

    @property
    def available(self) -> bool:
        return self._connection.available

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self._library.add_listener(self.async_write_ha_state))
        self.async_on_remove(self._connection.add_listener(self._on_connection))
        for listeners in (self._connection.pattern_listeners, self._connection.folder_listeners):
            listeners.append(self.async_write_ha_state)
            self.async_on_remove(lambda l=listeners: l.remove(self.async_write_ha_state))

    def _on_connection(self, _update) -> None:
        self.hass.loop.call_soon_threadsafe(self.async_write_ha_state)


class FolderSelect(_Base, RestoreEntity):
    _attr_icon = "mdi:folder-star-outline"

    def __init__(self, entry: GoulyLightsConfigEntry, library: PatternLibrary) -> None:
        super().__init__(entry, library, "pattern_folder")

    @property
    def options(self) -> list[str]:
        return self._library.folder_names

    @property
    def current_option(self) -> str | None:
        return self._connection.folder

    async def async_added_to_hass(self) -> None:
        if (last := await self.async_get_last_state()) is not None:
            if last.state in self._library.folder_names:
                self._set_folder(last.state)
        await super().async_added_to_hass()

    async def async_select_option(self, option: str) -> None:
        self._set_folder(option)

    @callback
    def _set_folder(self, folder: str) -> None:
        self._connection.folder = folder
        for listener in list(self._connection.folder_listeners):
            listener()


class PatternSelect(_Base):
    _attr_icon = "mdi:led-strip-variant"

    def __init__(self, entry: GoulyLightsConfigEntry, library: PatternLibrary) -> None:
        super().__init__(entry, library, "pattern")

    @property
    def options(self) -> list[str]:
        return self._library.names_in(self._connection.folder)

    @property
    def current_option(self) -> str | None:
        light = self._connection.light
        effect = light.effect if light is not None else None
        if not effect:
            return None
        folder, name = self._library.split(effect)
        return name if folder == self._connection.folder else None

    async def async_select_option(self, option: str) -> None:
        light = self._connection.light
        if light is None or light.entity_id is None:
            return
        effect = self._library.full_name(self._connection.folder, option)
        await self.hass.services.async_call(
            "light", "turn_on", {ATTR_ENTITY_ID: light.entity_id, "effect": effect}, blocking=True
        )
