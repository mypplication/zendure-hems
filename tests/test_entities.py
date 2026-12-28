"""Entités, ordres et reconnexion."""

import pytest
from homeassistant.config_entries import SOURCE_REAUTH
from homeassistant.core import State
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from pytest_homeassistant_custom_component.common import mock_restore_cache_with_extra_data

from .conftest import LEFT, RIGHT, SYSTEM

MODE = "select.maison_mode"
POWER = "number.maison_custom_mode_power"
CODE = "sensor.maison_mode_code"


async def setup(hass, entry):
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def choose(hass, option):
    await hass.services.async_call(
        "select", "select_option", {"entity_id": MODE, "option": option}, blocking=True
    )


async def set_power(hass, value):
    await hass.services.async_call(
        "number", "set_value", {"entity_id": POWER, "value": value}, blocking=True
    )


async def test_start_poll_and_stop_never_use_the_cloud(hass, cloud, entry):
    await setup(hass, entry)
    assert hass.states.get(MODE).state == "tou"
    assert hass.states.get(POWER).attributes["max"] == 5000
    assert hass.states.get(CODE).state == "10"
    cloud.modes = {LEFT: 9, RIGHT: 9}  # changement fait dans l'app
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(MODE).state == "self_consumption"
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert cloud.calls == []
    assert cloud.logins == 0
    assert cloud.local_methods == {"HEMS.GetConfig"}


@pytest.mark.parametrize(
    ("option", "code"),
    [("auto", 0), ("self_consumption", 9), ("tou", 10), ("custom", 11), ("zenki", 12)],
)
async def test_mode_sends_same_body_as_app(hass, cloud, entry, option, code):
    cloud.modes = dict.fromkeys(cloud.modes, 11 if code != 11 else 10)
    await setup(hass, entry)
    await choose(hass, option)
    assert cloud.calls == [("hems/system/submit", {"checkMode": code, "id": SYSTEM})]
    assert hass.states.get(MODE).state == option
    assert cloud.local_methods == {"HEMS.GetConfig"}


async def test_order_not_followed_by_batteries_raises(hass, cloud, entry):
    await setup(hass, entry)
    cloud.follow = False
    with pytest.raises(HomeAssistantError, match="ne le confirment pas"):
        await choose(hass, "custom")
    assert hass.states.get(MODE).state == "tou"
    assert len(cloud.submits) == 1


async def test_order_needs_every_battery(hass, cloud, entry):
    await setup(hass, entry)
    cloud.follow = False
    cloud.modes = {LEFT: 10, RIGHT: 11}
    with pytest.raises(HomeAssistantError, match="ne le confirment pas"):
        await choose(hass, "custom")


async def test_disagreement_is_unknown(hass, cloud, entry):
    cloud.modes = {LEFT: 0, RIGHT: 9}
    await setup(hass, entry)
    assert hass.states.get(MODE).state == "unknown"
    assert hass.states.get(CODE).attributes[LEFT] == 0
    assert hass.states.get(CODE).attributes[RIGHT] == 9


async def test_one_silent_battery_keeps_mode(hass, cloud, entry):
    cloud.modes[LEFT] = None
    await setup(hass, entry)
    assert hass.states.get(MODE).state == "tou"


async def test_all_silent_is_unavailable(hass, cloud, entry):
    await setup(hass, entry)
    cloud.modes = {LEFT: None, RIGHT: None}
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(MODE).state == "unavailable"


async def test_other_system_is_ignored(hass, cloud, entry):
    cloud.local_system = 1
    assert not await hass.config_entries.async_setup(entry.entry_id)


async def test_unlisted_mode_is_unknown(hass, cloud, entry):
    cloud.modes = {LEFT: 13, RIGHT: 13}
    await setup(hass, entry)
    assert hass.states.get(MODE).state == "unknown"
    assert hass.states.get(CODE).state == "13"


async def test_power_keeps_schedule(hass, cloud, entry):
    await setup(hass, entry)
    cloud.detail["baseLoad"] = '[{"startTime":"08:00"}]'
    await set_power(hass, 200)
    assert cloud.submits == [
        {"baseLoad": '[{"startTime":"08:00"}]', "basePower": 200, "id": SYSTEM}
    ]
    assert hass.states.get(POWER).state == "200"


async def test_power_not_applied_raises(hass, cloud, entry):
    await setup(hass, entry)
    cloud.apply = False
    with pytest.raises(HomeAssistantError, match="100 W au lieu de 200 W"):
        await set_power(hass, 200)
    assert hass.states.get(POWER).state == "unknown"


async def test_power_is_restored(hass, cloud, entry):
    extra = {
        "native_value": 150,
        "native_min_value": 0,
        "native_max_value": 5000,
        "native_step": 1,
        "native_unit_of_measurement": "W",
    }
    mock_restore_cache_with_extra_data(hass, [(State(POWER, "150"), extra)])
    await setup(hass, entry)
    assert hass.states.get(POWER).state == "150"
    assert cloud.calls == []


async def test_negative_power_is_refused(hass, cloud, entry):
    await setup(hass, entry)
    with pytest.raises(ServiceValidationError):
        await set_power(hass, -100)
    assert cloud.calls == []


async def test_refused_order_raises(hass, cloud, entry):
    await setup(hass, entry)
    cloud.submit_code = 500
    with pytest.raises(HomeAssistantError, match="500"):
        await choose(hass, "custom")
    assert hass.states.get(MODE).state == "tou"


async def test_relogin_once_and_token_saved(hass, cloud, entry):
    await setup(hass, entry)
    cloud.token = "autre"
    await choose(hass, "custom")
    assert cloud.logins == 1
    assert entry.data["token"] == cloud.token
    assert hass.states.get(MODE).state == "custom"


async def test_bad_password_starts_reauth(hass, cloud, entry):
    await setup(hass, entry)
    cloud.token = "autre"
    cloud.login_code = 400
    with pytest.raises(HomeAssistantError, match="Identifiants"):
        await choose(hass, "custom")
    await hass.async_block_till_done()
    assert [f["context"]["source"] for f in hass.config_entries.flow.async_progress()] == [
        SOURCE_REAUTH
    ]
    assert hass.states.get(MODE).state == "tou"  # la lecture locale continue
