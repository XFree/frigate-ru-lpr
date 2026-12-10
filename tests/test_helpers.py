"""Unit tests for frigate_ru_lpr helpers (no live Home Assistant required)."""

from __future__ import annotations

import importlib.util
import sys
import types
from pathlib import Path

PKG_DIR = (
    Path(__file__).resolve().parent.parent
    / "custom_components"
    / "frigate_ru_lpr"
)


def _load_submodule(name: str):
    pkg_name = "frigate_ru_lpr_pkg"
    if pkg_name not in sys.modules:
        pkg = types.ModuleType(pkg_name)
        pkg.__path__ = [str(PKG_DIR)]  # type: ignore[attr-defined]
        sys.modules[pkg_name] = pkg
    full = f"{pkg_name}.{name}"
    if full in sys.modules:
        return sys.modules[full]
    spec = importlib.util.spec_from_file_location(full, PKG_DIR / f"{name}.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[full] = mod
    spec.loader.exec_module(mod)
    return mod


const = _load_submodule("const")
helpers = _load_submodule("helpers")


def test_normalize_host() -> None:
    assert helpers.normalize_host("") == const.DEFAULT_HOST
    assert helpers.normalize_host("192.168.31.140:9310/") == "http://192.168.31.140:9310"
    assert (
        helpers.normalize_host("http://192.168.31.140:9310/v1/health")
        == "http://192.168.31.140:9310"
    )


def test_urls_and_entry_host() -> None:
    host = "http://192.168.31.140:9310"
    assert helpers.crop_proxy_url(host) == f"{host}/v1/crop"
    assert helpers.health_url(host) == f"{host}/v1/health"
    assert helpers.recent_url(host, limit=25) == f"{host}/v1/recent?limit=25"
    assert helpers.events_url(host) == f"{host}/v1/events"
    ev_u = helpers.events_url(host, {"page": 2, "page_size": 12, "only_recognized": 1, "q": ""})
    assert ev_u.startswith(f"{host}/v1/events?") and "page=2" in ev_u and "q=" not in ev_u
    assert helpers.known_plates_url(host) == f"{host}/v1/known_plates"
    assert helpers.known_plates_upsert_url(host) == f"{host}/v1/known_plates/upsert"
    assert (
        helpers.known_plates_delete_url(host, "id with space")
        == f"{host}/v1/known_plates/id%20with%20space"
    )
    assert helpers.host_from_crop_proxy_url(f"{host}/v1/crop") == host
    assert helpers.entry_host({"crop_proxy_url": f"{host}/v1/crop"}) == host
    assert helpers.entry_host({"host": "192.168.31.140:9310"}) == host


def test_mqtt_topics() -> None:
    assert helpers.mqtt_bridge_status_topic() == "ru_anpr/bridge/status"
    assert helpers.mqtt_bridge_status_topic("/custom_lpr/") == "custom_lpr/bridge/status"
    assert (
        helpers.mqtt_plate_state_topic("camera_street_pole")
        == "ru_anpr/camera_street_pole/state"
    )
    assert (
        helpers.mqtt_plate_image_topic("camera_street_pole")
        == "ru_anpr/camera_street_pole/plate_image"
    )
    assert (
        helpers.mqtt_plate_state_topic("cam2", "custom_lpr/")
        == "custom_lpr/cam2/state"
    )
    assert (
        helpers.mqtt_plate_image_topic("cam2", "/custom_lpr")
        == "custom_lpr/cam2/plate_image"
    )
