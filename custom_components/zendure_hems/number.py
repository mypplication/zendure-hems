"""Puissance de décharge du mode perso."""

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
    """Ajoute le réglage de puissance."""
    async_add_entities([HemsCustomPower(entry.runtime_data)])


class HemsCustomPower(HemsEntity, RestoreNumber):
    """Dernière puissance réglée depuis HA pour le mode perso.

    Les batteries ne la donnent pas : un réglage fait dans l'app n'est pas vu ici.
    """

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

    async def async_added_to_hass(self) -> None:
        """Reprend la dernière valeur connue."""
        await super().async_added_to_hass()
        if last := await self.async_get_last_number_data():
            self._attr_native_value = last.native_value

    async def async_set_native_value(self, value: float) -> None:
        """Envoie la puissance."""
        self._attr_native_value = await self.coordinator.async_set_custom_power(int(value))
        self.async_write_ha_state()
