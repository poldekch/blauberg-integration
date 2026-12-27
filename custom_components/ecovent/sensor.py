"""Humidity, filter time left and running hours."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import CONF_DEVICE_ID, PERCENTAGE, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.typing import ConfigType, DiscoveryInfoType

from .coordinator import DATA_KEY, EcoventCoordinator, EcoventEntity
from .protocol import DeviceState


def _hours(value: tuple[int, int, int] | None) -> float | None:
    if value is None:
        return None
    days, hours, minutes = value
    return days * 24 + hours + minutes / 60


def _filter_days(state: DeviceState) -> float | None:
    hours = _hours(state.filter_time_left)
    return None if hours is None else round(hours / 24, 1)


def _running_hours(state: DeviceState) -> float | None:
    hours = _hours(state.machine_hours)
    return None if hours is None else round(hours, 1)


@dataclass(frozen=True, kw_only=True)
class EcoventSensorDescription(SensorEntityDescription):
    """Describes a sensor; the key is also the end of its name."""

    value: Callable[[DeviceState], float | None]


SENSORS = (
    EcoventSensorDescription(
        key="humidity",
        device_class=SensorDeviceClass.HUMIDITY,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value=lambda state: state.humidity,
    ),
    EcoventSensorDescription(
        key="filter time left",
        device_class=SensorDeviceClass.DURATION,
        icon="mdi:air-filter",
        native_unit_of_measurement=UnitOfTime.DAYS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value=_filter_days,
    ),
    EcoventSensorDescription(
        key="running hours",
        device_class=SensorDeviceClass.DURATION,
        icon="mdi:timer-outline",
        native_unit_of_measurement=UnitOfTime.HOURS,
        state_class=SensorStateClass.TOTAL_INCREASING,
        suggested_display_precision=0,
        value=_running_hours,
    ),
)


async def async_setup_platform(
    hass: HomeAssistant,
    config: ConfigType,
    async_add_entities: AddEntitiesCallback,
    discovery_info: DiscoveryInfoType | None = None,
) -> None:
    """Set up the sensors; called by the fan platform."""
    if discovery_info is None:
        return
    coordinator = hass.data[DATA_KEY].coordinators[discovery_info[CONF_DEVICE_ID]]
    async_add_entities([EcoventSensor(coordinator, sensor) for sensor in SENSORS])


class EcoventSensor(EcoventEntity, SensorEntity):
    """A value reported by the unit."""

    entity_description: EcoventSensorDescription

    def __init__(
        self, coordinator: EcoventCoordinator, description: EcoventSensorDescription
    ) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> float | None:
        """Return the current value."""
        return self.entity_description.value(self.coordinator.data)
