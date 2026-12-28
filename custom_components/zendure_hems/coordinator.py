"""Mode lu sur les batteries, ordres envoyés par le cloud."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .client import ApiError, AuthError, LocalBattery, LocalError, Session, ZendureHemsApi
from .const import (
    CONF_BASE_URL,
    CONF_BATTERIES,
    CONF_SERIAL,
    CONF_SYSTEM_ID,
    CONF_TOKEN,
    CONFIRM_ATTEMPTS,
    CONFIRM_DELAY_S,
    DOMAIN,
    SCAN_INTERVAL,
)

_LOGGER = logging.getLogger(__name__)

type HemsConfigEntry = ConfigEntry[HemsCoordinator]


@dataclass(frozen=True)
class LocalState:
    """Mode de chaque batterie ; absent si elle ne répond pas."""

    modes: dict[str, int | None]
    discharge_limit: int | None

    @property
    def mode(self) -> int | None:
        """Mode commun aux batteries qui répondent, inconnu si elles se contredisent."""
        known = {mode for mode in self.modes.values() if mode is not None}
        return known.pop() if len(known) == 1 else None

    def confirms(self, mode: int) -> bool:
        """Vrai si toutes les batteries répondent et affichent ce mode."""
        return all(value == mode for value in self.modes.values())


class HemsCoordinator(DataUpdateCoordinator[LocalState]):
    """Un système HEMS. La lecture périodique ne contacte jamais le cloud."""

    config_entry: HemsConfigEntry

    def __init__(self, hass: HomeAssistant, entry: HemsConfigEntry) -> None:
        super().__init__(
            hass, _LOGGER, config_entry=entry, name=DOMAIN, update_interval=SCAN_INTERVAL
        )
        self.system_id: int = entry.data[CONF_SYSTEM_ID]
        http = async_get_clientsession(hass)
        self.batteries = [
            LocalBattery(http, item[CONF_HOST], item[CONF_SERIAL])
            for item in entry.data[CONF_BATTERIES]
        ]
        self.api = ZendureHemsApi(http, Session(entry.data[CONF_TOKEN], entry.data[CONF_BASE_URL]))
        self._order_lock = asyncio.Lock()

    async def _async_update_data(self) -> LocalState:
        results = await asyncio.gather(
            *(battery.state() for battery in self.batteries), return_exceptions=True
        )
        modes: dict[str, int | None] = {}
        limit = None
        for battery, result in zip(self.batteries, results, strict=True):
            modes[battery.host] = None
            if isinstance(result, LocalError):
                _LOGGER.debug("Lecture impossible : %s", result)
            elif isinstance(result, BaseException):
                raise result
            elif result.system_id != self.system_id:
                _LOGGER.debug("%s appartient à un autre système", battery.host)
            else:
                modes[battery.host] = result.mode
                limit = result.discharge_limit or limit
        if all(mode is None for mode in modes.values()):
            raise UpdateFailed("Aucune batterie du système ne répond")
        return LocalState(modes, limit)

    async def _cloud[T](self, call: Callable[[], Awaitable[T]]) -> T:
        """Exécute un appel au cloud, en se reconnectant une seule fois si besoin."""
        try:
            try:
                return await call()
            except AuthError:
                pass
            data = self.config_entry.data
            try:
                session = await self.api.login(data[CONF_USERNAME], data[CONF_PASSWORD])
            except AuthError as err:
                self.config_entry.async_start_reauth(self.hass)
                raise HomeAssistantError("Identifiants Zendure refusés") from err
            self.hass.config_entries.async_update_entry(
                self.config_entry,
                data={**data, CONF_TOKEN: session.token, CONF_BASE_URL: session.base_url},
            )
            return await call()
        except ApiError as err:
            raise HomeAssistantError(f"Ordre non confirmé par Zendure ({err})") from err

    async def async_set_mode(self, mode: int) -> None:
        """Change le mode par le cloud, puis attend que les batteries l'affichent."""
        async with self._order_lock:
            await self._cloud(lambda: self.api.set_mode(self.system_id, mode))
            for attempt in range(CONFIRM_ATTEMPTS):
                if attempt:
                    await asyncio.sleep(CONFIRM_DELAY_S)
                await self.async_refresh()
                if self.last_update_success and self.data.confirms(mode):
                    return
        raise HomeAssistantError(
            "Zendure a accepté le changement de mode, mais les batteries ne le confirment pas"
        )

    async def async_set_custom_power(self, power: int) -> int:
        """Règle la puissance du mode perso et renvoie celle relue dans le cloud."""
        async with self._order_lock:
            # Relu juste avant : les plages horaires ont pu être changées dans l'app.
            before = await self._cloud(lambda: self.api.state(self.system_id))
            await self._cloud(
                lambda: self.api.set_custom_power(self.system_id, power, before.base_load)
            )
            after = await self._cloud(lambda: self.api.state(self.system_id))
        if after.base_power != power:
            raise HomeAssistantError(f"Zendure indique {after.base_power} W au lieu de {power} W")
        return power
