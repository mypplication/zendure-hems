"""Setup: Zendure account, system, then battery selection."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_USERNAME
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo

from .client import ApiError, AuthError, LocalBattery, LocalError, ZendureHemsApi
from .const import (
    CONF_BASE_URL,
    CONF_BATTERIES,
    CONF_SERIAL,
    CONF_SYSTEM_ID,
    CONF_TOKEN,
    DOMAIN,
)
from .discovery import FoundBattery, async_discover

PASSWORD = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))
USER_SCHEMA = vol.Schema({vol.Required(CONF_USERNAME): str, vol.Required(CONF_PASSWORD): PASSWORD})
HOSTS = TextSelector(TextSelectorConfig(multiple=True))
REAUTH_SCHEMA = vol.Schema({vol.Required(CONF_PASSWORD): PASSWORD})


class HemsConfigFlow(ConfigFlow, domain=DOMAIN):
    """Configuration through the UI."""

    def __init__(self) -> None:
        self._data: dict[str, Any] = {}
        self._systems: dict[int, str] = {}
        self._found: list[FoundBattery] | None = None

    async def _connect(self, account: str, password: str) -> dict[str, str]:
        """Sign in and list the systems. Returns the form errors."""
        api = ZendureHemsApi(async_get_clientsession(self.hass))
        try:
            session = await api.login(account, password)
            self._systems = await api.systems()
        except AuthError:
            return {"base": "invalid_auth"}
        except ApiError as err:
            return {"base": "cannot_connect" if err.code is None else "refused"}
        if not self._systems:
            return {"base": "no_system"}
        # The session is kept: signing in again may sign the phone app out.
        self._data = {
            CONF_USERNAME: account,
            CONF_PASSWORD: password,
            CONF_TOKEN: session.token,
            CONF_BASE_URL: session.base_url,
        }
        return {}

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask for the account."""
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = await self._connect(user_input[CONF_USERNAME], user_input[CONF_PASSWORD])
            if not errors:
                if len(self._systems) == 1:
                    return await self._select(next(iter(self._systems)))
                return await self.async_step_system()
        return self.async_show_form(step_id="user", data_schema=USER_SCHEMA, errors=errors)

    async def async_step_system(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Choose the system when the account has several."""
        if user_input is not None:
            return await self._select(int(user_input[CONF_SYSTEM_ID]))
        choices = {str(key): name for key, name in self._systems.items()}
        return self.async_show_form(
            step_id="system",
            data_schema=vol.Schema({vol.Required(CONF_SYSTEM_ID): vol.In(choices)}),
        )

    async def _select(self, system_id: int) -> ConfigFlowResult:
        await self.async_set_unique_id(str(system_id))
        self._abort_if_unique_id_configured()
        self._data[CONF_SYSTEM_ID] = system_id
        return await self.async_step_batteries()

    async def _batteries_schema(self, system_id: int) -> vol.Schema:
        """Suggest the batteries found; an address can also be typed."""
        if self._found is None:
            self._found = await async_discover(self.hass, system_id)
        field: TextSelector | SelectSelector = HOSTS
        if self._found:
            field = SelectSelector(
                SelectSelectorConfig(
                    options=[
                        SelectOptionDict(value=item.host, label=item.label) for item in self._found
                    ],
                    multiple=True,
                    custom_value=True,
                    mode=SelectSelectorMode.DROPDOWN,
                )
            )
        return vol.Schema({vol.Required(CONF_BATTERIES): field})

    async def _find(
        self, hosts: list[str], system_id: int
    ) -> tuple[list[dict[str, str]], dict[str, str]]:
        """Check that each address is a battery of the system. Read-only."""
        found: dict[str, dict[str, str]] = {}
        for host in hosts:
            battery = LocalBattery(async_get_clientsession(self.hass), host.strip())
            try:
                serial = await battery.identify()
                state = await battery.state()
            except LocalError:
                return [], {"base": "battery_unreachable"}
            if state.system_id != system_id:
                return [], {"base": "other_system"}
            found[serial] = {CONF_HOST: battery.host, CONF_SERIAL: serial}
        return list(found.values()), {} if found else {"base": "battery_unreachable"}

    async def async_step_batteries(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Choose the batteries, all selected at first."""
        errors: dict[str, str] = {}
        system_id = self._data[CONF_SYSTEM_ID]
        if user_input is not None:
            batteries, errors = await self._find(user_input[CONF_BATTERIES], system_id)
            if not errors:
                return self.async_create_entry(
                    title=self._systems[system_id], data={**self._data, CONF_BATTERIES: batteries}
                )
        schema = await self._batteries_schema(system_id)
        found = {CONF_BATTERIES: [item.host for item in self._found or []]}
        return self.async_show_form(
            step_id="batteries",
            data_schema=self.add_suggested_values_to_schema(schema, user_input or found),
            errors=errors,
        )

    async def async_step_zeroconf(self, discovery_info: ZeroconfServiceInfo) -> ConfigFlowResult:
        """Follow a configured battery that moved to another address."""
        serial, host = discovery_info.properties.get("sn"), discovery_info.host
        for entry in self._async_current_entries(include_ignore=False):
            batteries = entry.data[CONF_BATTERIES]
            known = next((item for item in batteries if item[CONF_SERIAL] == serial), None)
            if known is None:
                continue
            if known[CONF_HOST] == host:
                break
            # The announcement alone is not trusted: the battery has to confirm it.
            found, errors = await self._find([host], entry.data[CONF_SYSTEM_ID])
            if errors or found[0][CONF_SERIAL] != serial:
                break
            self.hass.config_entries.async_update_entry(
                entry,
                data={
                    **entry.data,
                    CONF_BATTERIES: [found[0] if item is known else item for item in batteries],
                },
            )
            self.hass.config_entries.async_schedule_reload(entry.entry_id)
            break
        else:
            return self.async_abort(reason="not_configured")
        return self.async_abort(reason="already_configured")

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the battery addresses without contacting the cloud."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            batteries, errors = await self._find(
                user_input[CONF_BATTERIES], entry.data[CONF_SYSTEM_ID]
            )
            if not errors:
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_BATTERIES: batteries}
                )
        schema = await self._batteries_schema(entry.data[CONF_SYSTEM_ID])
        # A known battery is suggested at its new address.
        hosts = {item.serial: item.host for item in self._found or []}
        current = {
            CONF_BATTERIES: [
                hosts.get(item[CONF_SERIAL], item[CONF_HOST]) for item in entry.data[CONF_BATTERIES]
            ]
        }
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(schema, user_input or current),
            errors=errors,
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        """The credentials are no longer accepted."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the password again."""
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = await self._connect(entry.data[CONF_USERNAME], user_input[CONF_PASSWORD])
            if not errors:
                return self.async_update_reload_and_abort(entry, data_updates=self._data)
        return self.async_show_form(
            step_id="reauth_confirm", data_schema=REAUTH_SCHEMA, errors=errors
        )
