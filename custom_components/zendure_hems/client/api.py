# Adapté de https://github.com/Ebenhoeh80/zendure_cloud (Apache 2.0) :
# réduit au système HEMS, avec ajout du changement de mode et de puissance.
"""Client HTTP du système d'énergie (HEMS) de l'app Zendure.

L'API n'est pas documentée par Zendure. Les identifiants et jetons ne sont jamais journalisés.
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

# Clé publique de l'app Android : donnée du protocole, pas un secret de compte.
APP_PUBLIC_KEY_B64 = (
    "MIGfMA0GCSqGSIb3DQEBAQUAA4GNADCBiQKBgQCwoqArnVK5cuSHL3t9uf3d1CGlmcaFE/NT"
    "+t84RuMfLZzfuZbmElP3XmyywvTkNUlBdr6Za2tjVKQqKo5AVV1cxVpa+GLrLpSuH4U/zeLz"
    "eKLpNy9k+B9FoLXBDT4LaJoIcj9VLhlZWMTLxVwXU5NhI/lxWj7cK337dux7NbKltwIDAQAB"
)

PATH_LOGIN = "auth/app/token"
PATH_LIST = "hems/system/list"
PATH_DETAIL = "hems/system/detail"
PATH_SUBMIT = "hems/system/submit"

# Valeurs de `checkMode`, relevées dans le code de l'app 7.3.0.
MODE_AUTO = 0
MODE_SELF_CONSUMPTION = 9
MODE_TOU = 10
MODE_CUSTOM = 11
MODE_ZENKI = 12


class ApiError(Exception):
    """Refus du serveur (code) ou panne réseau (code absent)."""

    def __init__(self, code: int | None, message: str) -> None:
        super().__init__(f"Zendure {code}: {message}")
        self.code = code


class AuthError(ApiError):
    """Jeton ou identifiants refusés."""


@dataclass(frozen=True)
class Session:
    """Jeton de session et serveur régional."""

    token: str = field(repr=False)
    base_url: str


@dataclass(frozen=True)
class HemsState:
    """État utile de `hems/system/detail`."""

    check_mode: int | None
    base_power: int | None
    base_load: str
    discharge_limit: int | None


def _int(value: Any) -> int | None:
    try:
        return int(value)
    except TypeError, ValueError:
        return None


class ZendureHemsApi:
    """Accès signé au système HEMS."""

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
            raise ApiError(None, "délai dépassé") from None
        except aiohttp.ClientError:
            raise ApiError(None, "erreur réseau") from None
        if status == 401:
            raise AuthError(401, "session refusée")
        if status >= 400:
            raise ApiError(status, "erreur HTTP")
        try:
            payload = json.loads(raw)
        except ValueError:
            raise ApiError(None, "réponse illisible") from None
        if not isinstance(payload, dict):
            raise ApiError(None, "réponse inattendue")
        code = payload.get("code")
        if code == 401:
            raise AuthError(401, "session refusée")
        if code != 200:
            raise ApiError(_int(code), str(payload.get("msg") or "refus sans message"))
        return payload.get("data")

    async def _call(self, path: str, body: dict[str, Any]) -> Any:
        if self.session is None:
            raise AuthError(None, "non connecté")
        return await self._post(self.session.base_url, path, body, self.session.token)

    async def login(self, account: str, password: str) -> Session:
        """Ouvre une session. Le serveur peut fermer celle de l'app sur le même compte."""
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
                raise AuthError(err.code, "identifiants refusés") from None
            raise
        if not isinstance(data, dict) or not data.get("accessToken"):
            raise ApiError(None, "réponse de connexion inattendue")
        base = str(data.get("serverNodeUrl") or "")
        if not base.startswith("https://"):
            base = LOGIN_BASE
        self.session = Session(str(data["accessToken"]), base.rstrip("/") + "/")
        return self.session

    async def systems(self) -> dict[int, str]:
        """Systèmes du compte, partages compris : identifiant et nom."""
        data = await self._call(PATH_LIST, {"pageNum": 1, "pageSize": 50})
        items = data.get("records") if isinstance(data, dict) else data
        return {
            int(item["id"]): str(item.get("name") or item["id"])
            for item in items or []
            if isinstance(item, dict) and _int(item.get("id")) is not None
        }

    async def state(self, system_id: int) -> HemsState:
        """Lit le mode actif. `modeType` ne suit pas les changements : seul `checkMode` compte."""
        data = await self._call(PATH_DETAIL, {"id": system_id})
        if not isinstance(data, dict):
            raise ApiError(None, "détail du système absent")
        return HemsState(
            check_mode=_int(data.get("checkMode")),
            base_power=_int(data.get("basePower")),
            base_load=str(data.get("baseLoad") or ""),
            discharge_limit=_int(data.get("dischargeLimit")),
        )

    async def set_mode(self, system_id: int, check_mode: int) -> None:
        """Change le mode, avec la même requête que l'app."""
        await self._call(PATH_SUBMIT, {"checkMode": check_mode, "id": system_id})

    async def set_custom_power(self, system_id: int, power: int, base_load: str) -> None:
        """Règle la puissance de décharge du mode perso.

        `base_load` contient les plages horaires du mode perso : l'envoyer vide les efface.
        """
        await self._call(PATH_SUBMIT, {"baseLoad": base_load, "basePower": power, "id": system_id})
