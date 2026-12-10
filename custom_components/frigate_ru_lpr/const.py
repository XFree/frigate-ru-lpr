"""Constants for the Frigate RU LPR Home Assistant integration."""

from __future__ import annotations

DOMAIN = "frigate_ru_lpr"
VERSION = "1.1.0"

CONF_HOST = "host"
CONF_CROP_PROXY_URL = "crop_proxy_url"
CONF_CAMERA = "camera"
CONF_ANNOUNCE_SCRIPT = "announce_script"
CONF_TOPIC_PREFIX = "topic_prefix"

DEFAULT_HOST = "http://192.168.31.140:9310"
DEFAULT_CAMERA = "camera_street_pole"
DEFAULT_ANNOUNCE_SCRIPT = "script.anpr_announce_cabinet"
DEFAULT_TOPIC_PREFIX = "ru_anpr"

# Home Assistant bus event fired when a valid/recognized plate arrives
EVENT_PLATE_DETECTED = "frigate_ru_lpr_plate_detected"

# Bundled Lovelace card asset
FRONTEND_SCRIPT_NAME = "frigate-ru-lpr-feed.js"
FRONTEND_SCRIPT_URL = f"/api/frigate_ru_lpr/frontend/{FRONTEND_SCRIPT_NAME}"

# hass.data[DOMAIN] keys
DATA_CONFIG = "config"
DATA_VIEWS_REGISTERED = "views_registered"
DATA_FRONTEND_REGISTERED = "frontend_registered"
DATA_WS_REGISTERED = "ws_registered"
DATA_COORDINATOR = "coordinator"

# Entity unique_ids
UID_BRIDGE = "frigate_ru_lpr_bridge_online"
UID_HEALTH = "frigate_ru_lpr_health"
UID_RECENT = "frigate_ru_lpr_recent_list_v1"
UID_KNOWN = "frigate_ru_lpr_known_plates"
UID_PLATE = "frigate_ru_lpr_plate"
UID_PLATE_IMAGE = "frigate_ru_lpr_plate_crop"

ATTR_OK = "ok"
ATTR_BACKEND = "backend"
ATTR_INPUT_MODE = "input_mode"
ATTR_ITEMS = "items"
ATTR_VEHICLES = "vehicles"
ATTR_COUNT = "count"
