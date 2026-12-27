"""End-to-end check in a real Home Assistant with two simulated units.

docker run --rm -v "$PWD:/repo:ro" --entrypoint python3 \
    ghcr.io/home-assistant/home-assistant:stable /repo/tests/ha_check.py

Or run it with any Python that has the homeassistant package.
"""

import asyncio
import logging
from pathlib import Path
import shutil
import sys
import tempfile
import types

sys.path.insert(0, str(Path(__file__).parent))
from fake_unit import FakeUnit  # noqa: E402

if sys.platform == "win32":  # Home Assistant only needs these to run for real
    for name in ("fcntl", "resource"):
        sys.modules[name] = types.ModuleType(name)

from homeassistant import bootstrap, loader  # noqa: E402
from homeassistant.config import async_hass_config_yaml  # noqa: E402
from homeassistant.config_entries import ConfigEntries  # noqa: E402
from homeassistant.core import HomeAssistant  # noqa: E402
from homeassistant.exceptions import HomeAssistantError  # noqa: E402
from homeassistant.helpers import entity_registry  # noqa: E402
from homeassistant.helpers.service import async_get_all_descriptions  # noqa: E402
from homeassistant.helpers.translation import async_get_translations  # noqa: E402
from homeassistant.setup import async_setup_component  # noqa: E402

FAN = "fan.bedroom_fan"
YAML = """
fan:
  - platform: ecovent
    name: Bedroom fan
    ip_address: "127.0.0.1"
    port: {port}
    scan_interval: 1
  - platform: ecovent
    name: Offline fan
    ip_address: "127.0.0.1"
    port: 9
"""


async def main():
    unit = FakeUnit()
    config = Path(tempfile.mkdtemp())
    (config / "configuration.yaml").write_text(YAML.format(port=unit.port))
    repo = Path(__file__).parents[1]
    shutil.copytree(repo / "custom_components", config / "custom_components")
    # Only what the integration needs, not Home Assistant's default components.
    logging.basicConfig(level=logging.WARNING)
    hass = HomeAssistant(str(config))
    hass.config.skip_pip = True
    loader.async_setup(hass)
    hass.config_entries = ConfigEntries(hass, {})
    await bootstrap.async_load_base_functionality(hass)
    yaml_config = await async_hass_config_yaml(hass)
    await async_setup_component(hass, "homeassistant", yaml_config)
    check_setup = await async_setup_component(hass, "fan", yaml_config)
    await hass.async_start()
    await asyncio.sleep(2)

    def check(what, got, want):
        print("ok  " if got == want else "FAIL", what, repr(got))
        if got != want:
            check.failed = True

    check.failed = False
    check("setup", check_setup, True)

    async def call(domain, service, entity=FAN, **data):
        await hass.services.async_call(
            domain, service, {"entity_id": entity, **data}, blocking=True
        )
        return hass.states.get(FAN)

    for state in hass.states.async_all(
        ("fan", "select", "binary_sensor", "switch", "number", "sensor")
    ):
        print("    ", state.entity_id, state.state, dict(state.attributes))
    state = hass.states.get(FAN)
    check("on", state.state, "on")
    check("percentage", state.attributes["percentage"], 10)
    check("machine hours", state.attributes["machine_hours"], "300d 12h 30m")
    check("filter", hass.states.get("binary_sensor.bedroom_fan_filter").state, "on")
    check("alarm", hass.states.get("binary_sensor.bedroom_fan_alarm").state, "off")
    boost = "binary_sensor.bedroom_fan_humidity_boost"
    check("boost off", hass.states.get(boost).state, "off")
    check("offline unit skipped", hass.states.get("fan.offline_fan"), None)

    def sensors():
        names = ("humidity", "filter_time_left", "running_hours")
        states = [hass.states.get(f"sensor.bedroom_fan_{name}") for name in names]
        return [(s.state, s.attributes["unit_of_measurement"]) for s in states]

    check("sensors", sensors(), [("50", "%"), ("0.0", "d"), ("7212.5", "h")])

    # What the automations and dashboards do.
    state = await call("fan", "set_percentage", percentage=0)
    check("off", (state.state, state.attributes["percentage"]), ("off", 0))
    state = await call("fan", "set_percentage", percentage="{{ 33 }}".strip("{ }"))
    check("33 %", (state.state, state.attributes["percentage"]), ("on", 33))
    state = await call("fan", "turn_on", percentage=50)
    check("turn_on while on", state.attributes["percentage"], 50)
    state = await call("fan", "turn_off")
    check("turn_off", (state.state, unit.params[1]), ("off", b"\x00"))
    state = await call("fan", "turn_on")
    check("keeps speed", (state.state, state.attributes["percentage"]), ("on", 50))
    state = await call("fan", "set_preset_mode", preset_mode="medium")
    check("preset", (state.attributes["preset_mode"], unit.params[2]), ("medium", b"\x02"))

    await call("select", "select_option", "select.bedroom_fan_airflow", option="air_supply")
    check("airflow select", unit.params[0xB7], b"\x02")
    state = await call("ecovent", "set_airflow", airflow="heat_recovery")
    check("set_airflow", state.attributes["airflow"], "heat_recovery")
    await call("ecovent", "humidity_sensor_turn_on")
    await call("ecovent", "set_humidity_sensor_treshold_percentage", percentage=60)
    check("humidity", (unit.params[0x0F], unit.params[0x19]), (b"\x01", b"\x3c"))

    switch, number = "switch.bedroom_fan_humidity_control", "number.bedroom_fan_humidity_threshold"
    check("humidity entities", [hass.states.get(e).state for e in (switch, number)], ["on", "60"])
    await call("switch", "turn_off", switch)
    await call("number", "set_value", number, value=45)
    check("humidity set", (unit.params[0x0F], unit.params[0x19]), (b"\x00", b"\x2d"))
    check("humidity shown", [hass.states.get(e).state for e in (switch, number)], ["off", "45"])
    await call("switch", "turn_on", switch)
    check("humidity on", (hass.states.get(switch).state, unit.params[0x0F]), ("on", b"\x01"))

    await call("ecovent", "clear_filter_reminder")
    check("reset", hass.states.get("binary_sensor.bedroom_fan_filter").state, "off")
    check("filter days", sensors()[1], ("90.0", "d"))

    # Changed on the unit or in the app.
    unit.params[0x0304] = b"\x01"
    await asyncio.sleep(2)
    check("boost on", hass.states.get(boost).state, "on")
    unit.params[0x0F], unit.params[0x19] = b"\x00", b"\x50"
    unit.params[0x83], unit.params[2], unit.params[0x44] = b"\x02", b"\xff", b"\xff"
    await asyncio.sleep(3)
    alarm = hass.states.get("binary_sensor.bedroom_fan_alarm")
    check("alarm", (alarm.state, alarm.attributes["reason"]), ("on", "low_battery"))
    check("remote humidity", [hass.states.get(e).state for e in (switch, number)], ["off", "80"])
    check("boost ends", hass.states.get(boost).state, "off")
    check("remote speed", hass.states.get(FAN).attributes["percentage"], 100)

    unit.silent = True
    try:
        await call("fan", "turn_off")
        check("error raised", False, True)
    except HomeAssistantError as err:
        check("error raised", "No valid reply" in str(err), True)
    await asyncio.sleep(9)
    check("unavailable", hass.states.get(FAN).state, "unavailable")
    unit.silent = False
    await asyncio.sleep(3)
    check("recovered", hass.states.get(FAN).state, "on")

    entry = entity_registry.async_get(hass).async_get(FAN)
    check("registry id", (entry.platform, entry.unique_id), ("ecovent", "0011223344556677"))
    # Every option in the dropdowns has a label.
    labels = await async_get_translations(hass, "en", "entity")
    for entity_id, attribute, path in (
        (FAN, "preset_modes", "state_attributes.preset_mode.state"),
        ("select.bedroom_fan_airflow", "options", "state"),
    ):
        entry = entity_registry.async_get(hass).async_get(entity_id)
        prefix = f"component.ecovent.entity.{entry.domain}.{entry.translation_key}.{path}"
        options = hass.states.get(entity_id).attributes[attribute]
        shown = [labels.get(f"{prefix}.{option}") for option in options]
        check(f"{entry.domain} labels", None not in shown and len(shown) == 3, True)
        print("    ", shown)

    described = (await async_get_all_descriptions(hass))["ecovent"]
    check("services.yaml", all(d.get("description") for d in described.values()), True)
    await hass.async_stop(force=True)
    print("FAILED" if check.failed else "ALL PASSED")
    return check.failed


sys.exit(asyncio.run(main()))
