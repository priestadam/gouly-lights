"""Constants for Gouly Lights."""

DOMAIN = "gouly_lights"
MANUFACTURER = "Gouly / X-Lights"
MODEL = "GLMD901-1"

CONF_DEVICE_ID = "device_id"
CONF_LOCAL_KEY = "local_key"
CONF_PROTOCOL_VERSION = "protocol_version"
CONF_DEVICES_JSON = "devices_json"
CONF_DEVICE = "device"

DEFAULT_PROTOCOL_VERSION = 3.5
DEFAULT_NAME = "Gouly Lights"

# Experimental: show the translated Gouly app preset library (off by default).
CONF_GOULY_LIBRARY = "gouly_library"


def device_info(entry) -> "DeviceInfo":
    """The same full device info for every entity, so whichever is added first names the device."""
    from homeassistant.helpers.device_registry import DeviceInfo

    return DeviceInfo(
        identifiers={(DOMAIN, entry.data[CONF_DEVICE_ID])},
        name=entry.title,
        manufacturer=MANUFACTURER,
        model=MODEL,
    )
