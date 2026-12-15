"""Setup dialog: service URL and the language model agent to fall back to."""

import voluptuous as vol
from homeassistant import config_entries

from .const import CONF_FALLBACK, CONF_URL, DEFAULT_FALLBACK, DEFAULT_URL, DOMAIN


class MetisConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()
        if user_input is not None:
            return self.async_create_entry(title="Metis", data=user_input)
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({
                vol.Required(CONF_URL, default=DEFAULT_URL): str,
                vol.Required(CONF_FALLBACK, default=DEFAULT_FALLBACK): str,
            }),
        )
