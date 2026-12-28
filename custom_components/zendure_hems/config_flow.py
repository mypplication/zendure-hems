"""Ajout de l'intégration : compte Zendure, système, puis choix des batteries."""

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
    """Configuration par l'interface."""

    def __init__(self) -> None:
        self._data: dict[str, Any] = {}
        self._systems: dict[int, str] = {}
        self._found: list[FoundBattery] | None = None

    async def _connect(self, account: str, password: str) -> dict[str, str]:
        """Se connecte et liste les systèmes. Renvoie les erreurs du formulaire."""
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
        # La session est gardée : se reconnecter peut déconnecter l'app du téléphone.
        self._data = {
            CONF_USERNAME: account,
            CONF_PASSWORD: password,
            CONF_TOKEN: session.token,
            CONF_BASE_URL: session.base_url,
        }
        return {}

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Demande le compte."""
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = await self._connect(user_input[CONF_USERNAME], user_input[CONF_PASSWORD])
            if not errors:
                if len(self._systems) == 1:
                    return await self._select(next(iter(self._systems)))
                return await self.async_step_system()
        return self.async_show_form(step_id="user", data_schema=USER_SCHEMA, errors=errors)

    async def async_step_system(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Choisit le système quand le compte en a plusieurs."""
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
        """Propose les batteries trouvées ; une adresse peut aussi être saisie."""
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
        """Vérifie que chaque adresse est une batterie du système. Lecture seule."""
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
        """Choisit les batteries, toutes sélectionnées au départ."""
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

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change les adresses des batteries, sans contacter le cloud."""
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
        # Une batterie déjà connue est proposée à sa nouvelle adresse.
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
        """Les identifiants ne sont plus acceptés."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Redemande le mot de passe."""
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = await self._connect(entry.data[CONF_USERNAME], user_input[CONF_PASSWORD])
            if not errors:
                return self.async_update_reload_and_abort(entry, data_updates=self._data)
        return self.async_show_form(
            step_id="reauth_confirm", data_schema=REAUTH_SCHEMA, errors=errors
        )
