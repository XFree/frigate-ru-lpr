"""Frigate RU LPR services."""

from __future__ import annotations

import logging
from typing import Any

import aiohttp
import voluptuous as vol
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import (
    CONF_ANNOUNCE_SCRIPT,
    DATA_CONFIG,
    DATA_COORDINATOR,
    DEFAULT_ANNOUNCE_SCRIPT,
    DOMAIN,
)
from .helpers import (
    known_plates_delete_url,
    known_plates_upsert_url,
    known_plates_url,
)

_LOGGER = logging.getLogger(__name__)

SERVICE_ANNOUNCE = "announce"
SERVICE_REFRESH = "refresh"
SERVICE_LIST_KNOWN = "list_known_plates"
SERVICE_UPSERT_KNOWN = "upsert_known_plate"
SERVICE_DELETE_KNOWN = "delete_known_plate"


def _host(hass: HomeAssistant) -> str:
    return str(hass.data[DOMAIN][DATA_CONFIG]["host"])


async def _async_announce(hass: HomeAssistant, call: ServiceCall) -> None:
    conf = hass.data[DOMAIN][DATA_CONFIG]
    script_id = call.data.get("script") or conf.get(
        CONF_ANNOUNCE_SCRIPT, DEFAULT_ANNOUNCE_SCRIPT
    )
    message = call.data.get("message")
    if not message:
        state = hass.states.get("sensor.frigate_ru_lpr_plate")
        if state is None:
            for eid in hass.states.async_entity_ids("sensor"):
                if "frigate_ru_lpr" in eid and "plate" in eid and "crop" not in eid:
                    state = hass.states.get(eid)
                    if state:
                        break
        if state is None:
            raise HomeAssistantError("No plate sensor / message for announce")
        attrs = state.attributes or {}
        label = attrs.get("label") or attrs.get("alias") or attrs.get("name")
        plate = state.state
        if label and str(label) not in ("None", "none", "null"):
            message = f"Проехал {label}"
        elif plate and plate not in ("unknown", "unavailable", "NO_PLATE", ""):
            spoken = " ".join(list(str(plate).upper().replace(" ", "")))
            message = f"Проехал автомобиль с номером {spoken}"
        else:
            raise HomeAssistantError("Nothing to announce")

    domain, _, obj = str(script_id).partition(".")
    if domain != "script" or not obj:
        raise HomeAssistantError(f"Bad announce script: {script_id}")
    await hass.services.async_call(
        "script",
        obj,
        {"message": message},
        blocking=True,
    )


async def async_register_services(hass: HomeAssistant) -> None:
    if hass.services.has_service(DOMAIN, SERVICE_ANNOUNCE):
        return

    async def handle_announce(call: ServiceCall) -> None:
        await _async_announce(hass, call)

    async def _refresh_coordinator() -> None:
        await hass.data[DOMAIN][DATA_COORDINATOR].async_request_refresh()

    async def handle_refresh(call: ServiceCall) -> None:
        await _refresh_coordinator()

    async def handle_list(call: ServiceCall) -> dict[str, Any]:
        session = async_get_clientsession(hass)
        url = known_plates_url(_host(hass))
        try:
            async with session.get(
                url, timeout=aiohttp.ClientTimeout(total=15)
            ) as resp:
                data = await resp.json(content_type=None)
                if resp.status != 200:
                    raise HomeAssistantError(
                        str((data or {}).get("error") or f"HTTP {resp.status}")
                    )
        except aiohttp.ClientError as err:
            raise HomeAssistantError(str(err)) from err
        await _refresh_coordinator()
        return data if isinstance(data, dict) else {"raw": data}

    async def handle_upsert(call: ServiceCall) -> dict[str, Any]:
        plates = call.data["plates"]
        if isinstance(plates, str):
            plates = [
                p.strip() for p in plates.replace(";", ",").split(",") if p.strip()
            ]
        body = {
            "id": call.data["id"],
            "plates": plates,
            "name": call.data.get("name"),
            "alias": call.data.get("alias"),
        }
        session = async_get_clientsession(hass)
        url = known_plates_upsert_url(_host(hass))
        try:
            async with session.post(
                url, json=body, timeout=aiohttp.ClientTimeout(total=15)
            ) as resp:
                data = await resp.json(content_type=None)
                if resp.status != 200:
                    raise HomeAssistantError(
                        str((data or {}).get("error") or f"HTTP {resp.status}")
                    )
        except aiohttp.ClientError as err:
            raise HomeAssistantError(str(err)) from err
        await _refresh_coordinator()
        return data if isinstance(data, dict) else {"ok": True}

    async def handle_delete(call: ServiceCall) -> dict[str, Any]:
        session = async_get_clientsession(hass)
        url = known_plates_delete_url(_host(hass), call.data["id"])
        try:
            async with session.delete(
                url, timeout=aiohttp.ClientTimeout(total=15)
            ) as resp:
                data = await resp.json(content_type=None)
                if resp.status not in (200, 404):
                    raise HomeAssistantError(
                        str((data or {}).get("error") or f"HTTP {resp.status}")
                    )
        except aiohttp.ClientError as err:
            raise HomeAssistantError(str(err)) from err
        await _refresh_coordinator()
        return data if isinstance(data, dict) else {"ok": True}

    hass.services.async_register(
        DOMAIN,
        SERVICE_ANNOUNCE,
        handle_announce,
        schema=vol.Schema(
            {
                vol.Optional("message"): cv.string,
                vol.Optional("script"): cv.entity_id,
            }
        ),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_REFRESH,
        handle_refresh,
        schema=vol.Schema({}),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_LIST_KNOWN,
        handle_list,
        schema=vol.Schema({}),
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_UPSERT_KNOWN,
        handle_upsert,
        schema=vol.Schema(
            {
                vol.Required("id"): cv.string,
                vol.Required("plates"): vol.Any(cv.string, [cv.string]),
                vol.Optional("name"): cv.string,
                vol.Optional("alias"): cv.string,
            }
        ),
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_DELETE_KNOWN,
        handle_delete,
        schema=vol.Schema({vol.Required("id"): cv.string}),
        supports_response=SupportsResponse.OPTIONAL,
    )


async def async_unregister_services(hass: HomeAssistant) -> None:
    for svc in (
        SERVICE_ANNOUNCE,
        SERVICE_REFRESH,
        SERVICE_LIST_KNOWN,
        SERVICE_UPSERT_KNOWN,
        SERVICE_DELETE_KNOWN,
    ):
        if hass.services.has_service(DOMAIN, svc):
            hass.services.async_remove(DOMAIN, svc)
