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
        with patch(
            "custom_components.gouly_lights.GoulyLightsConnection.request_state"
        ):
            # A report that arrives before the entity exists must still be seen.
            assert await hass.config_entries.async_setup(entry.entry_id)
            await hass.async_block_till_done()
        conn = entry.runtime_data
        conn.available = True
        conn._notify(protocol.StateUpdate(is_on=False, brightness=200))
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


async def test_early_report_is_kept(hass):
    """A report before the light is added (the first query reply) sets its state."""
    from custom_components.gouly_lights.connection import GoulyLightsConnection

    entry = MockConfigEntry(
        domain=DOMAIN, title="Back", unique_id="dev2",
        data={"host": "192.0.2.1", "device_id": "dev2", "local_key": "0123456789abcdef", "protocol_version": 3.5},
    )
    entry.add_to_hass(hass)
    report = bytes.fromhex("bbfc01ff05000078010e0100010700130079")

    def fake_start(self):
        self.available = True
        self._handle_payload({"dps": {"101": protocol.encode_dp(report)}})

    with patch.object(GoulyLightsConnection, "start", fake_start), patch(
        "custom_components.gouly_lights.async_get_scan_networks", return_value=[]
    ), patch.object(GoulyLightsConnection, "_queue"):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        state = hass.states.get("light.back")
        assert state.state == "on"
        assert state.attributes["brightness"] == 255
        assert await hass.config_entries.async_unload(entry.entry_id)


async def test_pattern_select(hass):
    from custom_components.gouly_lights.connection import GoulyLightsConnection

    entry = MockConfigEntry(
        domain=DOMAIN, title="Back", unique_id="dev3",
        data={"host": "192.0.2.1", "device_id": "dev3", "local_key": "0123456789abcdef", "protocol_version": 3.5},
    )
    entry.add_to_hass(hass)

    def fake_start(self):
        self.available = True
        self.is_on = True
        self.brightness = 255

    with patch.object(GoulyLightsConnection, "start", fake_start), patch(
        "custom_components.gouly_lights.async_get_scan_networks", return_value=[]
    ), patch.object(GoulyLightsConnection, "_queue"), patch.object(
        GoulyLightsConnection, "send_frames"
    ) as send:
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        state = hass.states.get("select.back_pattern")
        assert state is not None, hass.states.async_entity_ids()
        assert "Warm 1 on 1 off" in state.attributes["options"]
        await hass.services.async_call(
            "select", "select_option", {"entity_id": "select.back_pattern", "option": "Warm 1 on 1 off"}, blocking=True
        )
        await hass.async_block_till_done()
        assert send.call_args[0][0] == protocol.PATTERNS["Warm 1 on 1 off"].frames(255)
        assert hass.states.get("select.back_pattern").state == "Warm 1 on 1 off"
        assert hass.states.get("light.back").attributes["effect"] == "Warm 1 on 1 off"
        assert await hass.config_entries.async_unload(entry.entry_id)


async def test_speed_number(hass):
    from custom_components.gouly_lights.connection import GoulyLightsConnection

    entry = MockConfigEntry(
        domain=DOMAIN, title="Back", unique_id="dev4",
        data={"host": "192.0.2.1", "device_id": "dev4", "local_key": "0123456789abcdef", "protocol_version": 3.5},
    )
    entry.add_to_hass(hass)

    def fake_start(self):
        self.available = True
        self.is_on = True
        self.brightness = 255

    with patch.object(GoulyLightsConnection, "start", fake_start), patch(
        "custom_components.gouly_lights.async_get_scan_networks", return_value=[]
    ), patch.object(GoulyLightsConnection, "_queue"), patch.object(
        GoulyLightsConnection, "send_frames"
    ) as send:
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        await hass.services.async_call(
            "light", "turn_on", {"entity_id": "light.back", "effect": "Pac-Man green"}, blocking=True
        )
        await hass.async_block_till_done()
        assert hass.states.get("number.back_speed").state == "8"
        await hass.services.async_call(
            "number", "set_value", {"entity_id": "number.back_speed", "value": 1}, blocking=True
        )
        await hass.async_block_till_done()
        assert send.call_args[0][0][1][3] == 1
        assert hass.states.get("number.back_speed").state == "1"
        assert hass.states.get("light.back").attributes["effect"] == "Pac-Man green"

        await hass.services.async_call(
            DOMAIN, "set_pattern",
            {"entity_id": "light.back", "colours": [[255, 0, 0, 0], [0, 0, 0, 255]], "effect": "Pixel Chase",
             "speed": 7, "direction": "Out in", "background": "#000800"},
            blocking=True,
        )
        frame = send.call_args[0][0][1]
        assert frame[2] == protocol.EFFECT_CHASE and frame[3] == 7 and frame[5] == 4
        assert frame[8:12] == bytes([0, 8, 0, 0])
        assert hass.states.get("light.back").attributes["pattern_direction"] == "Out in"

        await hass.services.async_call(
            DOMAIN, "set_pattern",
            {"entity_id": "light.back", "colours": [[255, 0, 0, 0], [0, 255, 0, 0]], "effect": "sync fade",
             "on_off": "2-1"},
            blocking=True,
        )
        frame = send.call_args[0][0][1]
        assert frame[2] == 0x15 and frame[4] == 1 and frame[5] == 0x21
        assert hass.states.get("light.back").attributes["pattern_on_off"] == "2-1"
        assert await hass.config_entries.async_unload(entry.entry_id)


async def test_rgbw_colour(hass):
    from custom_components.gouly_lights.connection import GoulyLightsConnection

    entry = MockConfigEntry(
        domain=DOMAIN, title="Back", unique_id="dev5",
        data={"host": "192.0.2.1", "device_id": "dev5", "local_key": "0123456789abcdef", "protocol_version": 3.5},
    )
    entry.add_to_hass(hass)

    def fake_start(self):
        self.available = True
        self.is_on = True
        self.brightness = 255

    with patch.object(GoulyLightsConnection, "start", fake_start), patch(
        "custom_components.gouly_lights.async_get_scan_networks", return_value=[]
    ), patch.object(GoulyLightsConnection, "_queue"), patch.object(
        GoulyLightsConnection, "send_frames"
    ) as send:
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        await hass.services.async_call(
            "light", "turn_on", {"entity_id": "light.back", "rgbw_color": [255, 0, 0, 40]}, blocking=True
        )
        frame = send.call_args[0][0][1]
        assert frame[2] == protocol.EFFECT_STATIC and frame[7] == 1 and list(frame[12:16]) == [255, 0, 0, 40]
        state = hass.states.get("light.back")
        assert state.attributes["rgbw_color"] == (255, 0, 0, 40)
        assert state.attributes["pattern_colours"] == [[255, 0, 0, 40]]
        assert state.attributes["pattern_effect"] == "static"
        assert await hass.config_entries.async_unload(entry.entry_id)


async def test_library_folders(hass, tmp_path):
    import json as _json
    from custom_components.gouly_lights.connection import GoulyLightsConnection
    from tests.test_library import LIBRARY

    hass.config.config_dir = str(tmp_path)
    (tmp_path / "gouly_presets.json").write_text(_json.dumps(LIBRARY))
    entry = MockConfigEntry(
        domain=DOMAIN, title="Back", unique_id="dev6",
        data={"host": "192.0.2.1", "device_id": "dev6", "local_key": "0123456789abcdef", "protocol_version": 3.5},
        options={"gouly_library": True},
    )
    entry.add_to_hass(hass)

    def fake_start(self):
        self.available = True
        self.is_on = True
        self.brightness = 255

    with patch.object(GoulyLightsConnection, "start", fake_start), patch(
        "custom_components.gouly_lights.async_get_scan_networks", return_value=[]
    ), patch.object(GoulyLightsConnection, "_queue"), patch.object(
        GoulyLightsConnection, "send_frames"
    ) as send:
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        folder = hass.states.get("select.back_pattern_folder")
        assert folder.state == "Gouly Lights"
        assert folder.attributes["options"] == ["Gouly Lights", "Architectural WW", "Edmonton Oilers"]
        await hass.services.async_call(
            "select", "select_option", {"entity_id": "select.back_pattern_folder", "option": "Edmonton Oilers"},
            blocking=True,
        )
        await hass.async_block_till_done()
        assert hass.states.get("select.back_pattern").attributes["options"] == ["Oilers", "Oilers (2)"]
        await hass.services.async_call(
            "select", "select_option", {"entity_id": "select.back_pattern", "option": "Oilers (2)"}, blocking=True
        )
        await hass.async_block_till_done()
        assert send.call_args[0][0][1][2] == protocol.EFFECT_STAR
        assert hass.states.get("select.back_pattern").state == "Oilers (2)"
        light = hass.states.get("light.back")
        assert light.attributes["effect"] == "Edmonton Oilers / Oilers (2)"
        assert "Edmonton Oilers / Oilers (2)" in light.attributes["effect_list"]
        assert await hass.config_entries.async_unload(entry.entry_id)


async def test_library_hidden_by_default(hass, tmp_path):
    import json as _json
    from custom_components.gouly_lights.connection import GoulyLightsConnection
    from tests.test_library import LIBRARY

    hass.config.config_dir = str(tmp_path)
    (tmp_path / "gouly_presets.json").write_text(_json.dumps(LIBRARY))
    entry = MockConfigEntry(
        domain=DOMAIN, title="Back", unique_id="dev7",
        data={"host": "192.0.2.1", "device_id": "dev7", "local_key": "0123456789abcdef", "protocol_version": 3.5},
    )
    entry.add_to_hass(hass)
    with patch.object(GoulyLightsConnection, "start"), patch(
        "custom_components.gouly_lights.async_get_scan_networks", return_value=[]
    ), patch.object(GoulyLightsConnection, "_queue"):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        assert hass.states.get("select.back_pattern_folder") is None
        assert hass.states.get("select.back_pattern") is not None

        # Turning it on in the options reloads with the folder dropdown.
        result = await hass.config_entries.options.async_init(entry.entry_id)
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], {"gouly_library": True}
        )
        await hass.async_block_till_done()
        assert hass.states.get("select.back_pattern_folder") is not None
        assert await hass.config_entries.async_unload(entry.entry_id)


def test_saved_patterns_from_before_0_7():
    """0.6 stored the direction as "flags" and the background as "params" hex."""
    from custom_components.gouly_lights.patterns import _from_dict, _to_dict

    old = _from_dict({"colours": [[0, 255, 0, 0]], "effect": 11, "speed": 8, "flags": 4, "params": "00080000"})
    assert old.direction == 4 and old.background == (0, 8, 0, 0) and old.mode == 0
    assert _from_dict(_to_dict(old)) == old
