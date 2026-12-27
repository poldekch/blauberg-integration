"""Humidity control."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import CONF_DEVICE_ID
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.typing import ConfigType, DiscoveryInfoType

from .coordinator import DATA_KEY, EcoventCoordinator, EcoventEntity
from .protocol import P_HUMIDITY_SENSOR


async def async_setup_platform(
    hass: HomeAssistant,
    config: ConfigType,
    async_add_entities: AddEntitiesCallback,
    discovery_info: DiscoveryInfoType | None = None,
) -> None:
    """Set up the switch; called by the fan platform."""
    if discovery_info is None:
        return
    coordinator = hass.data[DATA_KEY].coordinators[discovery_info[CONF_DEVICE_ID]]
    async_add_entities([HumidityControlSwitch(coordinator)])


class HumidityControlSwitch(EcoventEntity, SwitchEntity):
    """Whether the unit speeds up when it is humid."""

    _attr_icon = "mdi:water-percent"

    def __init__(self, coordinator: EcoventCoordinator) -> None:
        super().__init__(coordinator, "humidity control")

    @property
    def is_on(self) -> bool | None:
        """Return whether the unit reacts to humidity."""
        return self.coordinator.data.humidity_sensor_enabled

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Let the unit react to humidity."""
        await self.coordinator.async_write({P_HUMIDITY_SENSOR: 1})

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Stop the unit reacting to humidity."""
        await self.coordinator.async_write({P_HUMIDITY_SENSOR: 0})
