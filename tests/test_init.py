"""Smoke test: the integration sets up, and the light sends the right frames."""

from unittest.mock import patch

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.gouly_lights import protocol
from custom_components.gouly_lights.const import DOMAIN


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield


async def test_setup_and_patterns(hass):
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Back",
        unique_id="dev1",
        data={"host": "192.0.2.1", "device_id": "dev1", "local_key": "0123456789abcdef", "protocol_version": 3.5},
    )
    entry.add_to_hass(hass)
    with patch("custom_components.gouly_lights.GoulyLightsConnection.start"), patch(
        "custom_components.gouly_lights.async_get_scan_networks", return_value=[]
    ), patch(
        "custom_components.gouly_lights.GoulyLightsConnection.send_frames"
    ) as send, patch("custom_components.gouly_lights.GoulyLightsConnection.set_power") as power:
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        entry.runtime_data.available = True
        entry.runtime_data._notify(protocol.StateUpdate(is_on=False, brightness=200))
        await hass.async_block_till_done()
        state = hass.states.get("light.back")
        assert state is not None, hass.states.async_entity_ids()
        assert state.state == "off"
        assert "Warm standard (1 bright, 3 dim)" in state.attributes["effect_list"]

        await hass.services.async_call(
            "light", "turn_on", {"entity_id": "light.back", "effect": "Warm 2 on 2 off", "brightness": 255}, blocking=True
        )
        power.assert_called_with(True)
        assert send.call_args[0][0] == protocol.PATTERNS["Warm 2 on 2 off"].frames(255)

        await hass.services.async_call(
            DOMAIN, "set_pattern",
            {"entity_id": "light.back", "colours": [[0, 0, 0, 255], [0, 0, 0, 26]], "save_as": "Mine"},
            blocking=True,
        )
        await hass.async_block_till_done()
        assert "Mine" in hass.states.get("light.back").attributes["effect_list"]
        assert hass.states.get("light.back").attributes["effect"] == "Mine"

        await hass.services.async_call(
            DOMAIN, "send_frame", {"entity_id": "light.back", "frames": ["aa fc 00 00 00 00 00 00 00 00"], "add_crc": True},
            blocking=True,
        )
        assert send.call_args[0][0] == [protocol.query()]

        assert await hass.config_entries.async_unload(entry.entry_id)
