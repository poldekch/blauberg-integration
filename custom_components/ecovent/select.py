"""Airflow mode."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.const import CONF_DEVICE_ID
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.typing import ConfigType, DiscoveryInfoType

from .coordinator import DATA_KEY, EcoventCoordinator, EcoventEntity
from .protocol import AIRFLOWS, P_AIRFLOW


async def async_setup_platform(
    hass: HomeAssistant,
    config: ConfigType,
    async_add_entities: AddEntitiesCallback,
    discovery_info: DiscoveryInfoType | None = None,
) -> None:
    """Set up the airflow select; called by the fan platform."""
    if discovery_info is None:
        return
    coordinator = hass.data[DATA_KEY].coordinators[discovery_info[CONF_DEVICE_ID]]
    async_add_entities([AirflowSelect(coordinator)])


class AirflowSelect(EcoventEntity, SelectEntity):
    """Ventilation, heat recovery or air supply."""

    _attr_icon = "mdi:swap-horizontal"
    _attr_options = list(AIRFLOWS.values())
    _attr_translation_key = "airflow"

    def __init__(self, coordinator: EcoventCoordinator) -> None:
        super().__init__(coordinator, "airflow")

    @property
    def current_option(self) -> str | None:
        """Return the current mode."""
        return self.coordinator.data.airflow

    async def async_select_option(self, option: str) -> None:
        """Set the mode."""
        value = next(v for v, name in AIRFLOWS.items() if name == option)
        await self.coordinator.async_write({P_AIRFLOW: value})
