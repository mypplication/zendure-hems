# Adapted from https://github.com/Ebenhoeh80/zendure_cloud (Apache 2.0):
# reduced to the HEMS system, with mode and power changes added.
"""HTTP client for the energy system (HEMS) of the Zendure app.

The API is not documented by Zendure. Credentials and tokens are never logged.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from typing import Any

import aiohttp

from .crypto import parse_spki_base64, signature_header

LOGIN_BASE = "https://app.zendure.tech/v2/"
APP_VERSION = "7.3.0"
TIMEOUT = aiohttp.ClientTimeout(total=30)

# Public key of the Android app: protocol data, not an account secret.
APP_PUBLIC_KEY_B64 = (
    "MIGfMA0GCSqGSIb3DQEBAQUAA4GNADCBiQKBgQCwoqArnVK5cuSHL3t9uf3d1CGlmcaFE/NT"
    "+t84RuMfLZzfuZbmElP3XmyywvTkNUlBdr6Za2tjVKQqKo5AVV1cxVpa+GLrLpSuH4U/zeLz"
    "eKLpNy9k+B9FoLXBDT4LaJoIcj9VLhlZWMTLxVwXU5NhI/lxWj7cK337dux7NbKltwIDAQAB"
)

PATH_LOGIN = "auth/app/token"
PATH_LIST = "hems/system/list"
PATH_DETAIL = "hems/system/detail"
PATH_SUBMIT = "hems/system/submit"

# Values of `checkMode`, taken from the code of app 7.3.0.
MODE_AUTO = 0
MODE_SELF_CONSUMPTION = 9
MODE_TOU = 10
MODE_CUSTOM = 11
MODE_ZENKI = 12


class ApiError(Exception):
    """Rejected by the server (code) or network failure (no code)."""

    def __init__(self, code: int | None, message: str) -> None:
        super().__init__(f"Zendure {code}: {message}")
        self.code = code


class AuthError(ApiError):
    """Token or credentials rejected."""


@dataclass(frozen=True)
class Session:
    """Session token and regional server."""

    token: str = field(repr=False)
    base_url: str


@dataclass(frozen=True)
class HemsState:
    """Useful part of `hems/system/detail`."""

    check_mode: int | None
    base_power: int | None
    base_load: str
    charge_limit: int | None = None  # W
    discharge_limit: int | None = None  # W
    min_soc: int | None = None  # tenths of a percent
    max_soc: int | None = None  # tenths of a percent
    backup_reserve: int | None = None  # tenths of a percent, None when it is off


def _int(value: Any) -> int | None:
    try:
        return int(value)
    except TypeError, ValueError:
        return None


class ZendureHemsApi:
    """Signed access to the HEMS system."""

    def __init__(self, http: aiohttp.ClientSession, session: Session | None = None) -> None:
        self._http = http
        self._key = parse_spki_base64(APP_PUBLIC_KEY_B64)
        self.session = session

    async def _post(self, base: str, path: str, body: dict[str, Any], token: str | None) -> Any:
        timestamp = int(time.time())
        headers = {
            "Accept-Language": "en",
            "Content-Type": "application/json; charset=UTF-8",
            "appVersion": APP_VERSION,
            "timestamps": str(timestamp),
            "sign": signature_header(self._key, APP_VERSION, path, timestamp),
            "style": "light",
        }
        if token:
            headers["Blade-Auth"] = f"bearer {token}"
        try:
            async with self._http.post(
                base + path, data=json.dumps(body).encode(), headers=headers, timeout=TIMEOUT
            ) as response:
                status = response.status
                raw = await response.read()
        except TimeoutError:
            raise ApiError(None, "timeout") from None
        except aiohttp.ClientError:
            raise ApiError(None, "network error") from None
        if status == 401:
            raise AuthError(401, "session rejected")
        if status >= 400:
            raise ApiError(status, "HTTP error")
        try:
            payload = json.loads(raw)
        except ValueError:
            raise ApiError(None, "unreadable response") from None
        if not isinstance(payload, dict):
            raise ApiError(None, "unexpected response")
        code = payload.get("code")
        if code == 401:
            raise AuthError(401, "session rejected")
        if code != 200:
            raise ApiError(_int(code), str(payload.get("msg") or "rejected without a message"))
        return payload.get("data")

    async def _call(self, path: str, body: dict[str, Any]) -> Any:
        if self.session is None:
            raise AuthError(None, "not signed in")
        return await self._post(self.session.base_url, path, body, self.session.token)

    async def login(self, account: str, password: str) -> Session:
        """Sign in. The server may close the app session of the same account."""
        body = {
            "account": account,
            "appType": "Android",
            "grantType": "password",
            "password": password,
            "tenantId": "",
        }
        try:
            data = await self._post(LOGIN_BASE, PATH_LOGIN, body, None)
        except ApiError as err:
            if err.code in (400, 403):
                raise AuthError(err.code, "credentials rejected") from None
            raise
        if not isinstance(data, dict) or not data.get("accessToken"):
            raise ApiError(None, "unexpected sign-in response")
        base = str(data.get("serverNodeUrl") or "")
        if not base.startswith("https://"):
            base = LOGIN_BASE
        self.session = Session(str(data["accessToken"]), base.rstrip("/") + "/")
        return self.session

    async def systems(self) -> dict[int, str]:
        """Systems of the account, shared ones included: id and name."""
        data = await self._call(PATH_LIST, {"pageNum": 1, "pageSize": 50})
        items = data.get("records") if isinstance(data, dict) else data
        return {
            int(item["id"]): str(item.get("name") or item["id"]).strip()
            for item in items or []
            if isinstance(item, dict) and _int(item.get("id")) is not None
        }

    async def state(self, system_id: int) -> HemsState:
        """Read the active mode. `modeType` does not follow changes: only `checkMode` counts."""
        data = await self._call(PATH_DETAIL, {"id": system_id})
        if not isinstance(data, dict):
            raise ApiError(None, "missing system details")
        return HemsState(
            check_mode=_int(data.get("checkMode")),
            base_power=_int(data.get("basePower")),
            base_load=str(data.get("baseLoad") or ""),
            charge_limit=_int(data.get("chargeLimit")),
            discharge_limit=_int(data.get("dischargeLimit")),
            min_soc=_int(data.get("minSoc")),
            max_soc=_int(data.get("socSet")),
            backup_reserve=(_int(data.get("psReserve")) or None)
            if _int(data.get("psSwitch")) == 1
            else None,
        )

    async def set_mode(self, system_id: int, check_mode: int) -> None:
        """Change the mode, with the same request as the app."""
        await self._call(PATH_SUBMIT, {"checkMode": check_mode, "id": system_id})

    async def set_custom_power(self, system_id: int, power: int, base_load: str) -> None:
        """Set the power of the custom mode: positive to discharge, negative to charge.

        `base_load` holds the custom mode schedule: sending it empty erases the schedule.
        """
        await self._call(PATH_SUBMIT, {"baseLoad": base_load, "basePower": power, "id": system_id})

    async def set_soc_limits(self, system_id: int, min_soc: int, max_soc: int) -> None:
        """Set the charge levels, in tenths of a percent. The app always sends both."""
        await self._call(PATH_SUBMIT, {"id": system_id, "minSoc": min_soc, "socSet": max_soc})

    async def set_power_limits(self, system_id: int, charge: int, discharge: int) -> None:
        """Set the maximum powers, in W. The app always sends both."""
        await self._call(
            PATH_SUBMIT, {"chargeLimit": charge, "dischargeLimit": discharge, "id": system_id}
        )
