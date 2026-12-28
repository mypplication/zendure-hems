"""Diagnostic : valeur brute du mode."""

from homeassistant.components.sensor import SensorEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import HemsConfigEntry, HemsCoordinator
from .entity import HemsEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HemsConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Ajoute le capteur de diagnostic."""
    async_add_entities([HemsRawMode(entry.runtime_data)])


class HemsRawMode(HemsEntity, SensorEntity):
    """`checkMode` brut, utile si l'app ajoute un mode."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: HemsCoordinator) -> None:
        super().__init__(coordinator, "mode_code")

    @property
    def native_value(self) -> int | None:
        """Valeur envoyée par le cloud."""
        return self.coordinator.data.check_mode
