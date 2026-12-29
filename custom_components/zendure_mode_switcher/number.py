"""Power of the custom mode, and limits of the system."""

from homeassistant.components.number import NumberDeviceClass, NumberMode, RestoreNumber
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfPower
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import CHARGE_LIMIT, DISCHARGE_LIMIT, MAX_SOC, MIN_POWER_LIMIT, MIN_SOC, SOC_RANGES
from .coordinator import HemsConfigEntry, HemsCoordinator
from .entity import HemsEntity

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HemsConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the settings."""
    coordinator = entry.runtime_data
    async_add_entities(
        [
            HemsCustomPower(coordinator),
            HemsSocLimit(coordinator, MIN_SOC, "number.min_soc"),
            HemsSocLimit(coordinator, MAX_SOC, "number.max_soc"),
            HemsPowerLimit(coordinator, CHARGE_LIMIT, "number.max_charge_power"),
            HemsPowerLimit(coordinator, DISCHARGE_LIMIT, "number.max_discharge_power"),
        ]
    )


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


class HemsLimit(HemsEntity, RestoreNumber):
    """Limit of the system, read from the batteries and changed through the cloud."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_mode = NumberMode.BOX
    _attr_native_step = 1
    _scale = 1

    def __init__(self, coordinator: HemsCoordinator, name: str, entity_id: str) -> None:
        super().__init__(coordinator, name, entity_id)
        self._name = name

    @property
    def native_value(self) -> float | None:
        """Limit shown by the batteries, unknown if they disagree."""
        value = self.coordinator.data.limits.get(self._name)
        return None if value is None else value / self._scale

    async def async_set_native_value(self, value: float) -> None:
        """Send the limit."""
        await self.coordinator.async_set_limit(self._name, int(value) * self._scale)


class HemsSocLimit(HemsLimit):
    """Lowest or highest charge level of the batteries."""

    _attr_native_unit_of_measurement = PERCENTAGE
    _scale = 10

    def __init__(self, coordinator: HemsCoordinator, name: str, entity_id: str) -> None:
        super().__init__(coordinator, name, entity_id)
        self._attr_native_min_value, self._attr_native_max_value = SOC_RANGES[name]


class HemsPowerLimit(HemsLimit):
    """Maximum charge or discharge power of the system.

    The app asks for a signed safety agreement above the power allowed in the country. So the
    highest limit seen here, set in the app, is never exceeded.
    """

    _attr_device_class = NumberDeviceClass.POWER
    _attr_native_unit_of_measurement = UnitOfPower.WATT
    _attr_native_min_value = MIN_POWER_LIMIT
    _highest: float = MIN_POWER_LIMIT

    @property
    def native_max_value(self) -> float:
        """Highest limit seen so far, kept over restarts."""
        self._highest = max(self._highest, self.native_value or 0)
        return self._highest

    async def async_added_to_hass(self) -> None:
        """Restore the highest limit."""
        await super().async_added_to_hass()
        last = await self.async_get_last_number_data()
        if last and last.native_max_value is not None:
            self._highest = max(self._highest, last.native_max_value)
