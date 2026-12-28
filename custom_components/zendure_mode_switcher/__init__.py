"""Control the mode of a Zendure energy system (HEMS) through the cloud."""

import voluptuous as vol
from homeassistant.components.select import DOMAIN as SELECT_DOMAIN
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.service import async_register_platform_entity_service
from homeassistant.helpers.typing import ConfigType

from .const import ATTR_POWER, DOMAIN, SERVICE_SET_CUSTOM_MODE
from .coordinator import HemsConfigEntry, HemsCoordinator

PLATFORMS = [Platform.NUMBER, Platform.SELECT, Platform.SENSOR]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the action."""
    async_register_platform_entity_service(
        hass,
        DOMAIN,
        SERVICE_SET_CUSTOM_MODE,
        entity_domain=SELECT_DOMAIN,
        schema={vol.Required(ATTR_POWER): vol.All(vol.Coerce(int), vol.Range(min=0))},
        func="async_set_custom_mode",
    )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: HemsConfigEntry) -> bool:
    """Set up the integration. Sends no order: the current mode stays in place."""
    coordinator = HemsCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: HemsConfigEntry) -> bool:
    """Unload the integration without touching the mode."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
