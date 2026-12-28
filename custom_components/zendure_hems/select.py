"""Choix du mode de fonctionnement."""

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import MODES
from .coordinator import HemsConfigEntry, HemsCoordinator
from .entity import HemsEntity

PARALLEL_UPDATES = 1
NAMES = {value: name for name, value in MODES.items()}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HemsConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Ajoute le sélecteur."""
    async_add_entities([HemsModeSelect(entry.runtime_data)])


class HemsModeSelect(HemsEntity, SelectEntity):
    """Mode du système, tel que relu dans le cloud."""

    _attr_options = list(MODES)

    def __init__(self, coordinator: HemsCoordinator) -> None:
        super().__init__(coordinator, "mode")

    @property
    def current_option(self) -> str | None:
        """Mode actif, ou inconnu s'il n'est pas dans la liste (ZENKI par exemple)."""
        return NAMES.get(self.coordinator.data.check_mode)

    async def async_select_option(self, option: str) -> None:
        """Change de mode."""
        await self.coordinator.async_set_mode(MODES[option])
