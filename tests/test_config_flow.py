"""Ajout par l'interface."""

import pytest
from homeassistant.config_entries import SOURCE_USER
from homeassistant.data_entry_flow import FlowResultType

from custom_components.zendure_hems.const import DOMAIN

from .conftest import BASE, SYSTEM

LOGIN_INPUT = {"username": "a@example.com", "password": "secret"}


async def start(hass):
    flow = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    return await hass.config_entries.flow.async_configure(flow["flow_id"], LOGIN_INPUT)


async def test_single_system_logs_in_once(hass, cloud):
    result = await start(hass)
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Maison"
    assert result["data"] == {
        **LOGIN_INPUT,
        "token": "jeton-2",
        "base_url": BASE,
        "system_id": SYSTEM,
    }
    assert cloud.logins == 1
    assert cloud.submits == []


async def test_several_systems(hass, cloud):
    cloud.systems.append({"id": 7, "name": "Autre"})
    result = await start(hass)
    assert result["step_id"] == "system"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"system_id": str(SYSTEM)}
    )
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
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"password": "neuf"})
    await hass.async_block_till_done()
    assert result["reason"] == "reauth_successful"
    assert entry.data["password"] == "neuf"
    assert entry.data["system_id"] == SYSTEM
