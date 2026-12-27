"""Blauberg Vento ventilation units, configured with YAML under `fan:`."""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from .const import DOMAIN
from .coordinator import DATA_KEY, EcoventData

CONFIG_SCHEMA = cv.platform_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Keep the full config: the fan platform needs it to load the others."""
    hass.data[DATA_KEY] = EcoventData(config)
    return True
