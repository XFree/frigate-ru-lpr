"""Image entity for last plate crop (MQTT binary JPEG)."""

from __future__ import annotations

import logging
from datetime import datetime

from homeassistant.components import mqtt
from homeassistant.components.image import ImageEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import (
    CONF_CAMERA,
    CONF_HOST,
    CONF_TOPIC_PREFIX,
    DATA_CONFIG,
    DEFAULT_CAMERA,
    DEFAULT_TOPIC_PREFIX,
    DOMAIN,
    UID_PLATE_IMAGE,
)
from .device import bridge_device_info
from .helpers import mqtt_plate_image_topic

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
    async_add_entities([FrigateRuLprPlateImage(hass, host, camera, topic_prefix)])


class FrigateRuLprPlateImage(ImageEntity):
    _attr_has_entity_name = True
    _attr_name = "Plate crop"
    _attr_unique_id = UID_PLATE_IMAGE
    _attr_content_type = "image/jpeg"

    def __init__(
        self, hass: HomeAssistant, host: str, camera: str, topic_prefix: str
    ) -> None:
        super().__init__(hass)
        self._camera = camera
        self._topic_prefix = topic_prefix
        self._attr_device_info = bridge_device_info(host)
        self._image: bytes | None = None
        self._cached_image = None
        self._attr_image_last_updated: datetime | None = None

    async def async_image(self) -> bytes | None:
        return self._image

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        topic = mqtt_plate_image_topic(self._camera, self._topic_prefix)

        @callback
        def _message(msg: mqtt.ReceiveMessage) -> None:
            payload = msg.payload
            if isinstance(payload, str):
                payload = payload.encode("latin-1", errors="ignore")
            if not isinstance(payload, (bytes, bytearray)) or not payload:
                return
            self._image = bytes(payload)
            self._cached_image = None
            self._attr_image_last_updated = dt_util.utcnow()
            self.async_write_ha_state()

        self.async_on_remove(
            await mqtt.async_subscribe(self.hass, topic, _message, 0, encoding=None)
        )
