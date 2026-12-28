"""Pilotage du mode d'un système d'énergie Zendure (HEMS) par le cloud."""

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .coordinator import HemsConfigEntry, HemsCoordinator

PLATFORMS = [Platform.NUMBER, Platform.SELECT, Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: HemsConfigEntry) -> bool:
    """Démarre l'intégration. N'envoie aucun ordre : le mode choisi reste en place."""
    coordinator = HemsCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: HemsConfigEntry) -> bool:
    """Arrête l'intégration, sans toucher au mode."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
