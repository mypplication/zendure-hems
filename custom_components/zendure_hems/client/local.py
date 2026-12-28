"""Lecture du mode sur les batteries, par le réseau local. N'écrit jamais rien.

Un ordre local (`HEMS.SetConfig`) est accepté par la batterie mais ne change pas le mode
du système quand un Power Hub est présent : les changements passent donc par le cloud.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

import aiohttp

TIMEOUT = aiohttp.ClientTimeout(total=5)


class LocalError(Exception):
    """Batterie injoignable ou réponse inattendue."""


@dataclass(frozen=True)
class BatteryState:
    """État utile de `HEMS.GetConfig`."""

    system_id: int
    mode: int
    discharge_limit: int | None


def _int(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


class LocalBattery:
    """Une batterie SolarFlow."""

    def __init__(self, http: aiohttp.ClientSession, host: str, serial: str = "") -> None:
        self._http = http
        self.host = host
        self.serial = serial

    async def _json(self, method: str, path: str, body: dict[str, Any] | None = None) -> dict:
        try:
            async with self._http.request(
                method, f"http://{self.host}{path}", json=body, timeout=TIMEOUT
            ) as response:
                payload = json.loads(await response.read())
        except (TimeoutError, aiohttp.ClientError, ValueError) as err:
            raise LocalError(f"{self.host} : {type(err).__name__}") from None
        if not isinstance(payload, dict):
            raise LocalError(f"{self.host} : réponse inattendue")
        return payload

    async def identify(self) -> str:
        """Lit le numéro de série, exigé par les autres lectures."""
        serial = (await self._json("GET", "/properties/report")).get("sn")
        if not isinstance(serial, str) or not serial:
            raise LocalError(f"{self.host} : numéro de série absent")
        self.serial = serial
        return serial

    async def state(self) -> BatteryState:
        """Lit le mode. Ici c'est `modeType` qui suit l'app, et non `checkMode`."""
        data = await self._json(
            "POST", "/rpc", {"sn": self.serial, "method": "HEMS.GetConfig", "params": {}}
        )
        system_id, mode = _int(data.get("hemsId")), _int(data.get("modeType"))
        if system_id is None or mode is None:
            raise LocalError(f"{self.host} : {data.get('error') or 'mode absent'}")
        return BatteryState(system_id, mode, _int(data.get("dischargeLimit")))
