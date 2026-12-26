"""One independent config entry per MQTT source."""

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback

from .const import DOMAIN
from .model import source_config


def schema(defaults=None):
    defaults = defaults or {}
    return vol.Schema({
        vol.Required("name", default=defaults.get("name", "Funkquelle")): str,
        vol.Required("topic", default=defaults.get("topic", "tele/TasmotaBridge_433_2/RESULT")): str,
        vol.Required("code_path", default=defaults.get("code_path", "RfReceived.Data")): str,
        vol.Optional("time_path", default=defaults.get("time_path", "Time")): str,
    })


class RFConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        errors = {}
        if user_input is not None:
            try:
                data = source_config(user_input)
                await self.async_set_unique_id(f"{data['topic']}|{data['code_path']}")
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title=data["name"], data=data)
            except ValueError:
                errors["base"] = "invalid_source"
        return self.async_show_form(step_id="user", data_schema=schema(user_input), errors=errors)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return RFOptionsFlow()


class RFOptionsFlow(config_entries.OptionsFlow):
    async def async_step_init(self, user_input=None):
        errors = {}
        if user_input is not None:
            try:
                data = source_config(user_input)
                self.hass.config_entries.async_update_entry(self.config_entry, data=data, title=data["name"])
                return self.async_create_entry(title="", data={})
            except ValueError:
                errors["base"] = "invalid_source"
        return self.async_show_form(step_id="init", data_schema=schema(self.config_entry.data), errors=errors)
