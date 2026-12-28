"""Discharge power of the custom mode."""

from homeassistant.components.number import NumberDeviceClass, NumberMode, RestoreNumber
from homeassistant.const import UnitOfPower
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DEFAULT_MAX_POWER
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
    """Last custom mode power set from HA.

    The batteries do not report it: a change made in the app is not seen here.
    """

    _attr_device_class = NumberDeviceClass.POWER
    _attr_native_unit_of_measurement = UnitOfPower.WATT
    _attr_mode = NumberMode.BOX
    _attr_native_min_value = 0  # the effect of a negative value is unverified
    _attr_native_step = 1
    _attr_native_value = 0  # shown until a power is set from HA, never sent by itself

    def __init__(self, coordinator: HemsCoordinator) -> None:
        super().__init__(coordinator, "custom_power", "number.custom_mode_power")

    @property
    def native_max_value(self) -> float:
        """Discharge limit set in the app."""
        return self.coordinator.data.discharge_limit or DEFAULT_MAX_POWER

    async def async_added_to_hass(self) -> None:
        """Restore the last known value."""
        await super().async_added_to_hass()
        last = await self.async_get_last_number_data()
        if last and last.native_value is not None:
            self._attr_native_value = last.native_value

    async def async_set_native_value(self, value: float) -> None:
        """Send the power."""
        self._attr_native_value = await self.coordinator.async_set_custom_power(int(value))
        self.async_write_ha_state()
