"""Read the mode from the batteries over the local network. Never writes anything.

A battery accepts a local order (`HEMS.SetConfig`), but it does not change the system mode
when a Power Hub is present: changes therefore go through the cloud.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

import aiohttp

TIMEOUT = aiohttp.ClientTimeout(total=5)


class LocalError(Exception):
    """Battery unreachable or unexpected response."""


@dataclass(frozen=True)
class BatteryState:
    """Useful part of `HEMS.GetConfig`."""

    system_id: int
    mode: int
    discharge_limit: int | None
    charge_limit: int | None = None
    min_soc: int | None = None  # tenths of a percent
    max_soc: int | None = None  # tenths of a percent


def _int(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


class LocalBattery:
    """A SolarFlow battery."""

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
            raise LocalError(f"{self.host}: {type(err).__name__}") from None
        if not isinstance(payload, dict):
            raise LocalError(f"{self.host}: unexpected response")
        return payload

    async def identify(self) -> str:
        """Read the serial number, required by the other reads."""
        serial = (await self._json("GET", "/properties/report")).get("sn")
        if not isinstance(serial, str) or not serial:
            raise LocalError(f"{self.host}: missing serial number")
        self.serial = serial
        return serial

    async def state(self) -> BatteryState:
        """Read the mode. Here `modeType` follows the app, not `checkMode`."""
        data = await self._json(
            "POST", "/rpc", {"sn": self.serial, "method": "HEMS.GetConfig", "params": {}}
        )
        system_id, mode = _int(data.get("hemsId")), _int(data.get("modeType"))
        if system_id is None or mode is None:
            raise LocalError(f"{self.host}: {data.get('error') or 'missing mode'}")
        return BatteryState(
            system_id,
            mode,
            _int(data.get("dischargeLimit")),
            _int(data.get("chargeLimit")),
            _int(data.get("minSoc")),
            _int(data.get("maxSoc")),
        )
