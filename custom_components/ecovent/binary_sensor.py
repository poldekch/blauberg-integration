"""Alerts and humidity boost."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.const import CONF_DEVICE_ID
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.typing import ConfigType, DiscoveryInfoType

from .coordinator import DATA_KEY, EcoventCoordinator, EcoventEntity


async def async_setup_platform(
    hass: HomeAssistant,
    config: ConfigType,
    async_add_entities: AddEntitiesCallback,
    discovery_info: DiscoveryInfoType | None = None,
) -> None:
    """Set up the binary sensors; called by the fan platform."""
    if discovery_info is None:
        return
    coordinator = hass.data[DATA_KEY].coordinators[discovery_info[CONF_DEVICE_ID]]
    async_add_entities(
        [FilterAlert(coordinator), AlarmAlert(coordinator), HumidityBoost(coordinator)]
    )


class FilterAlert(EcoventEntity, BinarySensorEntity):
    """On when the filter has to be cleaned or replaced."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_icon = "mdi:air-filter"

    def __init__(self, coordinator: EcoventCoordinator) -> None:
        super().__init__(coordinator, "filter")

    @property
    def is_on(self) -> bool | None:
        """Return whether the reminder is active."""
        return self.coordinator.data.filter_needs_service


class AlarmAlert(EcoventEntity, BinarySensorEntity):
    """On when the unit reports an alarm or a low battery."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(self, coordinator: EcoventCoordinator) -> None:
        super().__init__(coordinator, "alarm")

    @property
    def is_on(self) -> bool | None:
        """Return whether something is wrong."""
        alarm = self.coordinator.data.alarm
        return None if alarm is None else alarm != "ok"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return what is wrong: ok, alarm or low_battery."""
        return {"reason": self.coordinator.data.alarm}


class HumidityBoost(EcoventEntity, BinarySensorEntity):
    """On while the unit runs faster because of humidity."""

    _attr_device_class = BinarySensorDeviceClass.RUNNING
    _attr_icon = "mdi:fan-plus"

    def __init__(self, coordinator: EcoventCoordinator) -> None:
        super().__init__(coordinator, "humidity boost")

    @property
    def is_on(self) -> bool | None:
        """Return whether the unit is boosting."""
        return self.coordinator.data.humidity_boost
