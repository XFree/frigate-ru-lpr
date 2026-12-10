"""Sensors for Frigate RU LPR."""

from __future__ import annotations

import json
import logging
from typing import Any

from homeassistant.components import mqtt
from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import (
    ATTR_BACKEND,
    ATTR_COUNT,
    ATTR_INPUT_MODE,
    ATTR_ITEMS,
    ATTR_OK,
    ATTR_VEHICLES,
    CONF_CAMERA,
    CONF_HOST,
    CONF_TOPIC_PREFIX,
    DATA_CONFIG,
    DATA_COORDINATOR,
    DEFAULT_CAMERA,
    DEFAULT_TOPIC_PREFIX,
    DOMAIN,
    EVENT_PLATE_DETECTED,
    UID_HEALTH,
    UID_KNOWN,
    UID_PLATE,
    UID_RECENT,
)
from .coordinator import FrigateRuLprCoordinator
from .device import bridge_device_info
from .helpers import mqtt_plate_state_topic

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    conf = hass.data[DOMAIN][DATA_CONFIG]
    host = conf[CONF_HOST]
    camera = conf.get(CONF_CAMERA, DEFAULT_CAMERA)
    topic_prefix = conf.get(CONF_TOPIC_PREFIX, DEFAULT_TOPIC_PREFIX)
    coordinator: FrigateRuLprCoordinator = hass.data[DOMAIN][DATA_COORDINATOR]
    async_add_entities(
        [
            FrigateRuLprHealthSensor(coordinator, host),
            FrigateRuLprRecentSensor(coordinator, host),
            FrigateRuLprKnownPlatesSensor(coordinator, host),
            FrigateRuLprPlateSensor(host, camera, topic_prefix),
        ]
    )


class FrigateRuLprHealthSensor(
    CoordinatorEntity[FrigateRuLprCoordinator], SensorEntity
):
    _attr_has_entity_name = True
    _attr_name = "Health"
    _attr_icon = "mdi:heart-pulse"
    _attr_unique_id = UID_HEALTH

    def __init__(self, coordinator: FrigateRuLprCoordinator, host: str) -> None:
        super().__init__(coordinator)
        self._attr_device_info = bridge_device_info(host)

    @property
    def native_value(self) -> str | None:
        health = (self.coordinator.data or {}).get("health") or {}
        if health.get(ATTR_OK):
            return str(health.get(ATTR_BACKEND) or "unknown")
        return "error"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        health = (self.coordinator.data or {}).get("health") or {}
        return {
            ATTR_OK: health.get(ATTR_OK),
            ATTR_BACKEND: health.get(ATTR_BACKEND),
            ATTR_INPUT_MODE: health.get(ATTR_INPUT_MODE),
        }


class FrigateRuLprRecentSensor(
    CoordinatorEntity[FrigateRuLprCoordinator], SensorEntity
):
    _attr_has_entity_name = True
    _attr_name = "Recent list"
    _attr_icon = "mdi:format-list-numbered"
    _attr_unique_id = UID_RECENT

    def __init__(self, coordinator: FrigateRuLprCoordinator, host: str) -> None:
        super().__init__(coordinator)
        self._attr_device_info = bridge_device_info(host)

    @property
    def native_value(self) -> int:
        items = ((self.coordinator.data or {}).get("recent") or {}).get(ATTR_ITEMS) or []
        return len(items) if isinstance(items, list) else 0

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        recent = (self.coordinator.data or {}).get("recent") or {}
        items = recent.get(ATTR_ITEMS) or []
        return {ATTR_ITEMS: items if isinstance(items, list) else []}


class FrigateRuLprKnownPlatesSensor(
    CoordinatorEntity[FrigateRuLprCoordinator], SensorEntity
):
    """Known vehicles directory from NVR /v1/known_plates."""

    _attr_has_entity_name = True
    _attr_name = "Known plates"
    _attr_icon = "mdi:card-account-details"
    _attr_unique_id = UID_KNOWN

    def __init__(self, coordinator: FrigateRuLprCoordinator, host: str) -> None:
        super().__init__(coordinator)
        self._attr_device_info = bridge_device_info(host)

    @property
    def native_value(self) -> int:
        known = (self.coordinator.data or {}).get("known") or {}
        return int(known.get(ATTR_COUNT) or 0)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        known = (self.coordinator.data or {}).get("known") or {}
        vehicles = known.get(ATTR_VEHICLES) or {}
        items = known.get(ATTR_ITEMS) or []
        return {
            ATTR_VEHICLES: vehicles if isinstance(vehicles, dict) else {},
            ATTR_ITEMS: items if isinstance(items, list) else [],
            ATTR_COUNT: int(known.get(ATTR_COUNT) or 0),
            "path": known.get("path"),
        }


class FrigateRuLprPlateSensor(SensorEntity):
    """Last plate from MQTT state topic (retain)."""

    _attr_has_entity_name = True
    _attr_name = "Plate"
    _attr_icon = "mdi:car-search"
    _attr_unique_id = UID_PLATE

    def __init__(self, host: str, camera: str, topic_prefix: str) -> None:
        self._host = host
        self._camera = camera
        self._topic_prefix = topic_prefix
        self._attr_device_info = bridge_device_info(host)
        self._attr_native_value: str | None = None
        self._attrs: dict[str, Any] = {}
        self._last_event_id: str | None = None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return self._attrs

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        topic = mqtt_plate_state_topic(self._camera, self._topic_prefix)

        @callback
        def _message(msg: mqtt.ReceiveMessage) -> None:
            payload = msg.payload
            if isinstance(payload, bytes):
                payload = payload.decode("utf-8", errors="replace")
            try:
                data = json.loads(payload) if payload else {}
            except json.JSONDecodeError:
                _LOGGER.debug("bad plate JSON: %s", payload[:80])
                return
            if not isinstance(data, dict):
                return
            plate = data.get("plate")
            plate_str = str(plate) if plate is not None else ""
            event_id = data.get("event_id")
            event_id_str = str(event_id) if event_id is not None else ""
            camera = data.get("camera") or self._camera
            self._attr_native_value = (
                plate_str if plate is not None else "unknown"
            )
            self._attrs = {
                "confidence": data.get("confidence"),
                "ocr_confidence": data.get("ocr_confidence"),
                "votes": data.get("votes"),
                "valid_ru": data.get("valid_ru"),
                "recognized": data.get("recognized"),
                "status": data.get("status"),
                "plate_type": data.get("plate_type"),
                "primary_reason": data.get("primary_reason"),
                "plates": data.get("plates"),
                "event_id": event_id,
                "backend": data.get("backend"),
                "ts": data.get("ts"),
                "camera": camera,
                "name": data.get("name"),
                "alias": data.get("alias"),
                "known_id": data.get("known_id"),
                "label": data.get("label"),
            }
            self.async_write_ha_state()

            is_retain = bool(getattr(msg, "retain", False))
            if (
                not is_retain
                and data.get("recognized")
                and plate_str
                and event_id_str
                and event_id_str != self._last_event_id
            ):
                self._last_event_id = event_id_str
                self.hass.bus.async_fire(
                    EVENT_PLATE_DETECTED,
                    {
                        "plate": plate_str,
                        "camera": camera,
                        "event_id": event_id_str,
                        "confidence": data.get("confidence"),
                        "ocr_confidence": data.get("ocr_confidence"),
                        "votes": data.get("votes"),
                        "valid_ru": data.get("valid_ru"),
                        "label": data.get("label"),
                        "alias": data.get("alias"),
                        "name": data.get("name"),
                        "known_id": data.get("known_id"),
                        "ts": data.get("ts"),
                    },
                )
            elif event_id_str:
                self._last_event_id = event_id_str

        self.async_on_remove(
            await mqtt.async_subscribe(self.hass, topic, _message, 0)
        )
