"""WebSocket API commands for fast Lovelace pagination, filtering, and known plates."""

from __future__ import annotations

import logging
from typing import Any

import aiohttp
import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import (
    CONF_CAMERA,
    CONF_HOST,
    DATA_CONFIG,
    DATA_COORDINATOR,
    DATA_WS_REGISTERED,
    DEFAULT_CAMERA,
    DOMAIN,
)
from .helpers import events_url, known_plates_upsert_url, known_plates_url

_LOGGER = logging.getLogger(__name__)


def _bridge_conf(hass: HomeAssistant) -> dict[str, Any] | None:
    conf = hass.data.get(DOMAIN, {}).get(DATA_CONFIG)
    if not isinstance(conf, dict) or not conf.get(CONF_HOST):
        return None
    return conf


@websocket_api.websocket_command(
    {
        vol.Required("type"): "frigate_ru_lpr/events",
        vol.Optional("camera"): cv.string,
        vol.Optional("page", default=1): vol.All(int, vol.Range(min=1, max=200)),
        vol.Optional("page_size", default=12): vol.All(int, vol.Range(min=1, max=25)),
        vol.Optional("limit", default=200): vol.All(int, vol.Range(min=1, max=200)),
        vol.Optional("only_recognized", default=False): cv.boolean,
        vol.Optional("known_only", default=False): cv.boolean,
        vol.Optional("known_id"): cv.string,
        vol.Optional("q", default=""): cv.string,
        vol.Optional("min_speed"): vol.Coerce(float),
        vol.Optional("before"): cv.string,
        vol.Optional("refresh", default=False): cv.boolean,
    }
)
@websocket_api.async_response
async def ws_get_events(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Fetch paginated, filtered, server-joined LPR events from NVR bridge."""
    conf = _bridge_conf(hass)
    if conf is None:
        connection.send_error(msg["id"], "not_configured", "Frigate RU LPR is not configured")
        return

    camera = (msg.get("camera") or conf.get(CONF_CAMERA) or DEFAULT_CAMERA).strip()
    params: dict[str, Any] = {
        "cameras": camera,
        "labels": "car,motorcycle",
        "limit": msg["limit"],
        "page": msg["page"],
        "page_size": msg["page_size"],
        "has_snapshot": "1",
        "min_score": "0.6",
    }
    if msg["only_recognized"]:
        params["only_recognized"] = "1"
    if msg["known_only"]:
        params["known_only"] = "1"
    if msg.get("known_id"):
        params["known_id"] = msg["known_id"]
    if msg.get("q"):
        params["q"] = msg["q"]
    if msg.get("min_speed") and float(msg["min_speed"]) > 0:
        params["min_speed"] = msg["min_speed"]
    if msg.get("before"):
        params["before"] = msg["before"]
    if msg["refresh"]:
        params["refresh"] = "1"

    url = events_url(str(conf[CONF_HOST]), params)
    session = async_get_clientsession(hass)
    try:
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=15)) as resp:
            data = await resp.json(content_type=None)
            if resp.status != 200:
                connection.send_error(
                    msg["id"],
                    "upstream_error",
                    str((data or {}).get("error") if isinstance(data, dict) else f"HTTP {resp.status}"),
                )
                return
    except (aiohttp.ClientError, TimeoutError, ValueError) as err:
        _LOGGER.debug("ws events failed %s: %s", url, err)
        connection.send_error(msg["id"], "cannot_connect", str(err))
        return

    connection.send_result(msg["id"], data)


@websocket_api.websocket_command(
    {
        vol.Required("type"): "frigate_ru_lpr/known_plates/list",
    }
)
@websocket_api.async_response
async def ws_list_known_plates(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Return known vehicles list."""
    conf = _bridge_conf(hass)
    if conf is None:
        connection.send_error(msg["id"], "not_configured", "Frigate RU LPR is not configured")
        return

    url = known_plates_url(str(conf[CONF_HOST]))
    session = async_get_clientsession(hass)
    try:
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=10)) as resp:
            data = await resp.json(content_type=None)
            if resp.status != 200:
                connection.send_error(msg["id"], "upstream_error", f"HTTP {resp.status}")
                return
    except (aiohttp.ClientError, TimeoutError, ValueError) as err:
        connection.send_error(msg["id"], "cannot_connect", str(err))
        return
    connection.send_result(msg["id"], data)


@websocket_api.websocket_command(
    {
        vol.Required("type"): "frigate_ru_lpr/known_plates/upsert",
        vol.Required("id"): cv.string,
        vol.Required("plates"): vol.Any(cv.string, [cv.string]),
        vol.Optional("name", default=""): cv.string,
        vol.Optional("alias", default=""): cv.string,
    }
)
@websocket_api.async_response
async def ws_upsert_known_plate(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Upsert a known vehicle from the Lovelace feed card."""
    conf = _bridge_conf(hass)
    if conf is None:
        connection.send_error(msg["id"], "not_configured", "Frigate RU LPR is not configured")
        return

    plates = msg["plates"]
    if isinstance(plates, str):
        plates = [p.strip() for p in plates.replace(";", ",").split(",") if p.strip()]
    body = {
        "id": msg["id"].strip(),
        "plates": plates,
        "name": msg.get("name", "").strip() or None,
        "alias": msg.get("alias", "").strip() or None,
    }
    url = known_plates_upsert_url(str(conf[CONF_HOST]))
    session = async_get_clientsession(hass)
    try:
        async with session.post(
            url, json=body, timeout=aiohttp.ClientTimeout(total=15)
        ) as resp:
            data = await resp.json(content_type=None)
            if resp.status != 200:
                connection.send_error(
                    msg["id"],
                    "upstream_error",
                    str((data or {}).get("error") if isinstance(data, dict) else f"HTTP {resp.status}"),
                )
                return
    except (aiohttp.ClientError, TimeoutError, ValueError) as err:
        connection.send_error(msg["id"], "cannot_connect", str(err))
        return

    coord = hass.data.get(DOMAIN, {}).get(DATA_COORDINATOR)
    if coord is not None:
        await coord.async_request_refresh()
    connection.send_result(msg["id"], data)


@callback
def async_register_ws(hass: HomeAssistant) -> None:
    """Register WebSocket commands once per HA lifetime."""
    store = hass.data.setdefault(DOMAIN, {})
    if store.get(DATA_WS_REGISTERED):
        return
    websocket_api.async_register_command(hass, ws_get_events)
    websocket_api.async_register_command(hass, ws_list_known_plates)
    websocket_api.async_register_command(hass, ws_upsert_known_plate)
    store[DATA_WS_REGISTERED] = True
