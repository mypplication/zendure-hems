"""Diagnostic: raw mode value."""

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
    """Add the diagnostic sensor."""
    async_add_entities([HemsRawMode(entry.runtime_data)])


class HemsRawMode(HemsEntity, SensorEntity):
    """Raw mode code, with per-battery details."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_entity_registry_enabled_default = False

    def __init__(self, coordinator: HemsCoordinator) -> None:
        super().__init__(coordinator, "mode_code", "sensor.mode_code")

    @property
    def native_value(self) -> int | None:
        """Code shared by the batteries."""
        return self.coordinator.data.mode

    @property
    def extra_state_attributes(self) -> dict[str, int | None]:
        """Code read from each battery."""
        return dict(self.coordinator.data.modes)
