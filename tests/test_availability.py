"""Exercise partial WS1000 outages with Home Assistant Core and synthetic replies."""

from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase, TestCase
from unittest.mock import AsyncMock, MagicMock, Mock

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import frame

from custom_components.elsner_ws1000 import (
    binary_sensor,
    button,
    cover,
    number,
    select,
    sensor,
    switch,
)
from custom_components.elsner_ws1000.coordinator import WS1000Coordinator
from custom_components.elsner_ws1000.entity import WS1000DriveEntity
from custom_components.elsner_ws1000.protocol import WS1000Client, WS1000Error


def config(slot, subtype):
    data = bytearray(580)
    data[19:21] = slot.to_bytes(2, "big")
    data[21:24] = bytes.fromhex("05 02 01")
    data[45:49] = subtype.to_bytes(4, "big")
    data[569:573] = b"Test"
    return data


def status(slot, connection=1, position=35):
    data = bytearray(110)
    data[19:21] = slot.to_bytes(2, "big")
    data[21:24] = bytes.fromhex("09 01 15")
    data[80] = connection
    data[81] = position
    return data


class TestDiscovery(TestCase):
    def test_interrupted_discovery_keeps_recognized_devices_and_warns(self):
        for error in (TimeoutError(), ConnectionResetError(), WS1000Error("closed")):
            with self.subTest(error=type(error).__name__):
                client = WS1000Client("test.invalid")
                client._connect = MagicMock()
                client._recv_frame = Mock(
                    side_effect=[
                        config(1, 1),
                        config(101, 2011),
                        config(120, 1011),
                        error,
                    ]
                )
                with self.assertLogs(
                    "custom_components.elsner_ws1000.protocol", level="WARNING"
                ) as logs:
                    drives, groups, outputs = client.discover_topology()
                self.assertIn("3 replies", logs.output[0])
                self.assertEqual([d.object_id for d in drives], [101])
                self.assertEqual([g.object_id for g in groups], [1])
                self.assertEqual([o.object_id for o in outputs], [120])
                client._connect.assert_called_once()

    def test_only_groups_still_load(self):
        client = WS1000Client("test.invalid")
        client._read_config_frames = Mock(
            return_value=[config(1, 1), config(120, 9999)]
        )
        drives, groups, outputs = client.discover_topology()
        self.assertEqual([g.object_id for g in groups], [1])
        self.assertEqual(drives, [])
        self.assertEqual(outputs, [])

    def test_no_reply_propagates_connection_failure(self):
        client = WS1000Client("test.invalid")
        client._connect = MagicMock()
        client._recv_frame = Mock(side_effect=TimeoutError())
        with self.assertRaises(TimeoutError):
            client.discover_topology()

    def test_controller_layout_without_legacy_signatures(self):
        client = WS1000Client("test.invalid")
        # Reproduce the measured device layout with anonymous names.
        slots = {
            0: 1,
            1: 1,
            2: 1,
            3: 1,
            100: 2010,
            101: 2011,
            102: 2012,
            103: 2012,
            105: 2011,
            106: 2012,
            107: 2012,
            126: 101,
            128: 901,
            129: 3301,
        }
        client._read_config_frames = Mock(
            return_value=[config(i, st) for i, st in reversed(slots.items())]
        )
        drives, groups, outputs = client.discover_topology()
        client._read_config_frames.assert_called_once_with()
        self.assertEqual(
            [(d.object_id, d.kind) for d in drives],
            [
                (100, "window"),
                (101, "awning"),
                (102, "blind"),
                (103, "blind"),
                (105, "awning"),
                (106, "blind"),
                (107, "blind"),
            ],
        )
        self.assertFalse(any(d.wireless for d in drives))
        self.assertEqual([g.object_id for g in groups], [0, 1, 2, 3])
        self.assertEqual(outputs, [])

    def test_only_documented_actuator_subtypes_are_exposed(self):
        client = WS1000Client("test.invalid")
        wrong_header = config(100, 2010)
        wrong_header[22] = 1
        unknown = config(101, 9999)
        unknown[98:102] = bytes.fromhex("00 01 00 02")
        ignored = [
            wrong_header,
            unknown,
            config(102, 0),
            config(70, 2010),
            config(103, 3201),
            config(104, 3221),
            config(105, 3270),
            config(106, 3271),
            config(107, 2012)[:569],
        ]
        client._read_config_frames = Mock(return_value=ignored)
        with self.assertRaisesRegex(WS1000Error, "No supported actuators"):
            client.discover_topology()

        supported = [2013, 3202, 3203, 3206, 3207, 1011, 1014, 3110, 3111]
        replies = [config(slot, st) for slot, st in enumerate(supported, 256)]
        client._read_config_frames.return_value = ignored + replies + replies
        drives, _, outputs = client.discover_topology()
        self.assertEqual(
            [(d.kind, d.wireless) for d in drives],
            [
                ("shutter", False),
                ("awning", True),
                ("window", True),
                ("shutter", True),
                ("blind", True),
            ],
        )
        self.assertEqual(
            [(o.object_id, o.wireless) for o in outputs],
            [(261, False), (262, False), (263, True), (264, True)],
        )


class TestAvailability(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        hass = HomeAssistant(".")
        frame.async_setup(hass)
        self.client = client = WS1000Client("test.invalid")
        client._read_config_frames = Mock(
            return_value=[
                config(0, 1),
                config(100, 2012),
                config(140, 3207),
                config(120, 1011),
                config(260, 3111),
            ]
        )
        client._connect = MagicMock()
        client._recv_frame = Mock()
        client.read_weather = Mock(return_value={"temperature": 18})
        client.set_auto = Mock()
        drives, groups, outputs = client.discover_topology()
        self.coordinator = WS1000Coordinator(hass, client, drives, 60, outputs)
        self.addAsyncCleanup(self.coordinator.async_shutdown)
        self.entry = SimpleNamespace(
            entry_id="test",
            state=ConfigEntryState.SETUP_IN_PROGRESS,
            pref_disable_polling=False,
            runtime_data=SimpleNamespace(
                coordinator=self.coordinator,
                drives=drives,
                groups=groups,
                outputs=outputs,
            ),
        )
        self.coordinator.config_entry = self.entry

    async def test_device_outage_and_recovery(self):
        coordinator = self.coordinator
        self.client._recv_frame.side_effect = [
            status(100, connection=255),
            TimeoutError(),
            ConnectionError(),
            status(260, position=255),
        ]
        await coordinator.async_config_entry_first_refresh()
        self.assertEqual(self.client._connect.call_count, 4)
        entities = []
        for platform in (cover, switch, sensor, binary_sensor, select, number, button):
            await platform.async_setup_entry(
                coordinator.hass, self.entry, entities.extend
            )

        rf = [
            e for e in entities if isinstance(e, WS1000DriveEntity) and e.drive.wireless
        ]
        outputs = {
            e.output.object_id: e
            for e in entities
            if isinstance(e, switch.WS1000OutputSwitch)
        }
        self.assertTrue(rf)
        for entity in entities:
            self.assertEqual(
                entity.available, entity not in rf and entity is not outputs[120]
            )
        self.assertIsNone(outputs[260].is_on)
        self.client.short_up = Mock()
        self.client.full_up = Mock()
        with self.assertRaises(HomeAssistantError):
            await outputs[120].async_turn_on()
        with self.assertRaises(HomeAssistantError):
            await next(
                e for e in rf if isinstance(e, cover.WS1000Cover)
            ).async_open_cover()
        self.client.short_up.assert_not_called()
        self.client.full_up.assert_not_called()
        coordinator.async_request_refresh = AsyncMock()
        await next(
            e for e in entities if isinstance(e, button.WS1000BuildingAutoButton)
        ).async_press()
        self.client.set_auto.assert_called_once_with(100)

        healthy = [status(100), status(140), status(120), status(260, position=0)]
        self.client._recv_frame.side_effect = healthy
        await coordinator.async_refresh()
        self.assertTrue(all(e.available for e in entities))
        self.assertTrue(outputs[120].is_on)
        self.assertIs(outputs[260].is_on, False)

        self.client._recv_frame.side_effect = [
            status(100),
            status(140, connection=255),
            status(120),
            status(260, connection=255),
        ]
        await coordinator.async_refresh()
        self.assertTrue(coordinator.last_update_success)
        self.assertFalse(any(e.available for e in rf))
        self.assertFalse(outputs[260].available)
        self.assertIsNone(outputs[260].is_on)
        self.assertTrue(outputs[120].available)
        self.assertEqual(set(coordinator.data["drives"]), {100})

        self.client._recv_frame.side_effect = healthy
        await coordinator.async_refresh()
        self.assertTrue(all(e.available for e in entities))

    async def test_unrelated_or_truncated_replies_do_not_replace_missing_status(self):
        wrong_header = status(140)
        wrong_header[21] = 5
        self.client._recv_frame.side_effect = [
            status(100),
            status(140)[:82],
            wrong_header,
            *[status(100)] * 6,
            status(120, position=0),
            status(260, connection=0),
        ]
        await self.coordinator.async_refresh()
        self.assertTrue(self.coordinator.last_update_success)
        self.assertEqual(set(self.coordinator.data["drives"]), {100})
        self.assertEqual(self.coordinator.data["outputs"], {120: False, 260: True})

    async def test_wired_drive_and_weather_failures_still_fail_refresh(self):
        self.client._recv_frame.side_effect = TimeoutError("wired drive")
        with self.assertLogs(self.coordinator.logger, level="ERROR"):
            await self.coordinator.async_refresh()
        self.assertFalse(self.coordinator.last_update_success)
        self.client.read_weather.side_effect = ConnectionError("weather")
        await self.coordinator.async_refresh()
        self.assertFalse(self.coordinator.last_update_success)
        self.assertEqual(self.client._connect.call_count, 1)
