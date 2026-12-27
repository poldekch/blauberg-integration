"""Polling and commands for one unit."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import timedelta
import logging
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.typing import ConfigType
from homeassistant.helpers.update_coordinator import (
    CoordinatorEntity,
    DataUpdateCoordinator,
    UpdateFailed,
)
from homeassistant.util.hass_dict import HassKey

from .const import DOMAIN
from .protocol import DeviceState, EcoventClient, EcoventError

_LOGGER = logging.getLogger(__name__)


class EcoventCoordinator(DataUpdateCoordinator[DeviceState]):
    """Polls a unit and sends commands to it."""

    def __init__(
        self,
        hass: HomeAssistant,
        client: EcoventClient,
        name: str,
        update_interval: timedelta,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=None,
            name=f"{DOMAIN} {name}",
            update_interval=update_interval,
        )
        self.client = client
        self.device_name = name

    async def _async_update_data(self) -> DeviceState:
        try:
            return await self.hass.async_add_executor_job(self.client.read)
        except EcoventError as err:
            raise UpdateFailed(str(err)) from err

    async def _async_command(self, func: Callable[..., Any], *args: Any) -> Any:
        try:
            return await self.hass.async_add_executor_job(func, *args)
        except EcoventError as err:
            raise HomeAssistantError(f"{self.device_name}: {err}") from err

    async def async_write(self, values: dict[int, int]) -> None:
        """Write parameters and publish the values the unit confirmed."""
        confirmed = await self._async_command(self.client.write, values)
        self.async_set_updated_data(DeviceState({**self.data.values, **confirmed}))

    async def async_reset_filter(self) -> None:
        """Clear the filter reminder and restart its timer."""
        state = await self._async_command(self.client.reset_filter)
        self.async_set_updated_data(state)


class EcoventEntity(CoordinatorEntity[EcoventCoordinator]):
    """Base for all entities of a unit."""

    def __init__(self, coordinator: EcoventCoordinator, key: str | None = None) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = coordinator.client.device_id
        self._attr_name = coordinator.device_name
        if key:
            self._attr_unique_id += f"_{key.replace(' ', '_')}"
            self._attr_name += f" {key}"


@dataclass
class EcoventData:
    """Data shared between the platforms."""

    config: ConfigType
    coordinators: dict[str, EcoventCoordinator] = field(default_factory=dict)


DATA_KEY: HassKey[EcoventData] = HassKey(DOMAIN)
