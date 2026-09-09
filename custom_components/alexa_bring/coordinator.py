"""DataUpdateCoordinator for Alexa-Bring! Sync."""
from __future__ import annotations

import logging
from datetime import datetime, timezone, timedelta
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import DOMAIN, normalize_bring_icon_id
from .bring_api import BringAPI
from .nlu_parser import NLUParsingEngine

_LOGGER = logging.getLogger(__name__)

class BringDataUpdateCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Class to manage fetching Bring! data."""

    def __init__(self, hass: HomeAssistant, api: BringAPI, nlu_engine: NLUParsingEngine) -> None:
        """Initialize."""
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(minutes=2),
        )
        self.api = api
        self.nlu_engine = nlu_engine
        self.last_synced: str | None = None
        self.last_action: str = "initialized"
        self.last_spoken_text: str = ""

    async def _async_update_data(self) -> dict[str, Any]:
        """Fetch data from API and apply beautification."""
        try:
            catalog = await self.api.get_catalog()
            raw_items = await self.api.get_active_items()
            details_map = await self.api.get_item_details_map()
            catalog_sections = await self.api.get_catalog_sections()
            display_names = await self.api.get_display_names()
            native_catalog = await self.api.get_native_catalog()

            # Auto-assign icons & categories to custom items missing or having outdated details.
            # Also purge obsolete custom details from native catalog items (which makes Bring! treat them as "eigene Artikel").
            for item in raw_items:
                item_name = item.get('name') or item.get('itemId') or ''
                if not item_name:
                    continue

                low_name = item_name.strip().lower()
                icon, section = self.nlu_engine.resolve_icon_and_section(item_name, catalog_sections)
                if not icon or not section:
                    continue

                norm_icon = normalize_bring_icon_id(icon)
                is_native = low_name in native_catalog

                existing_det = details_map.get(low_name)
                if is_native:
                    if existing_det and existing_det.get('uuid'):
                        _LOGGER.info("Purging obsolete custom detail for native catalog item '%s'", item_name)
                        await self.api.delete_item_detail(existing_det['uuid'])
                        details_map.pop(low_name, None)
                else:
                    needs_save = False
                    if not existing_det:
                        needs_save = True
                    else:
                        existing_icon = (existing_det.get('userIconItemId') or '').strip()
                        existing_sec = (existing_det.get('userSectionId') or '').strip()
                        if existing_icon.lower() != norm_icon.lower() or existing_sec != section:
                            needs_save = True

                    if needs_save:
                        _LOGGER.info("Auto-assigning Bring! detail to '%s': icon='%s', section='%s'", item_name, norm_icon, section)
                        await self.api.save_item_detail(item_name, norm_icon, section)
                        details_map[low_name] = self.api.details_cache.get(low_name, {})

            formatted_items: list[str] = []
            for item in raw_items:
                name = item.get('name') or item.get('itemId')
                if name and name.lower() in display_names:
                    name = display_names[name.lower()]
                spec = item.get('specification') or ''
                full = f"{name} ({spec})".strip() if spec else name.strip()
                formatted_items.append(full)

            self.last_synced = datetime.now(timezone.utc).isoformat()

            return {
                "items": formatted_items,
                "count": len(formatted_items),
                "catalog": catalog,
                "last_synced": self.last_synced,
                "last_action": self.last_action,
                "last_spoken_text": self.last_spoken_text,
            }
        except Exception as err:
            raise UpdateFailed(f"Error communicating with API: {err}") from err
