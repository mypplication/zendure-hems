"""Operating mode selection."""

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN, MODES
from .coordinator import HemsConfigEntry, HemsCoordinator
from .entity import HemsEntity

PARALLEL_UPDATES = 1
NAMES = {value: name for name, value in MODES.items()}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HemsConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the selector."""
    async_add_entities([HemsModeSelect(entry.runtime_data)])


class HemsModeSelect(HemsEntity, SelectEntity):
    """System mode, as read from the batteries."""

    _attr_options = list(MODES)

    def __init__(self, coordinator: HemsCoordinator) -> None:
        super().__init__(coordinator, "mode", "select.mode")

    @property
    def current_option(self) -> str | None:
        """Active mode; unknown if unlisted or if the batteries disagree."""
        return NAMES.get(self.coordinator.data.mode)

    async def async_select_option(self, option: str) -> None:
        """Change the mode."""
        await self.coordinator.async_set_mode(MODES[option])

    async def async_set_custom_mode(self, power: int) -> None:
        """Switch to custom mode at the given power."""
        low, high = self.coordinator.power_range
        if not low <= power <= high:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="power_out_of_range",
                translation_placeholders={"power": str(power), "min": str(low), "max": str(high)},
            )
        await self.coordinator.async_set_custom_mode(power)
