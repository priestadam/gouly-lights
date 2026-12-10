"""Gouly Lights: local control of Gouly GLMD901-1 (X-Lights) pixel controllers."""

from __future__ import annotations

import ipaddress
import json
from pathlib import Path

from homeassistant.components import network
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from .connection import GoulyLightsConnection
from .const import (
    CONF_DEVICE_ID,
    CONF_LOCAL_KEY,
    CONF_PROTOCOL_VERSION,
    DEFAULT_PROTOCOL_VERSION,
    DOMAIN,
)
from .discovery import discover, networks_for_addresses
from .patterns import async_get_library
from .services import async_register_services

PLATFORMS: list[Platform] = [Platform.LIGHT, Platform.NUMBER, Platform.SELECT]

type GoulyLightsConfigEntry = ConfigEntry[GoulyLightsConnection]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


CARD_URL = "/gouly_lights/gouly-pattern-card.js"
CARD_PATH = Path(__file__).parent / "www" / "gouly-pattern-card.js"


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    await async_get_library(hass)
    async_register_services(hass)
    await _async_register_card(hass)
    return True


async def _async_register_card(hass: HomeAssistant) -> None:
    """Serve the pattern maker card and load it on every dashboard."""
    if getattr(hass, "http", None) is None or "frontend" not in hass.config.components:
        return
    from homeassistant.components.frontend import add_extra_js_url
    from homeassistant.components.http import StaticPathConfig

    manifest = await hass.async_add_executor_job(
        (Path(__file__).parent / "manifest.json").read_text
    )
    version = json.loads(manifest).get("version", "0")
    await hass.http.async_register_static_paths([StaticPathConfig(CARD_URL, str(CARD_PATH), False)])
    add_extra_js_url(hass, f"{CARD_URL}?v={version}")


async def async_get_scan_networks(hass: HomeAssistant) -> list[ipaddress.IPv4Network]:
    addresses = [
        ipv4["address"]
        for adapter in await network.async_get_adapters(hass)
        if adapter["enabled"]
        for ipv4 in adapter["ipv4"]
    ]
    return networks_for_addresses(addresses)


async def async_setup_entry(hass: HomeAssistant, entry: GoulyLightsConfigEntry) -> bool:
    device_id = entry.data[CONF_DEVICE_ID]
    local_key = entry.data[CONF_LOCAL_KEY]
    networks = await async_get_scan_networks(hass)

    def rediscover() -> str | None:
        """Runs in the connection thread when the controller stops answering."""
        found = discover(device_id, local_key, networks)
        if found is None:
            return None
        host, _version = found
        if host != entry.data[CONF_HOST]:
            hass.loop.call_soon_threadsafe(
                lambda: hass.config_entries.async_update_entry(
                    entry, data={**entry.data, CONF_HOST: host}
                )
            )
        return host

    connection = GoulyLightsConnection(
        host=entry.data[CONF_HOST],
        device_id=device_id,
        local_key=local_key,
        version=entry.data.get(CONF_PROTOCOL_VERSION, DEFAULT_PROTOCOL_VERSION),
        rediscover=rediscover,
    )
    entry.runtime_data = connection
    connection.start()
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def _async_options_updated(hass: HomeAssistant, entry: GoulyLightsConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: GoulyLightsConfigEntry) -> bool:
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        await hass.async_add_executor_job(entry.runtime_data.stop)
    return unloaded
