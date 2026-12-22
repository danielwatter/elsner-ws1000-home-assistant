from __future__ import annotations

import asyncio

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.const import CONF_HOST

from .const import DOMAIN
from .protocol import WS1000Client, WS1000Error


class WS1000ConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        return await self._async_host_form("user", user_input)

    async def async_step_reconfigure(self, user_input=None):
        return await self._async_host_form("reconfigure", user_input)

    async def _async_host_form(self, step_id, user_input):
        entry = self._get_reconfigure_entry() if step_id == "reconfigure" else None
        errors = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            try:
                await asyncio.to_thread(WS1000Client(host).test_connection)
            except (OSError, WS1000Error, UnicodeError):
                errors["base"] = "cannot_connect"
            else:
                if entry is not None:
                    return self.async_update_reload_and_abort(
                        entry, data={CONF_HOST: host}
                    )
                await self.async_set_unique_id(host.lower())
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=f"Elsner WS1000 ({host})",
                    data={CONF_HOST: host},
                )

        field = (
            vol.Required(CONF_HOST, default=entry.data[CONF_HOST])
            if entry is not None
            else vol.Required(CONF_HOST)
        )
        return self.async_show_form(
            step_id=step_id, data_schema=vol.Schema({field: str}), errors=errors
        )
