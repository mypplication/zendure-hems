"""Diagnostic: result of the last order and raw mode value."""

from dataclasses import asdict, fields

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from .coordinator import HemsConfigEntry, HemsCoordinator, LastOrder
from .entity import HemsEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HemsConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the diagnostic sensors."""
    async_add_entities([HemsLastOrder(entry.runtime_data), HemsRawMode(entry.runtime_data)])


class HemsLastOrder(HemsEntity, SensorEntity, RestoreEntity):
    """Tells whether Zendure and the batteries followed the last order sent from HA."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_options = ["success", "failed"]

    def __init__(self, coordinator: HemsCoordinator) -> None:
        super().__init__(coordinator, "last_order", "sensor.last_order")

    @property
    def available(self) -> bool:
        """Stay readable when the batteries are silent: this is when it matters."""
        return True

    @property
    def native_value(self) -> str | None:
        """Result, unknown before the first order."""
        last = self.coordinator.last_order
        return last and ("failed" if last.error else "success")

    @property
    def extra_state_attributes(self) -> dict[str, str | int | None] | None:
        """What was asked, when, and why it failed."""
        last = self.coordinator.last_order
        return last and asdict(last)

    async def async_added_to_hass(self) -> None:
        """Restore the last result."""
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        if self.coordinator.last_order or last is None or last.state not in self._attr_options:
            return
        names = [item.name for item in fields(LastOrder)]
        if all(name in last.attributes for name in names):
            self.coordinator.last_order = LastOrder(*(last.attributes[name] for name in names))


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
