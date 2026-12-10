"""Shared device info for Frigate RU LPR entities."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo

from .const import DOMAIN


def bridge_device_info(host: str) -> DeviceInfo:
    return DeviceInfo(
        identifiers={(DOMAIN, host)},
        name="Frigate RU LPR",
        manufacturer="blue-home",
        model="Frigate RU LPR bridge",
        configuration_url=host,
    )
