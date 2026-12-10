"""Frigate RU LPR — NVR bridge client for Home Assistant (crop proxy + config entry)."""

from __future__ import annotations

import logging
import re
from typing import Any

import aiohttp
from aiohttp import web
from homeassistant.components.http import HomeAssistantView
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from .const import (
    CONF_ANNOUNCE_SCRIPT,
    CONF_CAMERA,
    CONF_CROP_PROXY_URL,
    CONF_HOST,
    CONF_TOPIC_PREFIX,
    DATA_CONFIG,
    DATA_COORDINATOR,
    DATA_VIEWS_REGISTERED,
    DEFAULT_ANNOUNCE_SCRIPT,
    DEFAULT_CAMERA,
    DEFAULT_TOPIC_PREFIX,
    DOMAIN,
)
from .coordinator import FrigateRuLprCoordinator
from .helpers import crop_proxy_url, entry_host
from .services import async_register_services, async_unregister_services

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.SENSOR,
    Platform.IMAGE,
]

CAMERA_RE = re.compile(r"^[a-z][a-z0-9_]*$")
EVENT_ID_RE = re.compile(r"^[0-9]+(?:\.[0-9]+)?-[a-zA-Z0-9]+$")
FRAME_TIME_RE = re.compile(r"^[0-9]+(?:\.[0-9]+)?$")
CROP_FILES = frozenset({"plate_0.jpg", "snapshot.jpg"})
PLATE_CROP_RE = re.compile(r"^plate_\d+\.jpg$")

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


def _crop_base(hass: HomeAssistant) -> str:
    conf = hass.data.get(DOMAIN, {}).get(DATA_CONFIG) or {}
    if conf.get(CONF_CROP_PROXY_URL):
        return str(conf[CONF_CROP_PROXY_URL]).rstrip("/")
    host = conf.get(CONF_HOST)
    if host:
        return crop_proxy_url(str(host))
    return ""


class FrigateRuLprCropView(HomeAssistantView):
    """Serve plate crops (same auth model as Frigate notification snapshots)."""

    url = "/api/frigate_ru_lpr/crop/{camera}/{event_id}/{filename}"
    name = "api:frigate_ru_lpr:crop"
    requires_auth = False

    async def get(
        self,
        request: web.Request,
        camera: str,
        event_id: str,
        filename: str,
    ) -> web.Response:
        hass: HomeAssistant = request.app["hass"]
        if filename not in CROP_FILES and not PLATE_CROP_RE.match(filename):
            return web.Response(status=404, text="not found")
        if not CAMERA_RE.match(camera) or not EVENT_ID_RE.match(event_id):
            return web.Response(status=400, text="invalid path")

        base = _crop_base(hass)
        if not base:
            return web.Response(status=503, text="frigate_ru_lpr not configured")
        upstream = f"{base}/{camera}/{event_id}/{filename}"
        try:
            async with aiohttp.ClientSession(
                timeout=aiohttp.ClientTimeout(total=15)
            ) as session, session.get(upstream) as resp:
                if resp.status != 200:
                    _LOGGER.debug("crop upstream %s -> %s", upstream, resp.status)
                    return web.Response(status=404, text="not found")
                data = await resp.read()
        except aiohttp.ClientError as err:
            _LOGGER.warning("crop upstream failed %s: %s", upstream, err)
            return web.Response(status=502, text="upstream error")

        return web.Response(
            body=data,
            content_type="image/jpeg",
            headers={"Cache-Control": "no-cache, max-age=0, must-revalidate"},
        )


class FrigateRuLprRecordingView(HomeAssistantView):
    """Recording main-stream frame (Frigate API) for Lovelace previews."""

    url = "/api/frigate_ru_lpr/recording/{camera}/{frame_time}/snapshot.jpg"
    name = "api:frigate_ru_lpr:recording_snapshot"
    requires_auth = False

    async def get(
        self,
        request: web.Request,
        camera: str,
        frame_time: str,
    ) -> web.Response:
        hass: HomeAssistant = request.app["hass"]
        if not CAMERA_RE.match(camera) or not FRAME_TIME_RE.match(frame_time):
            return web.Response(status=400, text="invalid path")

        crop_base = _crop_base(hass)
        if not crop_base:
            return web.Response(status=503, text="frigate_ru_lpr not configured")
        api_root = crop_base.rsplit("/v1/", 1)[0]
        upstream = f"{api_root}/v1/recording/{camera}/{frame_time}/snapshot.jpg"
        if request.query_string:
            upstream = f"{upstream}?{request.query_string}"
        try:
            async with aiohttp.ClientSession(
                timeout=aiohttp.ClientTimeout(total=25)
            ) as session, session.get(upstream) as resp:
                if resp.status != 200:
                    _LOGGER.debug("recording upstream %s -> %s", upstream, resp.status)
                    return web.Response(status=404, text="not found")
                data = await resp.read()
        except aiohttp.ClientError as err:
            _LOGGER.warning("recording upstream failed %s: %s", upstream, err)
            return web.Response(status=502, text="upstream error")

        return web.Response(
            body=data,
            content_type="image/jpeg",
            headers={"Cache-Control": "public, max-age=86400"},
        )


def _register_views(hass: HomeAssistant) -> None:
    store = hass.data.setdefault(DOMAIN, {})
    if store.get(DATA_VIEWS_REGISTERED):
        return
    hass.http.register_view(FrigateRuLprCropView())
    hass.http.register_view(FrigateRuLprRecordingView())
    store[DATA_VIEWS_REGISTERED] = True


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register HTTP views early for Lovelace cards."""
    hass.data.setdefault(DOMAIN, {})
    _register_views(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Frigate RU LPR from a config entry."""
    hass.data.setdefault(DOMAIN, {})
    merged = {**entry.data, **entry.options}
    host = entry_host(merged)
    topic_prefix = (
        str(merged.get(CONF_TOPIC_PREFIX) or DEFAULT_TOPIC_PREFIX)
        .strip()
        .strip("/")
        or DEFAULT_TOPIC_PREFIX
    )
    conf: dict[str, Any] = {
        CONF_HOST: host,
        CONF_CROP_PROXY_URL: crop_proxy_url(host),
        CONF_CAMERA: merged.get(CONF_CAMERA) or DEFAULT_CAMERA,
        CONF_TOPIC_PREFIX: topic_prefix,
        CONF_ANNOUNCE_SCRIPT: merged.get(CONF_ANNOUNCE_SCRIPT)
        or DEFAULT_ANNOUNCE_SCRIPT,
    }
    hass.data[DOMAIN][DATA_CONFIG] = conf
    hass.data[DOMAIN][entry.entry_id] = conf
    _register_views(hass)

    coordinator = FrigateRuLprCoordinator(hass, host)
    await coordinator.async_config_entry_first_refresh()
    hass.data[DOMAIN][DATA_COORDINATOR] = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    await async_register_services(hass)
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    _LOGGER.info(
        "Frigate RU LPR ready host=%s camera=%s topic_prefix=%s crop=%s",
        host,
        conf[CONF_CAMERA],
        topic_prefix,
        conf[CONF_CROP_PROXY_URL],
    )
    return True


async def _async_update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry (HTTP views stay registered for HA lifetime)."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        hass.data.get(DOMAIN, {}).pop(entry.entry_id, None)
        hass.data.get(DOMAIN, {}).pop(DATA_COORDINATOR, None)
        await async_unregister_services(hass)
        remaining = [
            k
            for k, v in hass.data.get(DOMAIN, {}).items()
            if k
            not in (DATA_CONFIG, DATA_VIEWS_REGISTERED, DATA_COORDINATOR)
            and isinstance(v, dict)
        ]
        if not remaining:
            hass.data.get(DOMAIN, {}).pop(DATA_CONFIG, None)
    return unload_ok
