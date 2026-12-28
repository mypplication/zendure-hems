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
    """Code brut du mode, avec le détail par batterie."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: HemsCoordinator) -> None:
        super().__init__(coordinator, "mode_code")

    @property
    def native_value(self) -> int | None:
        """Code commun aux batteries."""
        return self.coordinator.data.mode

    @property
    def extra_state_attributes(self) -> dict[str, int | None]:
        """Code lu sur chaque batterie."""
        return dict(self.coordinator.data.modes)
