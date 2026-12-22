"""Exercise command boundaries without connecting to a physical controller."""

from contextlib import nullcontext
from unittest import TestCase
from unittest.mock import MagicMock, Mock, call, patch

from custom_components.elsner_ws1000 import protocol
from custom_components.elsner_ws1000.protocol import (
    WS1000Client,
    WS1000Drive,
    WS1000Error,
    WS1000Group,
)


class TestConnection(TestCase):
    def test_handshake_failure_closes_socket(self):
        client = WS1000Client("test.invalid")
        connection = MagicMock()
        sock = connection.__enter__.return_value
        sock.recv.side_effect = TimeoutError()
        with (
            patch.object(protocol.socket, "create_connection", return_value=connection),
            self.assertRaises(TimeoutError),
        ):
            client.test_connection()
        sock.shutdown.assert_called_once()
        connection.__exit__.assert_called_once()

    def test_groups_require_parameter_replies(self):
        client = WS1000Client("test.invalid")
        data = bytearray(580)
        data[19:24] = bytes.fromhex("0003090115")
        data[569] = 65
        reply = data.copy()
        reply[19:24] = bytes.fromhex("0064050201")
        reply[45:49] = (2010).to_bytes(4, "big")
        client._read_config_frames = Mock(return_value=[data, reply])
        drives, groups, _ = client.discover_topology()
        self.assertEqual(len(drives), 1)
        self.assertEqual(groups, [])


class TestCommands(TestCase):
    def setUp(self):
        self.client = WS1000Client("test.invalid")
        self.sock = Mock()
        self.client._connect = Mock(side_effect=lambda: nullcontext(self.sock))
        self.drive = WS1000Drive(320, "Test", "window", wireless=True)
        self.group = WS1000Group(2, "Group")
        self.sequence = self.client._sequence = Mock()

    def test_stop_prefers_current_status_and_preserves_pulse_length(self):
        self.client.full_up(320)
        self.client.read_status = Mock(
            return_value={"position": 30, "target_position": 60}
        )
        self.client.stop(self.drive)
        self.client.read_status.assert_called_once_with(320, wireless=True)
        self.sequence.assert_called_with(320, ["U", "u"], [0.05])

    def test_missing_position_uses_last_sent_direction_once(self):
        self.client.full_up(320)
        self.client.read_status = Mock(
            return_value={"position": None, "target_position": 0}
        )
        self.client.stop(self.drive)
        self.sequence.assert_called_with(320, ["D", "d"], [0.05])
        with self.assertRaises(WS1000Error):
            self.client.stop(self.drive)
        self.assertEqual(self.sequence.call_count, 2)

    def test_stop_send_error_is_not_retried(self):
        self.client.read_status = Mock(
            return_value={"position": 10, "target_position": 0}
        )
        self.sequence.side_effect = TimeoutError()
        with self.assertRaises(TimeoutError):
            self.client.stop(self.drive)
        self.sequence.assert_called_once_with(320, ["D", "d"], [0.05])

    def test_radio_timeout_prevents_stop_even_with_previous_direction(self):
        self.client.full_down(320)
        self.sequence.reset_mock()
        frame = bytearray(110)
        frame[19:24] = bytes.fromhex("0140090115")
        frame[80] = 255
        frame[81] = 12
        frame[108] = 90
        self.client._recv_frame = Mock(return_value=frame)
        with self.assertRaisesRegex(WS1000Error, "Radio timeout"):
            self.client.stop(self.drive)
        self.sequence.assert_not_called()
        self.sock.sendall.assert_called_once_with(self.client._status_request(320))

    def test_stationary_drive_gets_no_pulse(self):
        self.client.read_status = Mock(
            return_value={"position": 0, "target_position": 0}
        )
        self.client.stop(self.drive)
        self.sequence.assert_not_called()

    def test_group_only_remembers_successful_sends_for_its_slot(self):
        with self.assertRaises(WS1000Error):
            self.client.stop(self.group)
        self.client.full_down(2)
        self.client.full_up(320)
        self.sequence.side_effect = TimeoutError()
        with self.assertRaises(TimeoutError):
            self.client.full_up(2)
        self.sequence.side_effect = None
        self.client.stop(self.group)
        self.sequence.assert_called_with(2, ["U", "u"], [0.20])
        with self.assertRaises(WS1000Error):
            self.client.stop(self.group)

    def test_position_command_keeps_two_byte_slot_and_direction(self):
        with patch.object(protocol.time, "sleep"):
            self.client.set_position(320, 50, 20, actual=25)
        data = self.sock.sendall.call_args.args[0]
        self.assertEqual(data[19:27], bytes.fromhex("01 40 06 01 14 42 32 14"))
        self.client.read_status = Mock(
            return_value={"position": None, "target_position": 50}
        )
        self.client.stop(self.drive)
        self.sequence.assert_called_once_with(320, ["U", "u"], [0.05])

    def test_output_commands_do_not_set_a_travel_direction(self):
        self.client.short_up(260)
        self.client.short_down(260)
        self.assertEqual(
            self.sequence.call_args_list,
            [call(260, ["U", "u"], [0.20]), call(260, ["D", "d"], [0.20])],
        )
        self.assertEqual(self.client._last_direction, {})
