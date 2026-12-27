"""Fan entity: power and speed. Sets up the other platforms too."""

from __future__ import annotations

from datetime import timedelta
import ipaddress
from typing import Any

import voluptuous as vol

from homeassistant.components.fan import (
    ATTR_PERCENTAGE,
    PLATFORM_SCHEMA as FAN_PLATFORM_SCHEMA,
    FanEntity,
    FanEntityFeature,
)
from homeassistant.const import (
    CONF_DEVICE_ID,
    CONF_IP_ADDRESS,
    CONF_NAME,
    CONF_PASSWORD,
    CONF_PORT,
    CONF_SCAN_INTERVAL,
    Platform,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import PlatformNotReady
from homeassistant.helpers import config_validation as cv, entity_platform
from homeassistant.helpers.discovery import async_load_platform
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.typing import ConfigType, DiscoveryInfoType

from .const import (
    DEFAULT_NAME,
    DEFAULT_PASSWORD,
    DEFAULT_PORT,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    SERVICE_CLEAR_FILTER_REMINDER,
    SERVICE_HUMIDITY_SENSOR_TURN_OFF,
    SERVICE_HUMIDITY_SENSOR_TURN_ON,
    SERVICE_SET_AIRFLOW,
    SERVICE_SET_HUMIDITY_THRESHOLD,
)
from .coordinator import DATA_KEY, EcoventCoordinator, EcoventEntity
from .protocol import (
    AIRFLOWS,
    DEFAULT_DEVICE_ID,
    MAX_HUMIDITY_THRESHOLD,
    MIN_HUMIDITY_THRESHOLD,
    MIN_PERCENTAGE,
    P_AIRFLOW,
    P_HUMIDITY_SENSOR,
    P_HUMIDITY_THRESHOLD,
    P_MANUAL_SPEED,
    P_POWER,
    P_SPEED_MODE,
    SPEED_MANUAL,
    SPEED_PRESETS,
    EcoventClient,
    EcoventError,
    percentage_to_raw,
)

PLATFORM_SCHEMA = FAN_PLATFORM_SCHEMA.extend(
    {
        vol.Required(CONF_IP_ADDRESS): vol.All(ipaddress.ip_address, cv.string),
        vol.Optional(CONF_NAME, default=DEFAULT_NAME): cv.string,
        vol.Optional(CONF_DEVICE_ID, default=DEFAULT_DEVICE_ID): cv.string,
        vol.Optional(CONF_PORT, default=DEFAULT_PORT): cv.port,
        vol.Optional(CONF_PASSWORD, default=DEFAULT_PASSWORD): cv.string,
    }
)

OTHER_PLATFORMS = (
    Platform.BINARY_SENSOR,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
)

PRESET_TO_MODE = {name: mode for mode, name in SPEED_PRESETS.items()}
AIRFLOW_TO_VALUE = {name: value for value, name in AIRFLOWS.items()}


async def async_setup_platform(
    hass: HomeAssistant,
    config: ConfigType,
    async_add_entities: AddEntitiesCallback,
    discovery_info: DiscoveryInfoType | None = None,
) -> None:
    """Set up one unit."""
    client = EcoventClient(
        config[CONF_IP_ADDRESS],
        config[CONF_PORT],
        config[CONF_PASSWORD],
        config[CONF_DEVICE_ID],
    )
    if client.device_id == DEFAULT_DEVICE_ID:
        try:
            await hass.async_add_executor_job(client.discover_id)
        except EcoventError as err:
            raise PlatformNotReady(str(err)) from err

    coordinator = EcoventCoordinator(
        hass,
        client,
        config[CONF_NAME],
        config.get(CONF_SCAN_INTERVAL) or timedelta(seconds=DEFAULT_SCAN_INTERVAL),
    )
    await coordinator.async_refresh()
    if not coordinator.last_update_success:
        raise PlatformNotReady(str(coordinator.last_exception))

    async_add_entities([EcoventFan(coordinator)])

    data = hass.data[DATA_KEY]
    data.coordinators[client.device_id] = coordinator
    for platform in OTHER_PLATFORMS:
        hass.async_create_task(
            async_load_platform(
                hass,
                platform,
                DOMAIN,
                {CONF_DEVICE_ID: client.device_id},
                data.config,
            )
        )

    register = entity_platform.async_get_current_platform().async_register_entity_service
    register(
        SERVICE_SET_AIRFLOW,
        {vol.Required("airflow"): vol.In(AIRFLOW_TO_VALUE)},
        "async_set_airflow",
    )
    register(SERVICE_CLEAR_FILTER_REMINDER, {}, "async_clear_filter_reminder")
    register(SERVICE_HUMIDITY_SENSOR_TURN_ON, {}, "async_humidity_sensor_turn_on")
    register(SERVICE_HUMIDITY_SENSOR_TURN_OFF, {}, "async_humidity_sensor_turn_off")
    register(
        SERVICE_SET_HUMIDITY_THRESHOLD,
        {
            vol.Required(ATTR_PERCENTAGE): vol.All(
                vol.Coerce(int),
                vol.Range(min=MIN_HUMIDITY_THRESHOLD, max=MAX_HUMIDITY_THRESHOLD),
            )
        },
        "async_set_humidity_threshold",
    )


def _duration(value: tuple[int, int, int] | None) -> str | None:
    return None if value is None else "{}d {}h {}m".format(*value)


def _percent(value: int | None) -> str | None:
    return None if value is None else f"{value} %"


def _on_off(value: bool | None) -> str | None:
    return None if value is None else ("on" if value else "off")


class EcoventFan(EcoventEntity, FanEntity):
    """A ventilation unit."""

    _attr_supported_features = (
        FanEntityFeature.SET_SPEED
        | FanEntityFeature.PRESET_MODE
        | FanEntityFeature.TURN_ON
        | FanEntityFeature.TURN_OFF
    )
    _attr_preset_modes = list(PRESET_TO_MODE)
    _attr_translation_key = "unit"

    @property
    def is_on(self) -> bool | None:
        """Return whether the unit is running."""
        return self.coordinator.data.power

    @property
    def percentage(self) -> int | None:
        """Return the current speed; 0 when off."""
        state = self.coordinator.data
        return state.percentage if state.power else 0

    @property
    def preset_mode(self) -> str | None:
        """Return the speed preset; None at a manual speed."""
        return self.coordinator.data.speed_preset

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the same attributes as version 1 of the integration."""
        state = self.coordinator.data
        return {
            "airflow_modes": AIRFLOWS,
            "device_id": self.coordinator.client.device_id,
            "unit_type": state.unit_type,
            "airflow": state.airflow,
            "humidity": _percent(state.humidity),
            "humidity_sensor_status": _on_off(state.humidity_exceeded),
            "humidity_sensor_treshold": _percent(state.humidity_threshold),
            "filter_replacement_status": _on_off(state.filter_needs_service),
            "filter_timer_countdown": _duration(state.filter_time_left),
            "machine_hours": _duration(state.machine_hours),
        }

    async def async_turn_on(
        self,
        percentage: int | None = None,
        preset_mode: str | None = None,
        **kwargs: Any,
    ) -> None:
        """Turn on, at the last speed unless one is given."""
        if preset_mode is not None:
            await self.async_set_preset_mode(preset_mode)
        elif percentage is not None:
            await self.async_set_percentage(percentage)
        else:
            await self.coordinator.async_write({P_POWER: 1})

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn off."""
        await self.coordinator.async_write({P_POWER: 0})

    async def async_set_percentage(self, percentage: int) -> None:
        """Run at a manual speed; 0 turns the unit off."""
        if percentage == 0:
            await self.async_turn_off()
            return
        await self.coordinator.async_write(
            {
                P_SPEED_MODE: SPEED_MANUAL,
                P_MANUAL_SPEED: percentage_to_raw(max(percentage, MIN_PERCENTAGE)),
                P_POWER: 1,
            }
        )

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        """Run at one of the unit's own three speeds."""
        await self.coordinator.async_write(
            {P_SPEED_MODE: PRESET_TO_MODE[preset_mode], P_POWER: 1}
        )

    async def async_set_airflow(self, airflow: str) -> None:
        """Set the airflow mode."""
        await self.coordinator.async_write({P_AIRFLOW: AIRFLOW_TO_VALUE[airflow]})

    async def async_clear_filter_reminder(self) -> None:
        """Clear the filter reminder and restart its timer."""
        await self.coordinator.async_reset_filter()

    async def async_humidity_sensor_turn_on(self) -> None:
        """Let the unit react to humidity."""
        await self.coordinator.async_write({P_HUMIDITY_SENSOR: 1})

    async def async_humidity_sensor_turn_off(self) -> None:
        """Stop the unit reacting to humidity."""
        await self.coordinator.async_write({P_HUMIDITY_SENSOR: 0})

    async def async_set_humidity_threshold(self, percentage: int) -> None:
        """Set the humidity above which the unit boosts."""
        await self.coordinator.async_write({P_HUMIDITY_THRESHOLD: percentage})
