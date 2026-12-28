"""Entités, ordres et reconnexion."""

import pytest
from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

from .conftest import SYSTEM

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


async def test_start_poll_and_stop_never_send_orders(hass, cloud, entry):
    await setup(hass, entry)
    assert hass.states.get(MODE).state == "tou"
    assert hass.states.get(POWER).state == "100"
    assert hass.states.get(POWER).attributes["max"] == 5000
    assert hass.states.get(CODE).state == "10"
    await entry.runtime_data.async_refresh()
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert cloud.submits == []
    assert cloud.logins == 0


@pytest.mark.parametrize(
    ("option", "code"),
    [("auto", 0), ("self_consumption", 9), ("tou", 10), ("custom", 11), ("zenki", 12)],
)
async def test_mode_sends_same_body_as_app(hass, cloud, entry, option, code):
    cloud.detail["checkMode"] = 11 if code != 11 else 10
    await setup(hass, entry)
    await choose(hass, option)
    assert cloud.submits == [{"checkMode": code, "id": SYSTEM}]
    assert hass.states.get(MODE).state == option


async def test_state_is_what_the_cloud_returns(hass, cloud, entry):
    await setup(hass, entry)
    cloud.apply = False
    await choose(hass, "custom")
    assert hass.states.get(MODE).state == "tou"


async def test_unlisted_mode_is_unknown(hass, cloud, entry):
    cloud.detail["checkMode"] = 13
    await setup(hass, entry)
    assert hass.states.get(MODE).state == "unknown"
    assert hass.states.get(CODE).state == "13"


async def test_power_keeps_schedule_changed_meanwhile(hass, cloud, entry):
    await setup(hass, entry)
    cloud.detail["baseLoad"] = '[{"startTime":"08:00"}]'
    await set_power(hass, 200)
    assert cloud.submits == [
        {"baseLoad": '[{"startTime":"08:00"}]', "basePower": 200, "id": SYSTEM}
    ]
    assert hass.states.get(POWER).state == "200"


async def test_negative_power_is_refused(hass, cloud, entry):
    await setup(hass, entry)
    with pytest.raises(ServiceValidationError):
        await set_power(hass, -100)
    assert cloud.submits == []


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


async def test_polling_does_not_fight_the_phone(hass, cloud, entry):
    await setup(hass, entry)
    for _ in range(3):
        cloud.token = "session-du-telephone"
        await entry.runtime_data.async_refresh()
    assert cloud.logins == 1
    assert hass.states.get(MODE).state == "unknown"
    await choose(hass, "custom")  # un ordre explicite se reconnecte tout de suite
    assert cloud.logins == 2
    assert hass.states.get(MODE).state == "custom"


async def test_bad_password_starts_reauth(hass, cloud, entry):
    cloud.token = "autre"
    cloud.login_code = 400
    assert not await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_ERROR
    assert [f["context"]["source"] for f in hass.config_entries.flow.async_progress()] == [
        SOURCE_REAUTH
    ]
