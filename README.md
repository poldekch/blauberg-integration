# Blauberg Vento for Home Assistant

[![CI](https://github.com/poldekch/blauberg-integration/actions/workflows/ci.yml/badge.svg)](https://github.com/poldekch/blauberg-integration/actions/workflows/ci.yml)
[![Marketplace custom](https://img.shields.io/badge/Marketplace-custom-orange.svg)](https://www.home-assistant.io/integrations/marketplace/)

Control and monitor Blauberg Vento Expert ventilation units over your local
network. No cloud account is needed.

- Turn units on and off, and set the speed and airflow mode
- See the actual speed, including changes made in the app or on the unit
- Let units speed up by themselves when it is humid
- Track humidity, running hours and the time left until the filter is due
- Get alerts for the filter, unit alarms and a low battery

## Supported units

| Unit | Reported type |
| --- | --- |
| Vento Expert A50-1 / A85-1 / A100-1 W V.2 | 3 |
| Vento Expert Duo A30-1 W V.2 | 4 |
| Vento Expert A30 W V.2 | 5 |

Other brands of the same units, such as Vents TwinFresh Expert, use the same
protocol and may work, but are untested.

## Installation

You need Home Assistant 2026.12 or newer. The integration is installed through the
[Marketplace](https://www.home-assistant.io/integrations/marketplace/), which is
built into Home Assistant and replaces HACS.

1. Go to **Settings** > **Marketplace** and accept the warning if you see one.
2. Select **Add from link**, enter
   `https://github.com/poldekch/blauberg-integration`, and select **Add**. The
   Marketplace asks you to connect your GitHub account if you have not yet.
3. Open **Blauberg Vento** in the list and install it. Once it is added, this
   button opens it too:

   [![Open in the Marketplace](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=poldekch&repository=blauberg-integration&category=integration)
4. Add your units to `configuration.yaml` as shown below.
5. Restart Home Assistant.

Updates then appear under **Settings** > **Updates**.

### Replacing 49jan/hass-ecovent

This integration uses the same `ecovent` platform and YAML as
[49jan/hass-ecovent](https://github.com/49jan/hass-ecovent), so entity IDs,
automations and dashboards carry over. The Marketplace refuses to install both,
so uninstall the old one first:

1. In **Settings** > **Marketplace**, open the old integration, then select the
   three-dot menu > **Uninstall**. Keep your YAML, and **do not restart yet**,
   even if Home Assistant suggests it.
2. Install this one as above, then restart.

What is different:

- The fan preset `on` is replaced by `low`, `medium` and `high`.
- `machine_hours` no longer starts again from 0 after 255 days, so it may jump up.

## Configuration

```yaml
fan:
  - platform: ecovent
    name: Bedroom fan
    ip_address: "192.0.2.10"
```

| Option | Required | Default | Description |
| --- | --- | --- | --- |
| `ip_address` | yes | | Address of the unit. Give it a fixed address in your router. |
| `name` | no | `ecofanv2` | Name; also used for the entity IDs. |
| `password` | no | `1111` | Device password, as set in the Blauberg Home app. |
| `device_id` | no | read from the unit | 16-character device ID. |
| `port` | no | `4000` | UDP port. |
| `scan_interval` | no | `30` | Seconds between updates. |

If you changed the password, keep it in `secrets.yaml` and use
`password: !secret blauberg_password`.

## Entities

Each unit gets ten entities. For a unit named "Bedroom fan":

| Entity | Description |
| --- | --- |
| `fan.bedroom_fan` | On/off, speed in percent, and the presets `low`, `medium` and `high` stored in the unit |
| `select.bedroom_fan_airflow` | `ventilation`, `heat_recovery` or `air_supply` |
| `switch.bedroom_fan_humidity_control` | Whether the unit speeds up when humidity is above the threshold |
| `number.bedroom_fan_humidity_threshold` | Humidity threshold, 40-80 % |
| `binary_sensor.bedroom_fan_humidity_boost` | On while the unit runs faster because of humidity; the fan entity keeps showing the set speed |
| `sensor.bedroom_fan_humidity` | Humidity measured by the unit |
| `sensor.bedroom_fan_filter_time_left` | Days until the filter reminder |
| `sensor.bedroom_fan_running_hours` | Total running time in hours |
| `binary_sensor.bedroom_fan_filter` | On when the filter needs cleaning or replacing |
| `binary_sensor.bedroom_fan_alarm` | On when there is a problem; the attribute `reason` is `alarm` or `low_battery` |

Dashboards show friendly labels such as "Heat recovery". In automations, use the
values from the table, such as `heat_recovery`.

A speed of 0 turns the unit off. The lowest speed is 5 %, as in the app.

The fan also has humidity, running time and filter time left as attributes, for
existing dashboards and automations.

## Actions

| Action | Description |
| --- | --- |
| `ecovent.set_airflow` | Set `airflow` to `ventilation`, `heat_recovery` or `air_supply` |
| `ecovent.clear_filter_reminder` | Clear the filter reminder and restart its timer |
| `ecovent.humidity_sensor_turn_on` | Let the unit speed up when it is humid |
| `ecovent.humidity_sensor_turn_off` | Stop reacting to humidity |
| `ecovent.set_humidity_sensor_treshold_percentage` | Set the humidity threshold, `percentage` 40-80 |

## Example: filter notification

```yaml
automation:
  - alias: Filter reminder
    triggers:
      - trigger: state
        entity_id: binary_sensor.bedroom_fan_filter
        to: "on"
    actions:
      - action: notify.persistent_notification
        data:
          message: Clean or replace the filter of the bedroom fan.
```

## Troubleshooting

**The entities are missing or unavailable.** Check the IP address and password,
and that Home Assistant can reach the unit on UDP port 4000. This matters if
the unit is on a separate network or VLAN. Home Assistant keeps retrying.

**A value looks wrong.** Run this on a computer with Python 3.10 or newer. It
prints what the unit reports and never changes anything:

```shell
python tools/probe.py IP [PASSWORD]
```

When you [open an issue](https://github.com/poldekch/blauberg-integration/issues), include the output but
remove the device ID.

## Development

```shell
python -m unittest discover tests   # protocol, against a simulated unit
docker run --rm -v "$PWD:/repo:ro" --entrypoint python3 \
  ghcr.io/home-assistant/home-assistant:stable /repo/tests/ha_check.py
```

To release, raise `version` in `custom_components/ecovent/manifest.json` and
push to `main`. Once the checks pass, CI publishes the release and the
Marketplace offers the update.

## Credits and licence

Based on the work of [49jan/hass-ecovent](https://github.com/49jan/hass-ecovent).
[MIT licence](LICENSE). This project is not affiliated with Blauberg.
