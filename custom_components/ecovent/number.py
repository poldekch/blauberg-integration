"""Humidity threshold."""

from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.const import CONF_DEVICE_ID, PERCENTAGE
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.typing import ConfigType, DiscoveryInfoType

from .coordinator import DATA_KEY, EcoventCoordinator, EcoventEntity
from .protocol import MAX_HUMIDITY_THRESHOLD, MIN_HUMIDITY_THRESHOLD, P_HUMIDITY_THRESHOLD


async def async_setup_platform(
    hass: HomeAssistant,
    config: ConfigType,
    async_add_entities: AddEntitiesCallback,
    discovery_info: DiscoveryInfoType | None = None,
) -> None:
    """Set up the threshold; called by the fan platform."""
    if discovery_info is None:
        return
    coordinator = hass.data[DATA_KEY].coordinators[discovery_info[CONF_DEVICE_ID]]
    async_add_entities([HumidityThresholdNumber(coordinator)])


class HumidityThresholdNumber(EcoventEntity, NumberEntity):
    """Humidity above which the unit speeds up."""

    _attr_icon = "mdi:water-percent-alert"
    _attr_mode = NumberMode.SLIDER
    _attr_native_max_value = MAX_HUMIDITY_THRESHOLD
    _attr_native_min_value = MIN_HUMIDITY_THRESHOLD
    _attr_native_step = 1
    _attr_native_unit_of_measurement = PERCENTAGE

    def __init__(self, coordinator: EcoventCoordinator) -> None:
        super().__init__(coordinator, "humidity threshold")

    @property
    def native_value(self) -> int | None:
        """Return the threshold."""
        return self.coordinator.data.humidity_threshold

    async def async_set_native_value(self, value: float) -> None:
        """Set the threshold."""
        await self.coordinator.async_write({P_HUMIDITY_THRESHOLD: int(value)})
