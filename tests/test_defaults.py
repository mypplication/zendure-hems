"""State right after the setup, before any setting."""

from homeassistant.helpers import entity_registry as er

from .test_entities import CODE, MODE, POWER, setup
from .test_last_order import LAST
from .test_limits import CHARGE, DISCHARGE, MAX, MIN


async def test_default_state(hass, cloud, entry):
    await setup(hass, entry)
    assert hass.states.get(CODE) is None
    assert hass.states.get(POWER).state == "100"  # stored by Zendure
    assert cloud.orders == []


async def test_french_names_keep_english_ids(hass, cloud, entry):
    hass.config.language = "fr"
    await setup(hass, entry)
    assert hass.states.get(POWER).name == "Home Puissance du mode perso"
    ids = {
        item.entity_id
        for item in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    }
    assert ids == {MODE, POWER, CODE, LAST, MIN, MAX, CHARGE, DISCHARGE}
