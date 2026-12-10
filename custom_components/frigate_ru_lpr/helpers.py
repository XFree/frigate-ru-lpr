"""Helpers for Frigate RU LPR bridge URLs and MQTT topics."""

from __future__ import annotations

from typing import Any
from urllib.parse import quote, urlencode, urlparse, urlunparse

from .const import (
    CONF_CROP_PROXY_URL,
    CONF_HOST,
    DEFAULT_CAMERA,
    DEFAULT_HOST,
    DEFAULT_TOPIC_PREFIX,
)


def normalize_host(raw: str) -> str:
    """Return scheme://host[:port] without trailing slash or path."""
    text = (raw or "").strip().rstrip("/")
    if not text:
        return DEFAULT_HOST
    if "://" not in text:
        text = f"http://{text}"
    parsed = urlparse(text)
    if not parsed.scheme or not parsed.netloc:
        return text
    return urlunparse((parsed.scheme, parsed.netloc, "", "", "", "")).rstrip("/")


def host_from_crop_proxy_url(crop_url: str) -> str:
    """http://host:9310/v1/crop -> http://host:9310."""
    text = (crop_url or "").strip().rstrip("/")
    if "/v1/" in text:
        return normalize_host(text.split("/v1/", 1)[0])
    return normalize_host(text)


def crop_proxy_url(host: str) -> str:
    return f"{normalize_host(host)}/v1/crop"


def health_url(host: str) -> str:
    return f"{normalize_host(host)}/v1/health"


def recent_url(host: str, *, limit: int = 40) -> str:
    return f"{normalize_host(host)}/v1/recent?limit={int(limit)}"


def events_url(host: str, params: dict[str, Any] | None = None) -> str:
    base = f"{normalize_host(host)}/v1/events"
    if not params:
        return base
    clean = {k: v for k, v in params.items() if v is not None and v != ""}
    return f"{base}?{urlencode(clean)}" if clean else base


def known_plates_url(host: str) -> str:
    return f"{normalize_host(host)}/v1/known_plates"


def known_plates_upsert_url(host: str) -> str:
    return f"{normalize_host(host)}/v1/known_plates/upsert"


def known_plates_delete_url(host: str, vehicle_id: str) -> str:
    return f"{normalize_host(host)}/v1/known_plates/{quote(vehicle_id, safe='')}"


def entry_host(data: dict) -> str:
    """Resolve host from config entry or legacy YAML-shaped dict."""
    if data.get(CONF_HOST):
        return normalize_host(str(data[CONF_HOST]))
    if data.get(CONF_CROP_PROXY_URL):
        return host_from_crop_proxy_url(str(data[CONF_CROP_PROXY_URL]))
    return DEFAULT_HOST


def mqtt_bridge_status_topic(prefix: str = DEFAULT_TOPIC_PREFIX) -> str:
    clean = (prefix or DEFAULT_TOPIC_PREFIX).strip().strip("/")
    return f"{clean}/bridge/status"


def mqtt_plate_state_topic(
    camera: str = DEFAULT_CAMERA, prefix: str = DEFAULT_TOPIC_PREFIX
) -> str:
    clean = (prefix or DEFAULT_TOPIC_PREFIX).strip().strip("/")
    return f"{clean}/{camera}/state"


def mqtt_plate_image_topic(
    camera: str = DEFAULT_CAMERA, prefix: str = DEFAULT_TOPIC_PREFIX
) -> str:
    clean = (prefix or DEFAULT_TOPIC_PREFIX).strip().strip("/")
    return f"{clean}/{camera}/plate_image"
