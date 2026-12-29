"""Result of the last order."""

import pytest
from homeassistant.core import State
from homeassistant.exceptions import HomeAssistantError
from pytest_homeassistant_custom_component.common import mock_restore_cache

from .conftest import LEFT, RIGHT
from .test_entities import choose, custom_mode, set_power, setup
from .test_limits import MAX, change

LAST = "sensor.hems_last_order_home"


def result(hass):
    state = hass.states.get(LAST)
    return state.state, *(state.attributes.get(key) for key in ("order", "value", "error"))


async def test_unknown_before_the_first_order(hass, cloud, entry):
    await setup(hass, entry)
    assert hass.states.get(LAST).state == "unknown"


async def test_each_order_is_kept(hass, cloud, entry):
    await setup(hass, entry)
    await choose(hass, "self_consumption")
    assert result(hass) == ("success", "mode", "self_consumption", None)
    await set_power(hass, 200)
    assert result(hass) == ("success", "custom_power", 200, None)
    await custom_mode(hass, -1500)
    assert result(hass) == ("success", "custom_mode", -1500, None)
    await change(hass, MAX, 95)
    assert result(hass) == ("success", "max_soc", 95, None)
    assert hass.states.get(LAST).attributes["time"]


async def test_failures_give_the_cause(hass, cloud, entry):
    await setup(hass, entry)
    cloud.submit_code = 500
    with pytest.raises(HomeAssistantError):
        await custom_mode(hass, -1500)
    assert result(hass) == ("failed", "custom_mode", -1500, "order_failed")
    assert "500" in hass.states.get(LAST).attributes["message"]
    cloud.submit_code, cloud.follow = 200, False
    with pytest.raises(HomeAssistantError):
        await choose(hass, "auto")
    assert result(hass) == ("failed", "mode", "auto", "mode_not_confirmed")
    with pytest.raises(HomeAssistantError):
        await custom_mode(hass, -9000)
    assert result(hass) == ("failed", "custom_mode", -9000, "power_out_of_range")
    cloud.follow = True
    await choose(hass, "auto")
    assert result(hass) == ("success", "mode", "auto", None)


async def test_rejected_account_is_reported(hass, cloud, entry):
    await setup(hass, entry)
    cloud.token, cloud.login_code = "expired", 400
    with pytest.raises(HomeAssistantError):
        await choose(hass, "auto")
    assert result(hass) == ("failed", "mode", "auto", "credentials_rejected")


async def test_readable_when_the_batteries_are_silent(hass, cloud, entry):
    await setup(hass, entry)
    cloud.modes, cloud.follow = {LEFT: None, RIGHT: None}, False
    with pytest.raises(HomeAssistantError):
        await choose(hass, "auto")
    assert result(hass) == ("failed", "mode", "auto", "mode_not_confirmed")


async def test_kept_over_a_restart(hass, cloud, entry):
    attributes = {
        "order": "custom_mode",
        "value": -950,
        "time": "2026-12-29T22:00:05+01:00",
        "error": "order_failed",
        "message": "x",
    }
    mock_restore_cache(hass, [State(LAST, "failed", attributes)])
    await setup(hass, entry)
    assert result(hass) == ("failed", "custom_mode", -950, "order_failed")
    assert cloud.orders == []
