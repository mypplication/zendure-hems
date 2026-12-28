"""Common base of the entities."""

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import slugify

from .const import DOMAIN
from .coordinator import HemsCoordinator


class HemsEntity(CoordinatorEntity[HemsCoordinator]):
    """Entity attached to the HEMS system."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: HemsCoordinator, key: str, entity_id: str) -> None:
        super().__init__(coordinator)
        self._attr_translation_key = key
        # Same English ID whatever the language of HA; the displayed name is translated.
        domain, name = entity_id.split(".")
        self.entity_id = f"{domain}.hems_{name}_{slugify(coordinator.config_entry.title)}"
        self._attr_unique_id = f"{coordinator.system_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, str(coordinator.system_id))},
            name=coordinator.config_entry.title.strip(),
            manufacturer="Zendure",
            model="HEMS",
            entry_type=DeviceEntryType.SERVICE,
        )
