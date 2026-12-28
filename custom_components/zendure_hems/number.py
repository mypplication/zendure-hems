"""Puissance de décharge du mode perso."""

from homeassistant.components.number import NumberDeviceClass, NumberEntity, NumberMode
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
    """Ajoute le réglage de puissance."""
    async_add_entities([HemsCustomPower(entry.runtime_data)])


class HemsCustomPower(HemsEntity, NumberEntity):
    """Puissance utilisée en mode perso. La régler ne change pas le mode."""

    _attr_device_class = NumberDeviceClass.POWER
    _attr_native_unit_of_measurement = UnitOfPower.WATT
    _attr_mode = NumberMode.BOX
    _attr_native_min_value = 0  # l'effet d'une valeur négative n'est pas vérifié
    _attr_native_step = 1

    def __init__(self, coordinator: HemsCoordinator) -> None:
        super().__init__(coordinator, "custom_power")

    @property
    def native_max_value(self) -> float:
        """Limite de décharge réglée dans l'app."""
        return self.coordinator.data.discharge_limit or DEFAULT_MAX_POWER

    @property
    def native_value(self) -> float | None:
        """Puissance relue dans le cloud."""
        return self.coordinator.data.base_power

    async def async_set_native_value(self, value: float) -> None:
        """Envoie la puissance."""
        await self.coordinator.async_set_custom_power(int(value))
