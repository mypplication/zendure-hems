"""Ajout de l'intégration : compte Zendure, puis choix du système."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import TextSelector, TextSelectorConfig, TextSelectorType

from .client import ApiError, AuthError, ZendureHemsApi
from .const import CONF_BASE_URL, CONF_SYSTEM_ID, CONF_TOKEN, DOMAIN

PASSWORD = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))
USER_SCHEMA = vol.Schema({vol.Required(CONF_USERNAME): str, vol.Required(CONF_PASSWORD): PASSWORD})
REAUTH_SCHEMA = vol.Schema({vol.Required(CONF_PASSWORD): PASSWORD})


class HemsConfigFlow(ConfigFlow, domain=DOMAIN):
    """Configuration par l'interface."""

    def __init__(self) -> None:
        self._data: dict[str, Any] = {}
        self._systems: dict[int, str] = {}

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
                    return await self._create(next(iter(self._systems)))
                return await self.async_step_system()
        return self.async_show_form(step_id="user", data_schema=USER_SCHEMA, errors=errors)

    async def async_step_system(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Choisit le système quand le compte en a plusieurs."""
        if user_input is not None:
            return await self._create(int(user_input[CONF_SYSTEM_ID]))
        choices = {str(key): name for key, name in self._systems.items()}
        return self.async_show_form(
            step_id="system",
            data_schema=vol.Schema({vol.Required(CONF_SYSTEM_ID): vol.In(choices)}),
        )

    async def _create(self, system_id: int) -> ConfigFlowResult:
        await self.async_set_unique_id(str(system_id))
        self._abort_if_unique_id_configured()
        return self.async_create_entry(
            title=self._systems[system_id], data={**self._data, CONF_SYSTEM_ID: system_id}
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
