"""Lecture périodique du système et envoi des ordres."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import replace
from time import monotonic

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .client import ApiError, AuthError, HemsState, Session, ZendureHemsApi
from .const import CONF_BASE_URL, CONF_SYSTEM_ID, CONF_TOKEN, DOMAIN, RELOGIN_MIN_S, SCAN_INTERVAL

_LOGGER = logging.getLogger(__name__)


class SessionTakenError(ApiError):
    """Session prise par un autre appareil, reconnexion différée."""


type HemsConfigEntry = ConfigEntry[HemsCoordinator]


class HemsCoordinator(DataUpdateCoordinator[HemsState]):
    """Un système HEMS."""

    config_entry: HemsConfigEntry

    def __init__(self, hass: HomeAssistant, entry: HemsConfigEntry) -> None:
        super().__init__(
            hass, _LOGGER, config_entry=entry, name=DOMAIN, update_interval=SCAN_INTERVAL
        )
        self.system_id: int = entry.data[CONF_SYSTEM_ID]
        self.api = ZendureHemsApi(
            async_get_clientsession(hass),
            Session(entry.data[CONF_TOKEN], entry.data[CONF_BASE_URL]),
        )
        self._login_lock = asyncio.Lock()
        self._last_login: float | None = None

    async def _relogin(self, refused: Session | None, *, force: bool) -> None:
        async with self._login_lock:
            if self.api.session is not refused:
                return  # une autre requête vient de renouveler la session
            now = monotonic()
            if not force and self._last_login and now - self._last_login < RELOGIN_MIN_S:
                raise SessionTakenError(None, "session refusée, reconnexion différée")
            self._last_login = now
            data = self.config_entry.data
            session = await self.api.login(data[CONF_USERNAME], data[CONF_PASSWORD])
            self.hass.config_entries.async_update_entry(
                self.config_entry,
                data={**data, CONF_TOKEN: session.token, CONF_BASE_URL: session.base_url},
            )

    async def _with_session[T](self, call: Callable[[], Awaitable[T]], *, force: bool) -> T:
        """Exécute l'appel, en se reconnectant une seule fois si la session est refusée."""
        used = self.api.session
        try:
            return await call()
        except AuthError:
            await self._relogin(used, force=force)
        try:
            return await call()
        except AuthError as err:
            # Connexion acceptée mais jeton refusé : ce n'est pas un problème de mot de passe.
            raise ApiError(err.code, "session refusée après reconnexion") from None

    async def _async_update_data(self) -> HemsState:
        try:
            return await self._with_session(lambda: self.api.state(self.system_id), force=False)
        except AuthError as err:
            raise ConfigEntryAuthFailed("Identifiants Zendure refusés") from err
        except SessionTakenError:
            # État inconnu, mais entités disponibles : un ordre doit pouvoir passer.
            _LOGGER.debug("Session prise par un autre appareil, reconnexion différée")
            return replace(self.data, check_mode=None, base_power=None)
        except ApiError as err:
            raise UpdateFailed(str(err)) from err

    async def _command(self, call: Callable[[], Awaitable[None]]) -> None:
        try:
            await self._with_session(call, force=True)
        except AuthError as err:
            self.config_entry.async_start_reauth(self.hass)
            raise HomeAssistantError("Identifiants Zendure refusés") from err
        except ApiError as err:
            raise HomeAssistantError(f"Ordre non confirmé par Zendure ({err})") from err
        await self.async_refresh()

    async def async_set_mode(self, check_mode: int) -> None:
        """Change de mode puis relit l'état réel."""
        await self._command(lambda: self.api.set_mode(self.system_id, check_mode))

    async def async_set_custom_power(self, power: int) -> None:
        """Règle la puissance du mode perso en gardant ses plages horaires."""

        async def call() -> None:
            # Relu juste avant : les plages ont pu être changées dans l'app.
            state = await self.api.state(self.system_id)
            await self.api.set_custom_power(self.system_id, power, state.base_load)

        await self._command(call)
