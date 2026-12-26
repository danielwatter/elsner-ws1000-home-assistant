from __future__ import annotations

import logging
import socket
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from functools import partial

from .const import (
    CONFIG_REQUEST,
    INIT_REPLY,
    PORT,
    REQUEST_2,
    WEATHER_REQUEST,
    WS1000_PREFIX,
)

_LOGGER = logging.getLogger(__name__)
CONFIG_FRAME_LIMIT = 500
CONNECT_TIMEOUT = 5.0
SOCKET_TIMEOUT = 2.0
CONFIG_REPLY_HEADER = bytes.fromhex("05 02 01")
STATUS_REPLY_HEADER = bytes.fromhex("09 01 15")


@dataclass(frozen=True)
class WS1000Drive:
    object_id: int
    name: str
    kind: str
    wireless: bool = False


@dataclass(frozen=True)
class WS1000Group:
    object_id: int
    name: str


@dataclass(frozen=True)
class WS1000Output:
    object_id: int
    name: str
    wireless: bool = False


# Elsner Slot_Sub_Typ identifies the actuator independently of its slot number.
ACTUATOR_TYPES: dict[int, Callable[[int, str], WS1000Drive | WS1000Output]] = {
    2010: partial(WS1000Drive, kind="window"),
    2011: partial(WS1000Drive, kind="awning"),
    2012: partial(WS1000Drive, kind="blind"),
    2013: partial(WS1000Drive, kind="shutter"),
    3202: partial(WS1000Drive, kind="awning", wireless=True),
    3203: partial(WS1000Drive, kind="window", wireless=True),
    3206: partial(WS1000Drive, kind="shutter", wireless=True),
    3207: partial(WS1000Drive, kind="blind", wireless=True),
    1011: WS1000Output,  # Heating
    1014: WS1000Output,  # Cooling
    3110: partial(WS1000Output, wireless=True),  # Heating relay
    3111: partial(WS1000Output, wireless=True),  # Cooling relay
}


class WS1000Error(Exception):
    pass


class WS1000Client:
    def __init__(self, host: str) -> None:
        self.host = host
        # A successful send is not a hardware acknowledgement. Never queue commands.
        self._last_direction: dict[int, str] = {}

    def _recv_exact(self, sock: socket.socket, count: int) -> bytes:
        data = b""
        while len(data) < count:
            chunk = sock.recv(count - len(data))
            if not chunk:
                raise WS1000Error("WS1000 closed the connection")
            data += chunk
        return data

    def _recv_frame(self, sock: socket.socket) -> bytes:
        header = self._recv_exact(sock, 2)
        length = int.from_bytes(header, "big")
        return header + self._recv_exact(sock, length)

    @contextmanager
    def _connect(self) -> Iterator[socket.socket]:
        """Own the socket through the handshake and the complete request."""
        with socket.create_connection((self.host, PORT), timeout=CONNECT_TIMEOUT) as sock:
            try:
                sock.settimeout(SOCKET_TIMEOUT)
                self._recv_frame(sock)
                sock.sendall(INIT_REPLY)
                self._recv_frame(sock)
                sock.sendall(REQUEST_2)
                self._recv_frame(sock)
                yield sock
            finally:
                with suppress(OSError):
                    sock.shutdown(socket.SHUT_RDWR)

    @staticmethod
    def _outer(inner: bytes) -> bytes:
        payload = WS1000_PREFIX + inner
        return len(payload).to_bytes(2, "big") + payload

    def test_connection(self) -> None:
        with self._connect():
            return

    def _read_config_frames(self) -> list[bytes]:
        """Keep complete replies on early disconnect and flag possible omissions."""
        frames: list[bytes] = []
        with self._connect() as sock:
            sock.sendall(CONFIG_REQUEST)
            for _ in range(CONFIG_FRAME_LIMIT):
                try:
                    frame = self._recv_frame(sock)
                except (OSError, WS1000Error) as exc:
                    if not frames:
                        raise
                    _LOGGER.warning(
                        "WS1000 discovery ended after %d replies (%s). "
                        "The device list may be incomplete. Reload the integration "
                        "when the connection is stable to rediscover missing devices",
                        len(frames),
                        type(exc).__name__,
                    )
                    break
                frames.append(frame)
        return frames

    @staticmethod
    def _decode_config_name(frame: bytes) -> str:
        if len(frame) < 570:
            return ""
        name_bytes = frame[569:].split(b"\x00", 1)[0]
        return name_bytes.decode("utf-8", errors="replace").strip()

    def discover_topology(
        self,
    ) -> tuple[list[WS1000Drive], list[WS1000Group], list[WS1000Output]]:
        """Read config once and return drives, groups and binary outputs."""
        frames = self._read_config_frames()

        actuators: dict[int, WS1000Drive | WS1000Output] = {}
        groups: dict[int, WS1000Group] = {}

        for frame in frames:
            if frame[21:24] != CONFIG_REPLY_HEADER:
                continue

            oid = int.from_bytes(frame[19:21], "big")
            name = self._decode_config_name(frame)
            if not name:
                continue

            if 0 <= oid < 20:
                groups[oid] = WS1000Group(oid, name)
                continue
            if 70 <= oid <= 76:
                continue

            subtype = int.from_bytes(frame[45:49], "big")
            factory = ACTUATOR_TYPES.get(subtype)
            if factory is not None:
                actuators[oid] = factory(oid, name)

        if not actuators and not groups:
            raise WS1000Error("No supported actuators or groups found in WS1000 configuration")

        ordered = [actuators[slot] for slot in sorted(actuators)]
        return (
            [device for device in ordered if isinstance(device, WS1000Drive)],
            [groups[slot] for slot in sorted(groups)],
            [device for device in ordered if isinstance(device, WS1000Output)],
        )

    def _status_request(self, object_id: int) -> bytes:
        payload = bytes([
            0x00, 0x07, 0, 0, 0, 0, 0, 0, 0x05, 0x00,
            0, 0, 0, 0, 0, 0, 0x07,
            (object_id >> 8) & 0xFF, object_id & 0xFF,
            0x08, 0x01, 0x15, 0x00, 0x63,
        ])
        return len(payload).to_bytes(2, "big") + payload

    @staticmethod
    def _pos(value: int) -> int | None:
        if value in (0xFE, 0xFF):
            return None
        return value if 0 <= value <= 100 else None

    def _read_status_frame(
        self, object_id: int, minimum_length: int, *, wireless: bool
    ) -> bytes:
        with self._connect() as sock:
            sock.sendall(self._status_request(object_id))
            for _ in range(8):
                frame = self._recv_frame(sock)
                if (
                    len(frame) >= minimum_length
                    and int.from_bytes(frame[19:21], "big") == object_id
                    and frame[21:24] == STATUS_REPLY_HEADER
                ):
                    # The controller can answer even when radio reception has timed out.
                    if wireless and frame[80] == 0xFF:
                        raise WS1000Error(f"Radio timeout for object {object_id}")
                    return frame
        raise WS1000Error(f"No status response for object {object_id}")

    def read_output_state(self, object_id: int, *, wireless: bool = False) -> bool | None:
        """Read a binary output state from the raw position field."""
        value = self._read_status_frame(object_id, minimum_length=83, wireless=wireless)[81]
        return None if value == 0xFF else value != 0

    def read_status(self, object_id: int, *, wireless: bool = False) -> dict:
        frame = self._read_status_frame(object_id, minimum_length=110, wireless=wireless)
        mode_raw = frame[25]
        lock_raw = frame[58]
        return {
            "mode": "manual" if mode_raw == 0 else "auto" if mode_raw == 2 else "unknown",
            "autolock": lock_raw == 2,
            "position": self._pos(frame[81]),
            "tilt": self._pos(frame[82]),
            "target_position": self._pos(frame[108]),
            "target_tilt": self._pos(frame[109]),

            # GUI_DF state values confirmed by Elsner:
            #   0 = DISABLED
            #   1 = VISIBLE
            #   2 = HIGHLIGHTED
            #   3 = ALARM
            #
            # Alarms are therefore active only for value 3.
            "rain_alarm": frame[26] == 3,
            "wind_alarm": frame[27] == 3,
            "frost_alarm": frame[28] == 3,
            "gui_df": {
                "automatic_mode": frame[25],
                "rain_alarm": frame[26],
                "wind_alarm": frame[27],
                "frost_alarm": frame[28],
                "smoke_alarm": frame[29],
                "motion_alarm": frame[30],
                "automatic_delay": frame[31],
                "wind_direction": frame[32],
                "wind_gap": frame[33],
                "air_condition": frame[34],
                "fresh_air": frame[35],
                "outdoor_temp": frame[36],
                "indoor_temp": frame[37],
                "indoor_co2": frame[38],
                "indoor_rh": frame[39],
                "opening_time": frame[40],
                "keep_close_time": frame[41],
                "sun": frame[42],
                "cloud": frame[43],
                "sun_cloud_wait": frame[44],
                "night": frame[45],
                "solar_position": frame[46],
                "driving_limit": frame[47],
                "night_cooling": frame[48],
                "safety": frame[49],
                "sensor_error": frame[50],
                "clock_timer": frame[51],
                "outdoor_temp_block_hot": frame[52],
                "outdoor_temp_block_cold": frame[53],
                "indoor_temp_block_cold": frame[54],
                "recirculation_heat_gain": frame[55],
                "recirculation_condensation_reduction": frame[56],
                "emergency_mode": frame[57],
                "automatic_lock": frame[58],
                "actuator_lock_info": frame[59],
                "air_quality_block": frame[60],
                "hcl_start_stop": frame[61],
                "fancoil_auto": frame[62],
                "reference_run": frame[63],
            },
        }

    @staticmethod
    def _u16le(frame: bytes, pos: int) -> int:
        return int.from_bytes(frame[pos:pos+2], "little", signed=False)

    @staticmethod
    def _u24be(frame: bytes, pos: int) -> int:
        return (frame[pos] << 16) | (frame[pos+1] << 8) | frame[pos+2]

    def read_weather(self) -> dict:
        with self._connect() as sock:
            sock.sendall(WEATHER_REQUEST)
            for _ in range(8):
                frame = self._recv_frame(sock)
                if len(frame) >= 202 and frame[21:24] == bytes.fromhex("09 01 16"):
                    return {
                        "inside_temperature": int.from_bytes(frame[28:30], "big", signed=True) / 10.0,
                        "inside_humidity": self._u16le(frame, 32) / 10.0,
                        "outside_temperature": int.from_bytes(frame[137:139], "big", signed=True) / 10.0,
                        "illuminance": self._u24be(frame, 141),
                        "wind_speed_ms": frame[163] / 10.0,
                        "wind_speed_kmh": (frame[163] / 10.0) * 3.6,
                        "rain": bool(frame[146]),
                    }
        raise WS1000Error("No weather response")

    def _drive_frame(self, object_id: int, command: str) -> bytes:
        inner = bytes([
            0x0B, (object_id >> 8) & 0xFF, object_id & 0xFF,
            0x06, 0x01, 0x14, ord(command), 0, 0, 0, 0, 0x63,
        ])
        return self._outer(inner)

    def _sequence(self, object_id: int, commands: list[str], delays: list[float]) -> None:
        with self._connect() as sock:
            for index, command in enumerate(commands):
                sock.sendall(self._drive_frame(object_id, command))
                if index < len(delays):
                    time.sleep(delays[index])

    def _position_frame(self, object_id: int, position: int, tilt: int = 0) -> bytes:
        """Direct WS1000 position command.

        Inner telegram:
          0B <obj_hi> <obj_lo> 06 01 14 42 <position> <tilt> 00 00 63

        0x42 = ASCII 'B'
        position / tilt = 0..100 percent
        """
        position = max(0, min(100, int(position)))
        tilt = max(0, min(100, int(tilt)))

        inner = bytes([
            0x0B,
            (object_id >> 8) & 0xFF,
            object_id & 0xFF,
            0x06, 0x01, 0x14,
            0x42,
            position,
            tilt,
            0x00, 0x00,
            0x63,
        ])
        return self._outer(inner)

    def set_position(
        self, object_id: int, position: int, tilt: int = 0, actual: int | None = None
    ) -> None:
        """Send the combined position command and remember known travel direction."""
        with self._connect() as sock:
            sock.sendall(self._position_frame(object_id, position, tilt))
            time.sleep(0.2)
        if actual is None or actual == position:
            self._last_direction.pop(object_id, None)
        else:
            self._last_direction[object_id] = "down" if position > actual else "up"

    def stop(self, device: WS1000Drive | WS1000Group) -> None:
        """Use live travel direction or the last completed command for this slot."""
        slot = device.object_id
        direction = self._last_direction.get(slot)
        if isinstance(device, WS1000Drive):
            # A radio or connection error must reach HA without a second attempt.
            status = self.read_status(slot, wireless=device.wireless)
            actual, target = status["position"], status["target_position"]
            if actual is not None and target is not None:
                if target == actual:
                    self._last_direction.pop(slot, None)
                    return
                direction = "down" if target > actual else "up"

        if direction is None:
            raise WS1000Error(f"Cannot determine travel direction for slot {slot}")

        # Drive and group stop pulses have different verified durations.
        delay = 0.05 if isinstance(device, WS1000Drive) else 0.20
        self._sequence(slot, ["U", "u"] if direction == "down" else ["D", "d"], [delay])
        self._last_direction.pop(slot, None)

    def short_up(self, object_id: int) -> None:
        self._sequence(object_id, ["U", "u"], [0.20])

    def short_down(self, object_id: int) -> None:
        self._sequence(object_id, ["D", "d"], [0.20])

    def full_up(self, object_id: int) -> None:
        self._sequence(object_id, ["U", "P", "p"], [0.25, 1.0])
        self._last_direction[object_id] = "up"

    def full_down(self, object_id: int) -> None:
        self._sequence(object_id, ["D", "N", "n"], [0.25, 1.0])
        self._last_direction[object_id] = "down"

    def _mode_frame(
        self,
        object_id: int,
        mode_code: int,
        lock_code: int,
        actuator_lock_code: int = 0,
    ) -> bytes:
        """Build Elsner DT_AUTOMATIC_FLAG_DATA (23 / 0x17).

        Flag order confirmed by Elsner:
          automatic_flag, frostflag, motor_test_flag, automatik_sperre,
          aktor_sperre, hcl_on_off, fan_auto, ext

        Flag values:
          0 = IGNORE_FLAG
          1 = SET_FLAG
          2 = RESET_FLAG
        """
        inner = bytes([
            0x0E, (object_id >> 8) & 0xFF, object_id & 0xFF,
            0x06, 0x01, 0x17,
            mode_code,          # automatic_flag
            0x00,               # frostflag
            0x00,               # motor_test_flag
            lock_code,          # automatik_sperre
            actuator_lock_code, # aktor_sperre
            0x00,               # hcl_on_off
            0x00,               # fan_auto
            0x00,               # ext
            0x63,
        ])
        return self._outer(inner)

    def _send_mode(
        self,
        object_id: int,
        mode_code: int = 0,
        lock_code: int = 0,
        actuator_lock_code: int = 0,
    ) -> None:
        with self._connect() as sock:
            sock.sendall(
                self._mode_frame(
                    object_id,
                    mode_code,
                    lock_code,
                    actuator_lock_code,
                )
            )
            time.sleep(0.2)

    def set_manual(self, object_id: int) -> None:
        self._send_mode(object_id, mode_code=0x02)

    def set_auto(self, object_id: int) -> None:
        self._send_mode(object_id, mode_code=0x01)

    def set_autolock(self, object_id: int, enabled: bool) -> None:
        self._send_mode(object_id, lock_code=0x01 if enabled else 0x02)

    def set_actuator_lock(self, object_id: int, enabled: bool) -> None:
        """Set or reset the actuator lock for one actuator slot."""
        self._send_mode(
            object_id,
            actuator_lock_code=0x01 if enabled else 0x02,
        )
