"""Print what a unit reports. Read-only: never changes a setting.

Usage: python tools/probe.py IP [PASSWORD]
"""

import importlib.util
from pathlib import Path
import sys

# Loaded by path: the integration's select.py must not shadow Python's own.
path = Path(__file__).parents[1] / "custom_components" / "ecovent" / "protocol.py"
spec = importlib.util.spec_from_file_location("ecovent_protocol", path)
protocol = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = protocol
spec.loader.exec_module(protocol)

if len(sys.argv) < 2:
    sys.exit(__doc__)
client = protocol.EcoventClient(sys.argv[1], password=(sys.argv[2:] or ["1111"])[0])
try:
    print("device id:", client.discover_id())
    state = client.read()
except protocol.EcoventError as err:
    sys.exit(f"Failed: {err}")
for name, prop in vars(protocol.DeviceState).items():
    if isinstance(prop, property):
        print(f"{name}: {getattr(state, name)}")
print("raw:", {f"0x{k:02x}": v.hex() for k, v in state.values.items()})
