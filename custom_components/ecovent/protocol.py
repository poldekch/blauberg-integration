"""Blauberg/Vents "BGCP" UDP protocol, as used by the Blauberg Home app.

This module does not depend on Home Assistant.

Packet: FD FD | type | len(id) id | len(pwd) pwd | func | params | checksum
The checksum is the 16-bit little-endian sum of everything after FD FD.
Multi-byte parameter values are little-endian.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import socket
import threading
import time

DEFAULT_DEVICE_ID = "DEFAULT_DEVICEID"

HEADER = b"\xfd\xfd"
TYPE_LAN = 0x02

FUNC_READ = 0x01
FUNC_WRITE = 0x02  # no reply
FUNC_WRITE_READ = 0x03  # replies with the resulting values
FUNC_RESPONSE = 0x06
FUNC_RESPONSE_ERROR = 0x07

CMD_SIZE_EXT = 0xFB
CMD_FUNC = 0xFC
CMD_NOT_SUPPORTED = 0xFD
CMD_SIZE = 0xFE
CMD_PAGE = 0xFF

P_POWER = 0x01
P_SPEED_MODE = 0x02
P_HUMIDITY_SENSOR = 0x0F
P_HUMIDITY_THRESHOLD = 0x19
P_HUMIDITY = 0x25
P_SPEED_1 = 0x3A
P_SPEED_2 = 0x3C
P_SPEED_3 = 0x3E
P_MANUAL_SPEED = 0x44
P_FILTER_TIMER = 0x64
P_RESET_FILTER = 0x65
P_DEVICE_ID = 0x7C
P_MACHINE_HOURS = 0x7E
P_ALARM = 0x83
P_FILTER_STATE = 0x88
P_AIRFLOW = 0xB7
P_UNIT_TYPE = 0xB9
P_HUMIDITY_STATUS = 0x0304

POLLED_PARAMS = (
    P_POWER,
    P_SPEED_MODE,
    P_HUMIDITY_SENSOR,
    P_HUMIDITY_THRESHOLD,
    P_HUMIDITY,
    P_SPEED_1,
    P_SPEED_2,
    P_SPEED_3,
    P_MANUAL_SPEED,
    P_FILTER_TIMER,
    P_MACHINE_HOURS,
    P_ALARM,
    P_FILTER_STATE,
    P_AIRFLOW,
    P_UNIT_TYPE,
    P_HUMIDITY_STATUS,
)

SPEED_MANUAL = 0xFF
SPEED_PRESETS = {1: "low", 2: "medium", 3: "high"}
AIRFLOWS = {0: "ventilation", 1: "heat_recovery", 2: "air_supply"}
ALARMS = {0: "ok", 1: "alarm", 2: "low_battery"}

UNIT_TYPES = {
    3: "Vento Expert A50-1/A85-1/A100-1 W V.2",
    4: "Vento Expert Duo A30-1 W V.2",
    5: "Vento Expert A30 W V.2",
}

MIN_PERCENTAGE = 5  # lowest speed the app allows
MIN_HUMIDITY_THRESHOLD = 40
MAX_HUMIDITY_THRESHOLD = 80


class EcoventError(Exception):
    """Communication with the unit failed."""


class EcoventAuthError(EcoventError):
    """The unit rejected the request, normally because of a wrong password."""


def percentage_to_raw(percentage: int) -> int:
    """Convert 1-100 % to the raw speed the app sends for that percentage."""
    percentage = max(1, min(100, percentage))
    if percentage == 100:
        return 255
    if percentage == 99:
        return 250
    if percentage <= 4:
        return percentage * 3 - 1
    # Above 4 % the app's table alternates between 3 and 2 raw values per step.
    steps = percentage - 4
    return 11 + 5 * (steps // 2) + 3 * (steps % 2)


def raw_to_percentage(raw: int) -> int:
    """Convert a raw speed (0-255) to the percentage the app displays."""
    if raw <= 0:
        return 0
    return next(p for p in range(1, 101) if percentage_to_raw(p) >= raw)


def _params_with_page(params) -> list[tuple[int | None, int, bytes]]:
    """Return (page to switch to, low byte, value), switching only if needed."""
    result = []
    page = 0
    for param, value in params:
        high, low = param >> 8, param & 0xFF
        result.append((high if high != page else None, low, value))
        page = high
    return result


def encode_params(params) -> bytes:
    """Encode (parameter, value) pairs; reads use an empty value."""
    out = bytearray()
    for page, low, value in _params_with_page(params):
        if page is not None:
            out += bytes((CMD_PAGE, page))
        if len(value) > 1:
            out += bytes((CMD_SIZE, len(value)))
        out.append(low)
        out += value
    return bytes(out)


def checksum(body: bytes) -> bytes:
    """Return the checksum of everything after the FD FD header."""
    return (sum(body) & 0xFFFF).to_bytes(2, "little")


def build_packet(device_id: str, password: str, func: int, data: bytes) -> bytes:
    """Build a complete packet."""
    id_bytes, pwd_bytes = device_id.encode("ascii"), password.encode("ascii")
    body = (
        bytes((TYPE_LAN, len(id_bytes)))
        + id_bytes
        + bytes((len(pwd_bytes),))
        + pwd_bytes
        + bytes((func,))
        + data
    )
    return HEADER + body + checksum(body)


@dataclass
class Response:
    """A decoded reply."""

    device_id: str
    values: dict[int, bytes] = field(default_factory=dict)
    unsupported: set[int] = field(default_factory=set)


def parse_response(packet: bytes) -> Response:
    """Decode a reply; raises EcoventError if it is not valid."""
    if len(packet) < 8 or packet[:2] != HEADER:
        raise EcoventError("Not a Vento packet")
    if checksum(packet[2:-2]) != packet[-2:]:
        raise EcoventError("Bad checksum")
    data = packet[:-2]
    try:
        pos = 4 + data[3]
        response = Response(data[4:pos].decode("ascii", "replace"))
        pos += 1 + data[pos]
        func = data[pos]
        pos += 1
        page, size = 0, 1
        while True:
            if func == FUNC_RESPONSE_ERROR:
                raise EcoventAuthError("Request rejected, check the password")
            if func != FUNC_RESPONSE:
                raise EcoventError(f"Unexpected function 0x{func:02x}")
            if pos >= len(data):
                return response
            byte = data[pos]
            if byte == CMD_FUNC:
                func = data[pos + 1]
                pos += 2
            elif byte == CMD_PAGE:
                page = data[pos + 1]
                pos += 2
            elif byte == CMD_NOT_SUPPORTED:
                response.unsupported.add(page << 8 | data[pos + 1])
                pos += 2
            elif byte == CMD_SIZE:
                size = data[pos + 1]
                pos += 2
            elif byte == CMD_SIZE_EXT:
                size = int.from_bytes(data[pos + 1 : pos + 3], "little")
                pos += 3
            else:
                value = data[pos + 1 : pos + 1 + size]
                if len(value) != size:
                    raise EcoventError("Truncated packet")
                response.values[page << 8 | byte] = value
                pos += 1 + size
                size = 1
    except IndexError as err:
        raise EcoventError("Truncated packet") from err


@dataclass(frozen=True)
class DeviceState:
    """Values reported by a unit. Properties are None if not reported."""

    values: dict[int, bytes]

    def _int(self, param: int) -> int | None:
        value = self.values.get(param)
        return int.from_bytes(value, "little") if value else None

    def _bool(self, param: int) -> bool | None:
        value = self._int(param)
        return None if value is None else value != 0

    def _days_hours_minutes(self, param: int) -> tuple[int, int, int] | None:
        value = self.values.get(param)
        if not value or len(value) < 3:
            return None
        return int.from_bytes(value[2:4], "little"), value[1], value[0]

    @property
    def power(self) -> bool | None:
        """Whether the unit is switched on."""
        return self._bool(P_POWER)

    @property
    def speed_preset(self) -> str | None:
        """low/medium/high, or None when running at a manual speed."""
        return SPEED_PRESETS.get(self._int(P_SPEED_MODE))

    @property
    def percentage(self) -> int | None:
        """Set speed in percent, also while the unit is off."""
        mode = self._int(P_SPEED_MODE)
        if mode == SPEED_MANUAL:
            raw = self._int(P_MANUAL_SPEED)
        elif mode in SPEED_PRESETS:
            raw = self._int((P_SPEED_1, P_SPEED_2, P_SPEED_3)[mode - 1])
            if raw is None:  # older firmware: preset speeds are not readable
                return (33, 66, 100)[mode - 1]
        else:
            return None
        return None if raw is None else raw_to_percentage(raw)

    @property
    def airflow(self) -> str | None:
        """Airflow mode."""
        return AIRFLOWS.get(self._int(P_AIRFLOW))

    @property
    def filter_needs_service(self) -> bool | None:
        """Whether the filter reminder is active."""
        return self._bool(P_FILTER_STATE)

    @property
    def filter_time_left(self) -> tuple[int, int, int] | None:
        """Days, hours and minutes until the filter reminder."""
        return self._days_hours_minutes(P_FILTER_TIMER)

    @property
    def machine_hours(self) -> tuple[int, int, int] | None:
        """Total running time as days, hours and minutes."""
        return self._days_hours_minutes(P_MACHINE_HOURS)

    @property
    def alarm(self) -> str | None:
        """ok, alarm or low_battery."""
        value = self._int(P_ALARM)
        return None if value is None else ALARMS.get(value, f"unknown_{value}")

    @property
    def humidity(self) -> int | None:
        """Relative humidity in percent."""
        return self._int(P_HUMIDITY)

    @property
    def humidity_threshold(self) -> int | None:
        """Humidity above which the unit boosts."""
        return self._int(P_HUMIDITY_THRESHOLD)

    @property
    def humidity_sensor_enabled(self) -> bool | None:
        """Whether the unit reacts to its humidity sensor."""
        return self._bool(P_HUMIDITY_SENSOR)

    @property
    def humidity_exceeded(self) -> bool | None:
        """Whether humidity is above the threshold."""
        return self._bool(P_HUMIDITY_STATUS)

    @property
    def humidity_boost(self) -> bool | None:
        """Whether the unit runs faster than its set speed because of humidity."""
        parts = (self.power, self.humidity_sensor_enabled, self.humidity_exceeded)
        return None if None in parts else all(parts)

    @property
    def unit_type(self) -> str | None:
        """Model name."""
        value = self._int(P_UNIT_TYPE)
        return None if value is None else UNIT_TYPES.get(value, f"Unknown ({value})")


class EcoventClient:
    """Blocking client for one unit. Safe to use from several threads."""

    def __init__(
        self,
        host: str,
        port: int = 4000,
        password: str = "1111",
        device_id: str = DEFAULT_DEVICE_ID,
        timeout: float = 2.0,
        attempts: int = 3,
    ) -> None:
        self.host = host
        self.port = port
        self.device_id = device_id
        self._password = password
        self._timeout = timeout
        self._attempts = attempts
        self._lock = threading.Lock()

    def _packet(self, func: int, params) -> bytes:
        return build_packet(
            self.device_id, self._password, func, encode_params(params)
        )

    def _connect(self) -> socket.socket:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.connect((self.host, self.port))
        except OSError:
            sock.close()
            raise
        return sock

    def _request(self, func: int, params) -> Response:
        """Send a request and wait for its reply, retrying lost datagrams."""
        packet = self._packet(func, params)
        error: Exception | None = None
        with self._lock:
            for _ in range(self._attempts):
                try:
                    with self._connect() as sock:
                        sock.send(packet)
                        return self._receive(sock)
                except EcoventAuthError:
                    raise
                except (OSError, EcoventError) as err:
                    error = err
        raise EcoventError(
            f"No valid reply from {self.host}:{self.port}: {error or 'timeout'}"
        ) from error

    def _receive(self, sock: socket.socket) -> Response:
        deadline = time.monotonic() + self._timeout
        while (left := deadline - time.monotonic()) > 0:
            sock.settimeout(left)
            response = parse_response(sock.recv(4096))
            if self.device_id in (DEFAULT_DEVICE_ID, response.device_id):
                return response
        raise TimeoutError("timed out")

    def discover_id(self) -> str:
        """Ask the unit for its ID and use it from now on."""
        response = self._request(FUNC_READ, [(P_DEVICE_ID, b"")])
        value = response.values.get(P_DEVICE_ID)
        if not value:
            raise EcoventError(f"{self.host} did not report a device ID")
        self.device_id = value.decode("ascii", "replace")
        return self.device_id

    def read(self) -> DeviceState:
        """Read everything the integration uses."""
        response = self._request(FUNC_READ, [(p, b"") for p in POLLED_PARAMS])
        if P_POWER not in response.values:
            raise EcoventError(f"{self.host} did not report its power state")
        return DeviceState(response.values)

    def write(self, values: dict[int, int]) -> dict[int, bytes]:
        """Write one-byte parameters and return the values the unit confirmed."""
        response = self._request(
            FUNC_WRITE_READ, [(p, bytes((v,))) for p, v in values.items()]
        )
        if missing := [p for p in values if p not in response.values]:
            names = ", ".join(f"0x{p:02x}" for p in missing)
            raise EcoventError(f"{self.host} did not accept parameter {names}")
        return response.values

    def reset_filter(self) -> DeviceState:
        """Restart the filter timer and return the state after it."""
        # Write-only parameter: there is no reply, so check the reminder itself.
        packet = self._packet(FUNC_WRITE, [(P_RESET_FILTER, b"\x01")])
        for _ in range(self._attempts):
            with self._lock:
                try:
                    with self._connect() as sock:
                        sock.send(packet)
                except OSError as err:
                    raise EcoventError(f"Cannot reach {self.host}: {err}") from err
            time.sleep(1)
            state = self.read()
            if not state.filter_needs_service:
                return state
        raise EcoventError(f"{self.host} still reports the filter reminder")
