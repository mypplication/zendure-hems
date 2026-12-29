"""Mode read from the batteries, orders sent through the cloud."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass, field

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .client import (
    MODE_CUSTOM,
    ApiError,
    AuthError,
    LocalBattery,
    LocalError,
    Session,
    ZendureHemsApi,
)
from .const import (
    CHARGE_LIMIT,
    CONF_BASE_URL,
    CONF_BATTERIES,
    CONF_SERIAL,
    CONF_SYSTEM_ID,
    CONF_TOKEN,
    CONFIRM_ATTEMPTS,
    CONFIRM_DELAY_S,
    DEFAULT_MAX_POWER,
    DISCHARGE_LIMIT,
    DOMAIN,
    LIMIT_CONFIRM_ATTEMPTS,
    LIMITS,
    MAX_SOC,
    MIN_SOC,
    MODES,
    SCAN_INTERVAL,
)

_LOGGER = logging.getLogger(__name__)

type HemsConfigEntry = ConfigEntry[HemsCoordinator]


def _error(key: str, **placeholders: str) -> HomeAssistantError:
    """Error shown to the user in their own language."""
    return HomeAssistantError(
        translation_domain=DOMAIN, translation_key=key, translation_placeholders=placeholders
    )


@dataclass(frozen=True)
class LastOrder:
    """Result of the last order; `error` is None if it succeeded."""

    order: str
    value: str | int
    time: str
    error: str | None = None
    message: str | None = None


@dataclass(frozen=True)
class LocalState:
    """Mode of each battery; None if it does not answer."""

    modes: dict[str, int | None]
    discharge_limit: int | None
    charge_limit: int | None = None
    # Limits on which the answering batteries agree.
    limits: dict[str, int] = field(default_factory=dict)

    @property
    def mode(self) -> int | None:
        """Mode shared by the answering batteries, None if they disagree."""
        known = {mode for mode in self.modes.values() if mode is not None}
        return known.pop() if len(known) == 1 else None

    def confirms(self, mode: int) -> bool:
        """True if every battery answers and shows this mode."""
        return all(value == mode for value in self.modes.values())


class HemsCoordinator(DataUpdateCoordinator[LocalState]):
    """A HEMS system. The mode is polled locally, never through the cloud."""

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
        self.last_order: LastOrder | None = None
        # Custom mode power stored by Zendure, None until it is read.
        self.custom_power: int | None = None
        self._power_requested = False
        self._last_mode: int | None = None

    async def _async_update_data(self) -> LocalState:
        results = await asyncio.gather(
            *(battery.state() for battery in self.batteries), return_exceptions=True
        )
        modes: dict[str, int | None] = {}
        limit = charge_limit = None
        seen: dict[str, set[int | None]] = {name: set() for name in LIMITS}
        for battery, result in zip(self.batteries, results, strict=True):
            modes[battery.host] = None
            if isinstance(result, LocalError):
                _LOGGER.debug("Cannot read: %s", result)
            elif isinstance(result, BaseException):
                raise result
            elif result.system_id != self.system_id:
                _LOGGER.debug("%s belongs to another system", battery.host)
            else:
                modes[battery.host] = result.mode
                limit = result.discharge_limit or limit
                charge_limit = result.charge_limit or charge_limit
                for name in LIMITS:
                    seen[name].add(getattr(result, name))
        if all(mode is None for mode in modes.values()):
            raise UpdateFailed("No battery of the system answers")
        limits = {
            name: value
            for name, values in seen.items()
            if len(values) == 1 and (value := next(iter(values))) is not None
        }
        state = LocalState(modes, limit, charge_limit, limits)
        self._follow_mode(state.mode)
        return state

    @property
    def power_range(self) -> tuple[int, int]:
        """Custom mode power allowed by the system: charge (negative), then discharge."""
        return -(self.data.charge_limit or 0), self.data.discharge_limit or DEFAULT_MAX_POWER

    def _follow_mode(self, mode: int | None) -> None:
        """Read the custom mode power at startup and whenever this mode becomes active."""
        entered = mode == MODE_CUSTOM and self._last_mode != MODE_CUSTOM
        if mode is not None:
            self._last_mode = mode
        if entered or not self._power_requested:
            self._power_requested = True
            self.config_entry.async_create_background_task(
                self.hass, self._read_custom_power(), f"{DOMAIN} custom power"
            )

    async def _read_custom_power(self) -> None:
        """Best effort: never signs in again, which could sign the phone app out."""
        async with self._order_lock:
            try:
                state = await self.api.state(self.system_id)
            except ApiError as err:
                _LOGGER.debug("Cannot read the custom mode power: %s", err)
                return
            self._set_known_power(state.base_power)

    def _set_known_power(self, power: int | None) -> None:
        if power is not None and power != self.custom_power:
            self.custom_power = power
            self.async_update_listeners()

    async def _cloud[T](self, call: Callable[[], Awaitable[T]]) -> T:
        """Run a cloud call, signing in again once if needed."""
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
                raise _error("credentials_rejected") from err
            self.hass.config_entries.async_update_entry(
                self.config_entry,
                data={**data, CONF_TOKEN: session.token, CONF_BASE_URL: session.base_url},
            )
            return await call()
        except ApiError as err:
            raise _error("order_failed", error=str(err)) from err

    @asynccontextmanager
    async def _order(self, order: str, value: str | int) -> AsyncIterator[None]:
        """Run one order at a time and keep its result."""
        async with self._order_lock:
            error = message = None
            try:
                yield
            except Exception as err:
                error = getattr(err, "translation_key", None) or type(err).__name__
                message = str(err)
                raise
            finally:
                # A cancelled order has no known result: the previous one is kept.
                cancelling = (task := asyncio.current_task()) is not None and task.cancelling()
                if not cancelling:
                    now = dt_util.now().isoformat(timespec="seconds")
                    self.last_order = LastOrder(order, value, now, error, message)
                    self.async_update_listeners()

    async def async_set_mode(self, mode: int) -> None:
        """Change the mode through the cloud, then wait for the batteries to show it."""
        name = next((key for key, code in MODES.items() if code == mode), mode)
        async with self._order("mode", name):
            await self._send_mode(mode)

    async def async_set_custom_power(self, power: int) -> None:
        """Set the custom mode power, without changing the mode."""
        async with self._order("custom_power", power):
            await self._send_power(power)

    async def async_set_custom_mode(self, power: int) -> None:
        """Set the power, then switch to custom mode: the previous power is never applied."""
        async with self._order("custom_mode", power):
            low, high = self.power_range
            if not low <= power <= high:
                raise ServiceValidationError(
                    translation_domain=DOMAIN,
                    translation_key="power_out_of_range",
                    translation_placeholders={
                        "power": str(power),
                        "min": str(low),
                        "max": str(high),
                    },
                )
            await self._send_power(power)
            await self._send_mode(MODE_CUSTOM)

    async def _send_mode(self, mode: int) -> None:
        await self._cloud(lambda: self.api.set_mode(self.system_id, mode))
        for attempt in range(CONFIRM_ATTEMPTS):
            if attempt:
                await asyncio.sleep(CONFIRM_DELAY_S)
            await self.async_refresh()
            if self.last_update_success and self.data.confirms(mode):
                return
        raise _error("mode_not_confirmed")

    async def _send_power(self, power: int) -> None:
        # Read just before: the schedule may have been changed in the app.
        before = await self._cloud(lambda: self.api.state(self.system_id))
        await self._cloud(
            lambda: self.api.set_custom_power(self.system_id, power, before.base_load)
        )
        after = await self._cloud(lambda: self.api.state(self.system_id))
        self._set_known_power(after.base_power)
        if after.base_power != power:
            raise _error("power_not_applied", actual=str(after.base_power), expected=str(power))

    async def async_set_limit(self, name: str, value: int) -> None:
        """Change one limit. The app sends them in pairs: the other one is read just before."""
        async with self._order(name, value // 10 if name in (MIN_SOC, MAX_SOC) else value):
            before = await self._cloud(lambda: self.api.state(self.system_id))
            pair = (
                (MIN_SOC, MAX_SOC)
                if name in (MIN_SOC, MAX_SOC)
                else (CHARGE_LIMIT, DISCHARGE_LIMIT)
            )
            wanted = {key: getattr(before, key) for key in pair} | {name: value}
            if None in wanted.values():
                raise _error("limits_unknown")
            first, second = (wanted[key] for key in pair)
            if name in (MIN_SOC, MAX_SOC):
                reserve = before.backup_reserve
                if reserve is not None and not first <= reserve <= second:
                    raise _error("backup_reserve", reserve=f"{reserve / 10:g}")
                await self._cloud(lambda: self.api.set_soc_limits(self.system_id, first, second))
            else:
                await self._cloud(lambda: self.api.set_power_limits(self.system_id, first, second))
            after = await self._cloud(lambda: self.api.state(self.system_id))
            if any(getattr(after, key) != wanted[key] for key in pair):
                raise _error("limit_not_applied")
            # Accepted: give the batteries a moment to show it, the next polls will follow anyway.
            for attempt in range(LIMIT_CONFIRM_ATTEMPTS):
                if attempt:
                    await asyncio.sleep(CONFIRM_DELAY_S)
                await self.async_refresh()
                if self.last_update_success and self.data.limits.get(name) == value:
                    return
            _LOGGER.debug("The batteries do not show the new %s yet", name)
