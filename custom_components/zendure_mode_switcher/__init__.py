"""Control the mode of a Zendure energy system (HEMS) through the cloud."""

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .coordinator import HemsConfigEntry, HemsCoordinator

PLATFORMS = [Platform.NUMBER, Platform.SELECT, Platform.SENSOR]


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
