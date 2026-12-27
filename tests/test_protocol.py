"""Protocol tests. Run: python -m unittest discover tests"""

import importlib.util
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).parent))
from fake_unit import DEVICE_ID, FakeUnit  # noqa: E402

path = Path(__file__).parents[1] / "custom_components" / "ecovent" / "protocol.py"
spec = importlib.util.spec_from_file_location("ecovent_protocol", path)
p = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = p
spec.loader.exec_module(p)


def app_speed_table():
    """The table built by the Blauberg Home app (Vento.CreateListManVal)."""
    table = [[0, 1, 2], [3, 4, 5], [6, 7, 8], [9, 10, 11]]
    num = 12
    for i in range(95):
        count = 3 if i % 2 == 0 else 2
        table.append(list(range(num, num + count)))
        num += count
    table[98].append(250)
    table.append([251, 252, 253, 254, 255])
    return table


class SpeedTest(unittest.TestCase):
    def test_matches_app(self):
        for index, raws in enumerate(app_speed_table()):
            self.assertEqual(p.percentage_to_raw(index + 1), raws[-1])
            for raw in raws:
                self.assertEqual(p.raw_to_percentage(raw), index + 1 if raw else 0)


class PacketTest(unittest.TestCase):
    def test_known_packet(self):
        # Read of parameter 0x7C, worked out by hand from the app's algorithm.
        body = b"\x02\x10DEFAULT_DEVICEID\x041111\x01\x7c"
        self.assertEqual(
            p.build_packet("DEFAULT_DEVICEID", "1111", 1, b"\x7c"),
            b"\xfd\xfd" + body + bytes((sum(body) % 256, sum(body) // 256)),
        )

    def test_pages(self):
        self.assertEqual(
            p.encode_params([(1, b""), (0x304, b""), (0x305, b""), (2, b"")]),
            b"\x01\xff\x03\x04\x05\xff\x00\x02",
        )

    def test_garbage(self):
        good = FakeUnit._reply(type("U", (), {"password": b"1111"}), 6, b"\x01\x01")
        self.assertEqual(p.parse_response(good).values, {1: b"\x01"})
        for i in range(len(good)):
            with self.assertRaises(p.EcoventError):
                p.parse_response(good[:i])
            bad = bytearray(good)
            bad[i] ^= 0x01
            with self.assertRaises(p.EcoventError):
                p.parse_response(bytes(bad))


class ClientTest(unittest.TestCase):
    def setUp(self):
        self.unit = FakeUnit()
        self.addCleanup(self.unit.close)
        self.client = p.EcoventClient("127.0.0.1", self.unit.port, timeout=0.2)

    def test_read(self):
        self.assertEqual(self.client.discover_id(), DEVICE_ID.decode())
        state = self.client.read()
        self.assertTrue(state.power)
        self.assertEqual(state.percentage, 10)
        self.assertIsNone(state.speed_preset)
        self.assertEqual(state.airflow, "heat_recovery")
        self.assertTrue(state.filter_needs_service)
        self.assertEqual(state.filter_time_left, (0, 0, 0))
        self.assertEqual(state.machine_hours, (300, 12, 30))
        self.assertEqual(state.alarm, "ok")
        self.assertEqual(state.humidity, 50)
        self.assertEqual(state.unit_type, "Vento Expert Duo A30-1 W V.2")
        self.assertIs(state.humidity_exceeded, False)

    def test_humidity_boost(self):
        for power, enabled, exceeded in ((1, 1, 1), (0, 1, 1), (1, 0, 1), (1, 1, 0)):
            self.unit.params.update(
                {1: bytes((power,)), 0x0F: bytes((enabled,)), 0x304: bytes((exceeded,))}
            )
            boost = self.client.read().humidity_boost
            self.assertIs(boost, bool(power and enabled and exceeded))
        del self.unit.params[0x304]
        self.assertIsNone(self.client.read().humidity_boost)

    def test_presets(self):
        for mode, name, percentage in ((1, "low", 33), (2, "medium", 67), (3, "high", 100)):
            self.unit.params[2] = bytes((mode,))
            state = self.client.read()
            self.assertEqual((state.speed_preset, state.percentage), (name, percentage))
        del self.unit.params[0x3A]  # not supported by this firmware
        self.unit.params[2] = b"\x01"
        self.assertEqual(self.client.read().percentage, 33)

    def test_write(self):
        self.assertEqual(self.client.write({2: 255, 0x44: 128, 1: 0})[1], b"\x00")
        self.assertEqual(self.unit.params[0x44], b"\x80")
        with self.assertRaises(p.EcoventError):
            self.client.write({0x99: 1})

    def test_lost_packets(self):
        self.unit.drop = 2
        self.assertTrue(self.client.read().power)
        self.unit.silent = True
        with self.assertRaises(p.EcoventError):
            self.client.read()

    def test_wrong_password(self):
        self.unit.password = b"2222"
        with self.assertRaises(p.EcoventAuthError):
            self.client.read()
        self.assertEqual(len(self.unit.requests), 1)

    def test_reset_filter(self):
        state = self.client.reset_filter()
        self.assertFalse(state.filter_needs_service)
        self.assertEqual(state.filter_time_left, (90, 0, 0))


if __name__ == "__main__":
    unittest.main()
