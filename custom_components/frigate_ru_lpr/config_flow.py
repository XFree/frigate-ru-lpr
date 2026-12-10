"""Config flow for Frigate RU LPR."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import aiohttp
import voluptuous as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import aiohttp_client

from .const import (
    CONF_ANNOUNCE_SCRIPT,
    CONF_CAMERA,
    CONF_HOST,
    CONF_TOPIC_PREFIX,
    DEFAULT_ANNOUNCE_SCRIPT,
    DEFAULT_CAMERA,
    DEFAULT_HOST,
    DEFAULT_TOPIC_PREFIX,
    DOMAIN,
)
from .helpers import entry_host, health_url, normalize_host

_LOGGER = logging.getLogger(__name__)

STEP_USER_DATA_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_HOST, default=DEFAULT_HOST): str,
        vol.Optional(CONF_CAMERA, default=DEFAULT_CAMERA): str,
        vol.Optional(CONF_TOPIC_PREFIX, default=DEFAULT_TOPIC_PREFIX): str,
        vol.Optional(CONF_ANNOUNCE_SCRIPT, default=DEFAULT_ANNOUNCE_SCRIPT): str,
    }
)


async def _async_validate_host(hass: HomeAssistant, host: str) -> dict[str, str]:
    """Validate bridge reaches /v1/health. Returns errors dict (empty if ok)."""
    host = normalize_host(host)
    url = health_url(host)
    session = aiohttp_client.async_get_clientsession(hass)
    try:
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=8)) as resp:
            if resp.status != 200:
                _LOGGER.warning("frigate_ru_lpr health %s -> %s", url, resp.status)
                return {"base": "cannot_connect"}
    except (aiohttp.ClientError, asyncio.TimeoutError, OSError) as err:
        _LOGGER.warning("frigate_ru_lpr health failed %s: %s", url, err)
        return {"base": "cannot_connect"}
    return {}


class FrigateRuLprConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Frigate RU LPR."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return FrigateRuLprOptionsFlow()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            host = normalize_host(user_input[CONF_HOST])
            await self.async_set_unique_id(host)
            self._abort_if_unique_id_configured()
            errors = await _async_validate_host(self.hass, host)
            if not errors:
                return self.async_create_entry(
                    title="Frigate RU LPR",
                    data={
                        CONF_HOST: host,
                        CONF_CAMERA: (
                            user_input.get(CONF_CAMERA) or DEFAULT_CAMERA
                        ).strip(),
                        CONF_TOPIC_PREFIX: (
                            user_input.get(CONF_TOPIC_PREFIX) or DEFAULT_TOPIC_PREFIX
                        )
                        .strip()
                        .strip("/")
                        or DEFAULT_TOPIC_PREFIX,
                        CONF_ANNOUNCE_SCRIPT: (
                            user_input.get(CONF_ANNOUNCE_SCRIPT)
                            or DEFAULT_ANNOUNCE_SCRIPT
                        ).strip(),
                    },
                )

        return self.async_show_form(
            step_id="user",
            data_schema=STEP_USER_DATA_SCHEMA,
            errors=errors,
        )


class FrigateRuLprOptionsFlow(OptionsFlow):
    """Options flow for Frigate RU LPR."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        merged = {**self.config_entry.data, **self.config_entry.options}
        cur_host = entry_host(merged)
        cur_camera = str(merged.get(CONF_CAMERA) or DEFAULT_CAMERA)
        cur_prefix = str(merged.get(CONF_TOPIC_PREFIX) or DEFAULT_TOPIC_PREFIX)
        cur_script = str(merged.get(CONF_ANNOUNCE_SCRIPT) or DEFAULT_ANNOUNCE_SCRIPT)

        if user_input is not None:
            host = normalize_host(user_input[CONF_HOST])
            errors = await _async_validate_host(self.hass, host)
            if not errors:
                return self.async_create_entry(
                    title="",
                    data={
                        CONF_HOST: host,
                        CONF_CAMERA: (
                            user_input.get(CONF_CAMERA) or DEFAULT_CAMERA
                        ).strip(),
                        CONF_TOPIC_PREFIX: (
                            user_input.get(CONF_TOPIC_PREFIX) or DEFAULT_TOPIC_PREFIX
                        )
                        .strip()
                        .strip("/")
                        or DEFAULT_TOPIC_PREFIX,
                        CONF_ANNOUNCE_SCRIPT: (
                            user_input.get(CONF_ANNOUNCE_SCRIPT)
                            or DEFAULT_ANNOUNCE_SCRIPT
                        ).strip(),
                    },
                )

        schema = vol.Schema(
            {
                vol.Required(CONF_HOST, default=cur_host): str,
                vol.Optional(CONF_CAMERA, default=cur_camera): str,
                vol.Optional(CONF_TOPIC_PREFIX, default=cur_prefix): str,
                vol.Optional(CONF_ANNOUNCE_SCRIPT, default=cur_script): str,
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema, errors=errors)
