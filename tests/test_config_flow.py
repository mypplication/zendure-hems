"""Setup through the UI."""

import pytest
from homeassistant.config_entries import SOURCE_USER
from homeassistant.data_entry_flow import FlowResultType

from custom_components.zendure_mode_switcher.const import DOMAIN
from custom_components.zendure_mode_switcher.discovery import FoundBattery

from .conftest import BASE, BATTERIES, LEFT, RIGHT, SYSTEM

LOGIN_INPUT = {"username": "a@example.com", "password": "secret"}


async def start(hass):
    flow = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    return await hass.config_entries.flow.async_configure(flow["flow_id"], LOGIN_INPUT)


async def give_hosts(hass, result, *hosts):
    return await hass.config_entries.flow.async_configure(
        result["flow_id"], {"batteries": list(hosts)}
    )


async def test_single_system_logs_in_once(hass, cloud):
    result = await start(hass)
    assert result["step_id"] == "batteries"
    result = await give_hosts(hass, result, LEFT, RIGHT)
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Home"
    assert result["data"] == {
        **LOGIN_INPUT,
        "token": "token-2",
        "base_url": BASE,
        "system_id": SYSTEM,
        "batteries": BATTERIES,
    }
    assert cloud.logins == 1
    assert cloud.submits == []


async def test_several_systems(hass, cloud):
    cloud.systems.append({"id": 7, "name": "Other"})
    result = await start(hass)
    assert result["step_id"] == "system"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"system_id": str(SYSTEM)}
    )
    result = await give_hosts(hass, result, LEFT)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"]["system_id"] == SYSTEM


@pytest.mark.parametrize(
    ("code", "error"),
    [(400, "invalid_auth"), (401, "invalid_auth"), (500, "refused")],
)
async def test_login_errors(hass, cloud, code, error):
    cloud.login_code = code
    assert (await start(hass))["errors"] == {"base": error}


async def test_no_system(hass, cloud):
    cloud.systems = []
    assert (await start(hass))["errors"] == {"base": "no_system"}


async def test_already_configured(hass, cloud, entry):
    assert (await start(hass))["reason"] == "already_configured"


async def test_reauth(hass, cloud, entry):
    result = await entry.start_reauth_flow(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"password": "new"})
    await hass.async_block_till_done()
    assert result["reason"] == "reauth_successful"
    assert entry.data["password"] == "new"
    assert entry.data["system_id"] == SYSTEM


async def test_silent_battery_then_fixed(hass, cloud):
    cloud.modes[RIGHT] = None
    result = await give_hosts(hass, await start(hass), LEFT, RIGHT)
    assert result["errors"] == {"base": "battery_unreachable"}
    result = await give_hosts(hass, result, LEFT)
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_battery_of_other_system(hass, cloud):
    cloud.local_system = 1
    result = await give_hosts(hass, await start(hass), LEFT)
    assert result["errors"] == {"base": "other_system"}


async def test_reconfigure_hosts_without_cloud(hass, cloud, entry):
    result = await entry.start_reconfigure_flow(hass)
    result = await give_hosts(hass, result, RIGHT)
    await hass.async_block_till_done()
    assert result["reason"] == "reconfigure_successful"
    assert entry.data["batteries"] == [BATTERIES[1]]
    assert cloud.logins == 0
    assert cloud.orders == []


def field(result):
    """Battery field: (selector, suggested value)."""
    ((key, selector),) = result["data_schema"].schema.items()
    return selector, (key.description or {}).get("suggested_value")


async def test_found_batteries_are_preselected(hass, cloud, found):
    found += [FoundBattery(LEFT, "SN-1", "SF"), FoundBattery(RIGHT, "SN-2", "SF")]
    result = await start(hass)
    selector, proposed = field(result)
    assert [option["value"] for option in selector.config["options"]] == [LEFT, RIGHT]
    assert proposed == [LEFT, RIGHT]
    result = await give_hosts(hass, result, *proposed)
    assert result["data"]["batteries"] == BATTERIES


async def test_missing_battery_can_be_typed(hass, cloud, found):
    found.append(FoundBattery(LEFT, "SN-1", "SF"))
    result = await give_hosts(hass, await start(hass), LEFT, RIGHT)
    assert result["data"]["batteries"] == BATTERIES


async def test_nothing_found_asks_for_addresses(hass, cloud):
    selector, proposed = field(await start(hass))
    assert selector.selector_type == "text"
    assert not proposed


async def test_reconfigure_suggests_new_address(hass, cloud, entry, found):
    found.append(FoundBattery("192.0.2.9", "SN-1", "SF"))
    _, proposed = field(await entry.start_reconfigure_flow(hass))
    assert proposed == ["192.0.2.9", RIGHT]
