"""Setup dialog: service URL and fallback agent. Options: journal on Olymp, voice on Thoth."""

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback

from .const import (
    CONF_FALLBACK, CONF_JOURNAL_TOKEN, CONF_JOURNAL_URL, CONF_URL, CONF_VOICE, CONF_VOICE_SPEED, CONF_VOICE_URL,
    CONF_VOICE_VOLUME, DEFAULT_FALLBACK, DEFAULT_SPEED, DEFAULT_URL, DEFAULT_VOICE, DEFAULT_VOLUME, DOMAIN, VOICES,
)


class MetisConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return MetisOptionsFlow()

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


class MetisOptionsFlow(config_entries.OptionsFlow):
    """Journal target. The token is stored in Home Assistant, only its hash on Olymp."""

    async def async_step_init(self, user_input=None):
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        opts = self.config_entry.options
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema({
                vol.Optional(CONF_JOURNAL_URL, default=opts.get(CONF_JOURNAL_URL, "")): str,
                vol.Optional(CONF_JOURNAL_TOKEN, default=opts.get(CONF_JOURNAL_TOKEN, "")): str,
                vol.Optional(CONF_VOICE_URL, default=opts.get(CONF_VOICE_URL, "")): str,
                vol.Required(CONF_VOICE, default=opts.get(CONF_VOICE, DEFAULT_VOICE)): vol.In(VOICES),
                vol.Required(CONF_VOICE_VOLUME, default=opts.get(CONF_VOICE_VOLUME, DEFAULT_VOLUME)):
                    vol.All(vol.Coerce(float), vol.Range(min=0.3, max=4)),
                vol.Required(CONF_VOICE_SPEED, default=opts.get(CONF_VOICE_SPEED, DEFAULT_SPEED)):
                    vol.All(vol.Coerce(float), vol.Range(min=0.5, max=2)),
            }),
        )
