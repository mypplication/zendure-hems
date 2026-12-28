"""A battery announces itself at another address."""

from ipaddress import ip_address

import pytest
from homeassistant.config_entries import SOURCE_ZEROCONF
from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo

from custom_components.zendure_mode_switcher.const import DOMAIN

from .conftest import BATTERIES, LEFT, RIGHT


async def announce(hass, host, serial):
    name = f"Zendure-solarFlow4000MixPro-{serial}._http._tcp.local."
    info = ZeroconfServiceInfo(
        ip_address=ip_address(host),
        ip_addresses=[ip_address(host)],
        port=80,
        hostname="battery.local.",
        type="_http._tcp.local.",
        name=name,
        properties={"sn": serial},
    )
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_ZEROCONF}, data=info
    )
    await hass.async_block_till_done()
    return result["reason"]


@pytest.fixture
def old_address(hass, entry):
    """The left battery is stored at an address it no longer uses."""
    moved = [{"host": "192.0.2.77", "serial": "SN-1"}, BATTERIES[1]]
    hass.config_entries.async_update_entry(entry, data={**entry.data, "batteries": moved})
    return moved


async def test_moved_battery_is_followed(hass, cloud, entry, old_address):
    assert await announce(hass, LEFT, "SN-1") == "already_configured"
    assert entry.data["batteries"] == BATTERIES
    assert cloud.orders == []


async def test_wrong_serial_is_not_trusted(hass, cloud, entry, old_address):
    await announce(hass, RIGHT, "SN-1")  # this address answers with SN-2
    assert entry.data["batteries"] == old_address


async def test_silent_address_is_not_trusted(hass, cloud, entry, old_address):
    cloud.modes[LEFT] = None
    await announce(hass, LEFT, "SN-1")
    assert entry.data["batteries"] == old_address


async def test_unknown_device_is_ignored(hass, cloud, entry):
    assert await announce(hass, "192.0.2.9", "SN-9") == "not_configured"
    assert entry.data["batteries"] == BATTERIES
