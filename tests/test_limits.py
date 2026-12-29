"""Charge levels and maximum powers."""

import pytest
from homeassistant.core import State
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from pytest_homeassistant_custom_component.common import mock_restore_cache_with_extra_data

from .conftest import SYSTEM

MIN, MAX = "number.hems_min_soc_home", "number.hems_max_soc_home"
CHARGE, DISCHARGE = "number.hems_max_charge_power_home", "number.hems_max_discharge_power_home"


async def setup(hass, entry):
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def change(hass, entity, value):
    await hass.services.async_call(
        "number", "set_value", {"entity_id": entity, "value": value}, blocking=True
    )


async def test_limits_are_read_from_the_batteries(hass, cloud, entry):
    await setup(hass, entry)
    values = {e: float(hass.states.get(e).state) for e in (MIN, MAX, CHARGE, DISCHARGE)}
    assert values == {MIN: 20, MAX: 92, CHARGE: 2000, DISCHARGE: 5000}
    assert cloud.submits == []


@pytest.mark.parametrize(
    ("entity", "value", "body"),
    [
        (MIN, 15, {"minSoc": 150, "socSet": 920}),
        (MAX, 100, {"minSoc": 200, "socSet": 1000}),
        (CHARGE, 1500, {"chargeLimit": 1500, "dischargeLimit": 5000}),
        (DISCHARGE, 3000, {"chargeLimit": 2000, "dischargeLimit": 3000}),
    ],
)
async def test_change_sends_the_pair_like_the_app(hass, cloud, entry, entity, value, body):
    await setup(hass, entry)
    await change(hass, entity, value)
    assert cloud.submits == [{"id": SYSTEM, **body}]
    assert float(hass.states.get(entity).state) == value


@pytest.mark.parametrize(
    ("entity", "value"),
    [(MIN, 4), (MIN, 51), (MAX, 69), (MAX, 101), (CHARGE, 599), (CHARGE, 2001), (DISCHARGE, 5001)],
)
async def test_out_of_range_sends_nothing(hass, cloud, entry, entity, value):
    await setup(hass, entry)
    with pytest.raises(ServiceValidationError):
        await change(hass, entity, value)
    assert cloud.submits == []


async def test_lowered_power_can_go_back_up(hass, cloud, entry):
    await setup(hass, entry)
    await change(hass, DISCHARGE, 3000)
    assert hass.states.get(DISCHARGE).attributes["max"] == 5000
    await change(hass, DISCHARGE, 5000)
    assert cloud.detail["dischargeLimit"] == 5000


async def test_highest_power_survives_a_restart(hass, cloud, entry):
    cloud.detail["dischargeLimit"] = 3000
    data = {
        "native_max_value": 5000,
        "native_min_value": 600,
        "native_step": 1,
        "native_unit_of_measurement": "W",
        "native_value": 3000,
    }
    mock_restore_cache_with_extra_data(hass, ((State(DISCHARGE, "3000"), data),))
    await setup(hass, entry)
    assert hass.states.get(DISCHARGE).attributes["max"] == 5000


async def test_backup_reserve_blocks_the_change(hass, cloud, entry):
    cloud.detail.update(psSwitch=1, psReserve=300)
    await setup(hass, entry)
    with pytest.raises(HomeAssistantError):
        await change(hass, MIN, 40)
    assert cloud.submits == []
    await change(hass, MIN, 30)
    assert len(cloud.submits) == 1


async def test_missing_limit_sends_nothing(hass, cloud, entry):
    await setup(hass, entry)
    cloud.detail["socSet"] = None
    with pytest.raises(HomeAssistantError):
        await change(hass, MIN, 15)
    assert cloud.submits == []


async def test_not_applied_raises(hass, cloud, entry):
    await setup(hass, entry)
    cloud.apply = False
    with pytest.raises(HomeAssistantError):
        await change(hass, MAX, 95)
