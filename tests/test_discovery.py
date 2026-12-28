"""Battery discovery on the network."""

import socket

import pytest
from zeroconf.asyncio import AsyncServiceInfo

from custom_components.zendure_mode_switcher import discovery
from custom_components.zendure_mode_switcher.discovery import FoundBattery, async_discover

from .conftest import LEFT, RIGHT, SYSTEM

HUB = "192.0.2.3"
ANNOUNCED = {
    "Zendure-solarFlow4000MixPro-SN-0002": (RIGHT, {"hemsId": str(SYSTEM), "sn": "SN-0002"}),
    "Zendure-solarFlow4000MixPro-SN-0001": (LEFT, {"hemsId": str(SYSTEM), "sn": "SN-0001"}),
    "Zendure-solarFlow800-SN-0009": ("192.0.2.9", {"hemsId": "7", "sn": "SN-0009"}),
    "Zendure-powerhub1p-SN-HUB": (HUB, {"Zendure": "1.1.32"}),
    "Printer": ("192.0.2.8", {}),
}


@pytest.fixture
def network(monkeypatch):
    """Fake network: announces everything except what is in `silent`."""
    silent: set[str] = set()

    class Browser:
        def __init__(self, zc, types, handlers):
            for name in ANNOUNCED:
                handlers[0](zc, types[0], f"{name}.{types[0]}", None)

        async def async_cancel(self):
            pass

    class Info(AsyncServiceInfo):
        async def async_request(self, zc, wait_ms):
            name = self.name.removesuffix(f".{discovery.SERVICE}")
            if name in silent:
                return False
            host, properties = ANNOUNCED[name]
            self.addresses = [socket.inet_aton(host)]
            self._set_properties(properties)
            return True

    monkeypatch.setattr(discovery, "AsyncServiceBrowser", Browser)
    monkeypatch.setattr(discovery, "AsyncServiceInfo", Info)
    monkeypatch.setattr(discovery, "SEARCH_S", 0)
    return silent


async def test_keeps_only_batteries_of_the_system(hass, network):
    found = await async_discover(hass, SYSTEM)
    assert found == [
        FoundBattery(LEFT, "SN-0001", "SolarFlow4000MixPro"),
        FoundBattery(RIGHT, "SN-0002", "SolarFlow4000MixPro"),
    ]
    assert found[0].label == f"SolarFlow4000MixPro …0001 ({LEFT})"


async def test_silent_battery_is_skipped(hass, network):
    network.add("Zendure-solarFlow4000MixPro-SN-0001")
    assert [item.host for item in await async_discover(hass, SYSTEM)] == [RIGHT]
