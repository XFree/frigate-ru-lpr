"""Binary sensors for Frigate RU LPR."""

from __future__ import annotations

import logging

from homeassistant.components import mqtt
from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import (
    CONF_HOST,
    CONF_TOPIC_PREFIX,
    DATA_CONFIG,
    DEFAULT_TOPIC_PREFIX,
    DOMAIN,
    UID_BRIDGE,
)
from .device import bridge_device_info
from .helpers import mqtt_bridge_status_topic

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    conf = hass.data[DOMAIN][DATA_CONFIG]
    host = conf[CONF_HOST]
    topic_prefix = conf.get(CONF_TOPIC_PREFIX, DEFAULT_TOPIC_PREFIX)
    async_add_entities([FrigateRuLprBridgeSensor(host, topic_prefix)])


class FrigateRuLprBridgeSensor(BinarySensorEntity):
    """MQTT bridge online/offline (retain)."""

    _attr_has_entity_name = True
    _attr_name = "Bridge"
    _attr_translation_key = "bridge"
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_unique_id = UID_BRIDGE

    def __init__(self, host: str, topic_prefix: str) -> None:
        self._host = host
        self._topic_prefix = topic_prefix
        self._attr_device_info = bridge_device_info(host)
        self._attr_is_on = None

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        topic = mqtt_bridge_status_topic(self._topic_prefix)

        @callback
        def _message(msg: mqtt.ReceiveMessage) -> None:
            payload = msg.payload
            if isinstance(payload, bytes):
                payload = payload.decode("utf-8", errors="replace")
            self._attr_is_on = str(payload).strip().lower() == "online"
            self.async_write_ha_state()

        self.async_on_remove(
            await mqtt.async_subscribe(self.hass, topic, _message, 0)
        )
