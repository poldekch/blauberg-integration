"""A simulated Vento unit. Shares no code with the integration on purpose."""

import socket
import threading

DEVICE_ID = b"0011223344556677"


class FakeUnit:
    def __init__(self, password=b"1111", port=0):
        self.password = password
        self.params = {
            0x01: b"\x01", 0x02: b"\xff", 0x0F: b"\x00", 0x19: b"\x46",
            0x25: b"\x32", 0x3A: b"\x54", 0x3C: b"\xa9", 0x3E: b"\xff",
            0x44: b"\x1a", 0x64: b"\x00\x00\x00", 0x7C: DEVICE_ID,
            0x7E: bytes((30, 12, 0x2C, 0x01)),  # 300 d 12 h 30 m
            0x83: b"\x00", 0x88: b"\x01", 0xB7: b"\x01", 0xB9: b"\x04\x00",
            0x0304: b"\x00",
        }
        self.write_only = {0x65}
        self.drop = 0  # ignore this many requests
        self.silent = False
        self.requests = []
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(("127.0.0.1", port))
        self.port = self.sock.getsockname()[1]
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        while True:
            try:
                data, addr = self.sock.recvfrom(4096)
            except ConnectionResetError:  # Windows: the client has gone
                continue
            except OSError:
                return
            self.requests.append(data)
            if self.silent:
                continue
            if self.drop:
                self.drop -= 1
                continue
            reply = self._handle(data)
            if reply:
                self.sock.sendto(reply, addr)

    def close(self):
        self.sock.close()

    def _handle(self, d):
        total = sum(d[2:-2])
        assert d[:3] == b"\xfd\xfd\x02"
        assert d[-2:] == bytes((total & 255, total >> 8 & 255))
        i = 4 + d[3]
        dev, pwd = d[4:i], d[i + 1 : i + 1 + d[i]]
        i += 1 + d[i]
        func, body = d[i], d[i + 1 : -2]
        if dev not in (DEVICE_ID, b"DEFAULT_DEVICEID"):
            return None
        if pwd != self.password:
            return self._reply(7, b"")
        out, i, page, size = b"", 0, 0, 1
        while i < len(body):
            b = body[i]
            if b == 0xFF:
                page, i = body[i + 1], i + 2
                continue
            if b == 0xFE:
                size, i = body[i + 1], i + 2
                continue
            i += 1
            param = page * 256 + b
            if func in (2, 3):
                value, i = body[i : i + size], i + size
                size = 1
                if param == 0x65:
                    assert value == b"\x01"
                    self.params[0x88] = b"\x00"
                    self.params[0x64] = bytes((0, 0, 90))
                elif param in self.params:
                    self.params[param] = value
            if param in self.params:
                v = self.params[param]
                out += bytes((255, page)) if page else b""
                out += (bytes((254, len(v))) if len(v) > 1 else b"") + bytes((b,)) + v
            else:
                out += bytes((0xFD, b))
        return None if func == 2 else self._reply(6, out)

    def _reply(self, func, out):
        b = b"\x02\x10" + DEVICE_ID + bytes((len(self.password),)) + self.password
        b += bytes((func,)) + out
        return b"\xfd\xfd" + b + bytes((sum(b) & 255, sum(b) >> 8 & 255))
