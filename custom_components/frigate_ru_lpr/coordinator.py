"""Poll Frigate RU LPR bridge HTTP health, recent list, and known plates."""

from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any

import aiohttp
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import DOMAIN
from .helpers import health_url, known_plates_url, recent_url

_LOGGER = logging.getLogger(__name__)


class FrigateRuLprCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Fetch /v1/health, /v1/recent, /v1/known_plates."""

    def __init__(self, hass: HomeAssistant, host: str) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(seconds=45),
        )
        self.host = host

    async def _async_update_data(self) -> dict[str, Any]:
        session = async_get_clientsession(self.hass)
        out: dict[str, Any] = {
            "health": {},
            "recent": {"items": []},
            "known": {"vehicles": {}, "count": 0, "items": []},
        }
        try:
            async with session.get(
                health_url(self.host), timeout=aiohttp.ClientTimeout(total=10)
            ) as resp:
                if resp.status != 200:
                    raise UpdateFailed(f"health HTTP {resp.status}")
                out["health"] = await resp.json(content_type=None)
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            raise UpdateFailed(f"health: {err}") from err

        try:
            async with session.get(
                recent_url(self.host), timeout=aiohttp.ClientTimeout(total=20)
            ) as resp:
                if resp.status == 200:
                    out["recent"] = await resp.json(content_type=None)
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            _LOGGER.debug("recent poll failed: %s", err)

        try:
            async with session.get(
                known_plates_url(self.host), timeout=aiohttp.ClientTimeout(total=15)
            ) as resp:
                if resp.status == 200:
                    raw = await resp.json(content_type=None)
                    if isinstance(raw, dict):
                        vehicles = raw.get("vehicles") or {}
                        if not isinstance(vehicles, dict):
                            vehicles = {}
                        items: list[dict[str, Any]] = []
                        for vid, entry in vehicles.items():
                            if not isinstance(entry, dict):
                                continue
                            plates = entry.get("plates") or []
                            if isinstance(plates, str):
                                plates = [plates]
                            items.append(
                                {
                                    "id": str(vid),
                                    "name": entry.get("name"),
                                    "alias": entry.get("alias"),
                                    "plates": list(plates),
                                }
                            )
                        items.sort(key=lambda row: str(row["id"]).lower())
                        out["known"] = {
                            "vehicles": vehicles,
                            "count": int(raw.get("count") or len(items)),
                            "items": items,
                            "path": raw.get("path"),
                        }
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            _LOGGER.debug("known_plates poll failed: %s", err)
        return out
