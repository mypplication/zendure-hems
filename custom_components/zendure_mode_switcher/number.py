"""Power of the custom mode: positive to discharge, negative to charge."""

from homeassistant.components.number import NumberDeviceClass, NumberMode, RestoreNumber
from homeassistant.const import UnitOfPower
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import HemsConfigEntry, HemsCoordinator
from .entity import HemsEntity

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HemsConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the power setting."""
    async_add_entities([HemsCustomPower(entry.runtime_data)])


class HemsCustomPower(HemsEntity, RestoreNumber):
    """Custom mode power stored by Zendure.

    The batteries do not report it. It is read from the cloud at startup, when custom mode
    becomes active and after an order: another change made in the app is not seen here.
    """

    _attr_device_class = NumberDeviceClass.POWER
    _attr_native_unit_of_measurement = UnitOfPower.WATT
    _attr_mode = NumberMode.BOX
    _attr_native_step = 1

    def __init__(self, coordinator: HemsCoordinator) -> None:
        super().__init__(coordinator, "custom_power", "number.custom_mode_power")
        self._restored: float = 0  # shown until the real value is known, never sent

    @property
    def native_min_value(self) -> float:
        """Charge limit set in the app, as a negative power."""
        return self.coordinator.power_range[0]

    @property
    def native_max_value(self) -> float:
        """Discharge limit set in the app."""
        return self.coordinator.power_range[1]

    @property
    def native_value(self) -> float:
        """Known power, otherwise the one shown before the restart."""
        power = self.coordinator.custom_power
        return self._restored if power is None else power

    async def async_added_to_hass(self) -> None:
        """Restore the last known value."""
        await super().async_added_to_hass()
        last = await self.async_get_last_number_data()
        if last and last.native_value is not None:
            self._restored = last.native_value

    async def async_set_native_value(self, value: float) -> None:
        """Send the power."""
        await self.coordinator.async_set_custom_power(int(value))
