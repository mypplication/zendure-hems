"""Recherche des batteries sur le réseau local (mDNS). Écoute seulement."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass

from homeassistant.components import zeroconf
from homeassistant.core import HomeAssistant
from zeroconf import IPVersion
from zeroconf.asyncio import AsyncServiceBrowser, AsyncServiceInfo

SERVICE = "_http._tcp.local."
PREFIX = "zendure-"
SEARCH_S = 3
REQUEST_MS = 2000


@dataclass(frozen=True)
class FoundBattery:
    """Une batterie annoncée sur le réseau."""

    host: str
    serial: str
    model: str

    @property
    def label(self) -> str:
        return f"{self.model} …{self.serial[-4:]} ({self.host})"


def _battery(info: AsyncServiceInfo, system_id: int) -> FoundBattery | None:
    """Garde les batteries de ce système. Le hub n'annonce pas de système."""
    properties = info.decoded_properties
    serial = properties.get("sn")
    hosts = info.parsed_addresses(IPVersion.V4Only)
    if properties.get("hemsId") != str(system_id) or not serial or not hosts:
        return None
    # Nom annoncé : « Zendure-solarFlow4000MixPro-<numéro de série> ».
    model = info.name.removesuffix(f".{SERVICE}")[len(PREFIX) :].removesuffix(f"-{serial}")
    return FoundBattery(hosts[0], serial, model[:1].upper() + model[1:])


async def async_discover(hass: HomeAssistant, system_id: int) -> list[FoundBattery]:
    """Cherche pendant quelques secondes les batteries du système."""
    zc = (await zeroconf.async_get_async_instance(hass)).zeroconf
    names: set[str] = set()

    def on_change(zeroconf, service_type, name, state_change) -> None:
        if name.lower().startswith(PREFIX):
            names.add(name)

    browser = AsyncServiceBrowser(zc, [SERVICE], handlers=[on_change])
    try:
        await asyncio.sleep(SEARCH_S)
    finally:
        await browser.async_cancel()

    infos = [AsyncServiceInfo(SERVICE, name) for name in sorted(names)]
    answers = await asyncio.gather(*(info.async_request(zc, REQUEST_MS) for info in infos))
    found = (_battery(info, system_id) for info, ok in zip(infos, answers, strict=True) if ok)
    return sorted((item for item in found if item), key=lambda item: item.host)
