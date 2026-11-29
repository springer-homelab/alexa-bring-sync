"""Bring! API Client (Async) for Home Assistant."""
from __future__ import annotations

import logging
import json
import os
import time
import asyncio
import uuid
import aiohttp
from typing import Any

from .const import API_BASE, API_KEY, CLIENT, APPLICATION, COUNTRY

_LOGGER = logging.getLogger(__name__)
CATALOG_CACHE_TTL_SECONDS = 7 * 24 * 3600

class BringAPI:
    """Async Bring! API Client."""

    def __init__(self, session: aiohttp.ClientSession, email: str, password: str, list_name: str, cache_dir: str) -> None:
        self.session = session
        self.email = email
        self.password = password
        self.list_name = list_name
        self.cache_dir = cache_dir
        
        self.auth_data: dict[str, Any] = {}
        self.list_uuid: str | None = None
        self.catalog_cache: list[str] = []
        self.details_cache: dict[str, dict[str, Any]] = {}
        self.catalog_sections: dict[str, tuple[str, str]] = {}
        self.display_names: dict[str, str] = {}
        self.native_catalog: set[str] = set()
        self._catalog_loaded_at: float | None = None
        self._catalog_sections_loaded_at: float | None = None
        
        self._cache_file = os.path.join(self.cache_dir, "bring_auth_cache.json")
        self._catalog_file = os.path.join(self.cache_dir, "bring_catalog_cache.json")
        self._catalog_sections_file = os.path.join(self.cache_dir, "bring_catalog_sections_cache.json")
        self._display_names_file = os.path.join(self.cache_dir, "bring_display_names_cache.json")
        self._native_catalog_file = os.path.join(self.cache_dir, "bring_native_catalog_cache.json")

    def _is_cache_fresh(self, path: str, ttl: int = CATALOG_CACHE_TTL_SECONDS) -> bool:
        """Return True if cache file exists and its mtime is within ttl seconds."""
        try:
            if not os.path.exists(path):
                return False
            return (time.time() - os.path.getmtime(path)) < ttl
        except OSError:
            return False

    def _load_disk_cache(self, path: str, ttl: int = CATALOG_CACHE_TTL_SECONDS) -> tuple[bool, Any]:
        """Load JSON cache from disk and report whether it is within ttl."""
        try:
            if not os.path.exists(path):
                return False, None
            fresh = self._is_cache_fresh(path, ttl)
            with open(path, 'r', encoding='utf-8') as f:
                return fresh, json.load(f)
        except Exception:
            return False, None

    async def _reauthenticate(self) -> bool:
        """Invalidate cached auth token without blocking the event loop and re-authenticate."""
        def _remove_cache() -> None:
            if os.path.exists(self._cache_file):
                os.remove(self._cache_file)
        await asyncio.to_thread(_remove_cache)
        self.auth_data = {}
        return await self.authenticate()


    def _get_headers(self) -> dict[str, str]:
        headers = {
            'X-BRING-API-KEY': API_KEY,
            'X-BRING-CLIENT': CLIENT,
            'X-BRING-APPLICATION': APPLICATION,
            'X-BRING-COUNTRY': COUNTRY,
            'Content-Type': 'application/json'
        }
        if self.auth_data:
            headers['Authorization'] = f"{self.auth_data.get('token_type', 'Bearer')} {self.auth_data.get('access_token')}"
            headers['X-BRING-USER-UUID'] = self.auth_data.get('uuid', '')
            headers['X-BRING-PUBLIC-USER-UUID'] = self.auth_data.get('publicUuid', '')
        return headers

    async def authenticate(self) -> bool:
        """Authenticate with Bring! API."""
        if os.path.exists(self._cache_file):
            try:
                def _load():
                    with open(self._cache_file, 'r', encoding='utf-8') as f:
                        return json.load(f)
                cached = await asyncio.to_thread(_load)
                if cached and cached.get('access_token'):
                    self.auth_data = cached
                    return True
            except Exception:
                pass

        headers = {
            'X-BRING-API-KEY': API_KEY,
            'X-BRING-CLIENT': CLIENT,
            'X-BRING-APPLICATION': APPLICATION,
            'X-BRING-COUNTRY': COUNTRY,
        }
        
        try:
            async with self.session.post(f"{API_BASE}/v2/bringauth", data={'email': self.email, 'password': self.password}, headers=headers) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    self.auth_data = {
                        'access_token': data.get('access_token'),
                        'token_type': data.get('token_type', 'Bearer'),
                        'uuid': data.get('uuid') or data.get('userUuid', ''),
                        'publicUuid': data.get('publicUuid') or data.get('uuid', ''),
                        'bringListUUID': data.get('bringListUUID', '')
                    }
                    def _save():
                        os.makedirs(os.path.dirname(self._cache_file), exist_ok=True)
                        with open(self._cache_file, 'w', encoding='utf-8') as f:
                            json.dump(self.auth_data, f, ensure_ascii=False)
                    await asyncio.to_thread(_save)
                    return True
                else:
                    _LOGGER.error("Bring! Authentication failed: %s", resp.status)
                    return False
        except Exception as e:
            _LOGGER.error("Bring! Authentication error: %s", str(e))
            return False

    async def get_list_uuid(self) -> str:
        """Get the UUID of the target list."""
        if self.list_uuid:
            return self.list_uuid
            
        if self.auth_data.get('bringListUUID') and (not self.list_name or self.list_name.lower() in ['einkaufsliste', 'einkauf']):
            self.list_uuid = self.auth_data['bringListUUID']
            return self.list_uuid

        try:
            url = f"{API_BASE}/bringusers/{self.auth_data['uuid']}/lists"
            async with self.session.get(url, headers=self._get_headers()) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    lists = data.get('lists', [])
                    for lst in lists:
                        if lst.get('name', '').lower() == self.list_name.lower():
                            self.list_uuid = lst.get('listUuid')
                            return self.list_uuid
                    if lists:
                        self.list_uuid = lists[0].get('listUuid')
                        return self.list_uuid
        except Exception as e:
            _LOGGER.error("Error getting list UUID: %s", str(e))
            
        self.list_uuid = self.auth_data.get('bringListUUID')
        return self.list_uuid

    async def get_catalog(self) -> list[str]:
        """Fetch the list catalog (standard master items and custom items) with TTL and stale fallback."""
        if self.catalog_cache and (
            self._catalog_loaded_at is None
            or (time.time() - self._catalog_loaded_at) < CATALOG_CACHE_TTL_SECONDS
        ):
            return self.catalog_cache

        fresh, stale_catalog = await asyncio.to_thread(self._load_disk_cache, self._catalog_file)
        if fresh and stale_catalog:
            self.catalog_cache = stale_catalog
            self._catalog_loaded_at = time.time()
            return self.catalog_cache

        master_items: list[str] = []
        try:
            sections = await self.get_catalog_sections()
            for k, v in sections.items():
                if isinstance(v, (list, tuple)):
                    master_items.append(v[0])
                    master_items.append(k.capitalize())
        except Exception as e:
            _LOGGER.warning("Could not fetch master catalog items: %s", e)

        custom_items: list[str] = []
        details_ok = False
        list_uuid = await self.get_list_uuid()
        if list_uuid:
            try:
                url = f"{API_BASE}/v2/bringlists/{list_uuid}/details"
                async with self.session.get(url, headers=self._get_headers()) as resp:
                    if resp.status == 401:
                        await self._reauthenticate()
                        async with self.session.get(url, headers=self._get_headers()) as resp2:
                            if resp2.status == 200:
                                items = await resp2.json()
                                custom_items = [i.get('itemId') for i in items if i.get('itemId')]
                                details_ok = True
                    elif resp.status == 200:
                        items = await resp.json()
                        custom_items = [i.get('itemId') for i in items if i.get('itemId')]
                        details_ok = True
            except Exception as e:
                _LOGGER.error("Error fetching list details: %s", str(e))

        combined = list(dict.fromkeys(master_items + custom_items))
        if combined and (details_ok or not stale_catalog):
            self.catalog_cache = combined
            self._catalog_loaded_at = time.time()
            def _save():
                os.makedirs(os.path.dirname(self._catalog_file), exist_ok=True)
                with open(self._catalog_file, 'w', encoding='utf-8') as f:
                    json.dump(self.catalog_cache, f, ensure_ascii=False)
            await asyncio.to_thread(_save)
            return self.catalog_cache

        if stale_catalog:
            _LOGGER.warning("Using stale cached Bring! catalog after refresh failure")
            self.catalog_cache = stale_catalog
            self._catalog_loaded_at = time.time()
            return self.catalog_cache

        return combined or master_items or custom_items

    async def get_active_items(self) -> list[dict[str, str]]:
        """Fetch active (purchase) items from the list."""
        list_uuid = await self.get_list_uuid()
        if not list_uuid:
            return []

        url = f"{API_BASE}/v2/bringlists/{list_uuid}"
        try:
            async with self.session.get(url, headers=self._get_headers()) as resp:
                if resp.status == 401:
                    # Token expired, retry
                    await self._reauthenticate()
                    async with self.session.get(url, headers=self._get_headers()) as resp2:
                        if resp2.status == 200:
                            data = await resp2.json()
                        else:
                            return []
                elif resp.status == 200:
                    data = await resp.json()
                else:
                    return []
                    
            raw_purchase = data.get('purchase') or (data.get('items', {}).get('purchase') if isinstance(data.get('items'), dict) else []) or []
            return raw_purchase
        except Exception as e:
            _LOGGER.error("Error fetching active items: %s", str(e))
            return []

    async def execute_batch_changes(self, changes: list[dict[str, Any]]) -> bool:
        """Send batch changes (add/remove) to Bring!."""
        if not changes:
            return True
            
        list_uuid = await self.get_list_uuid()
        if not list_uuid:
            return False

        payload = {"changes": changes, "sender": ""}
        url = f"{API_BASE}/v2/bringlists/{list_uuid}/items"
        
        try:
            async with self.session.put(url, json=payload, headers=self._get_headers()) as resp:
                if resp.status == 401:
                    await self._reauthenticate()
                    async with self.session.put(url, json=payload, headers=self._get_headers()) as resp2:
                        return resp2.status == 200
                return resp.status == 200
        except Exception as e:
            _LOGGER.error("Error executing changes: %s", str(e))
            return False

    async def get_catalog_sections(self) -> dict[str, tuple[str, str]]:
        """Fetch Bring! catalog sections and item mapping with TTL and stale fallback."""
        if self.catalog_sections and (
            self._catalog_sections_loaded_at is None
            or (time.time() - self._catalog_sections_loaded_at) < CATALOG_CACHE_TTL_SECONDS
        ):
            return self.catalog_sections

        def _load_sections_bundle():
            fresh, sections = self._load_disk_cache(self._catalog_sections_file)
            _, disp = self._load_disk_cache(self._display_names_file)
            _, nat = self._load_disk_cache(self._native_catalog_file)
            return fresh, sections, disp, nat

        fresh, stale_sections, stale_disp, stale_nat = await asyncio.to_thread(_load_sections_bundle)
        if fresh and stale_sections:
            self.catalog_sections = stale_sections
            if isinstance(stale_disp, dict):
                self.display_names = stale_disp
            if isinstance(stale_nat, list):
                self.native_catalog = set(stale_nat)
            self._catalog_sections_loaded_at = time.time()
            return self.catalog_sections

        url = "https://web.getbring.com/locale/catalog.de-DE.json"
        try:
            async with self.session.get(url) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    cat = data.get('catalog', {})
                    mapping = {}
                    display_names = {}
                    native_items = set()
                    for s in cat.get('sections', []):
                        s_name = s.get('sectionId') or s.get('name')
                        for item in s.get('items', []):
                            icon_id = item.get('itemId')
                            disp_name = item.get('name')
                            if icon_id and s_name:
                                mapping[icon_id.lower()] = [icon_id, s_name]
                                native_items.add(icon_id.lower())
                            if disp_name and s_name and icon_id:
                                mapping[disp_name.lower()] = [icon_id, s_name]
                                if icon_id.lower() != disp_name.lower():
                                    display_names[icon_id.lower()] = disp_name

                                # Normalized umlauts version (e.g. walnusse -> Baumnüsse)
                                norm = (
                                    disp_name.lower()
                                    .replace('ä', 'ae')
                                    .replace('ö', 'oe')
                                    .replace('ü', 'ue')
                                    .replace('ß', 'ss')
                                )
                                if norm not in mapping:
                                    mapping[norm] = [icon_id, s_name]

                    # Expand catalog with number variants (singular/plural) so both forms resolve to the native catalog item
                    try:
                        from .nlu_parser import NLUParsingEngine
                        engine = NLUParsingEngine()
                        for k, v in list(mapping.items()):
                            for var in engine._generate_number_variants(k):
                                if var not in mapping:
                                    mapping[var] = v
                    except Exception as e:
                        _LOGGER.debug("Could not expand catalog number variants: %s", e)

                    if mapping:
                        self.catalog_sections = mapping
                        self.display_names = display_names
                        self.native_catalog = native_items
                        self._catalog_sections_loaded_at = time.time()
                        def _save():
                            os.makedirs(os.path.dirname(self._catalog_sections_file), exist_ok=True)
                            with open(self._catalog_sections_file, 'w', encoding='utf-8') as f:
                                json.dump(self.catalog_sections, f, ensure_ascii=False)
                            with open(self._display_names_file, 'w', encoding='utf-8') as f:
                                json.dump(self.display_names, f, ensure_ascii=False)
                            with open(self._native_catalog_file, 'w', encoding='utf-8') as f:
                                json.dump(list(self.native_catalog), f, ensure_ascii=False)
                        await asyncio.to_thread(_save)
                        return self.catalog_sections
        except Exception as e:
            _LOGGER.warning("Could not fetch Bring! catalog sections: %s", e)

        if stale_sections:
            _LOGGER.warning("Using stale cached Bring! catalog sections after refresh failure")
            self.catalog_sections = stale_sections
            if isinstance(stale_disp, dict):
                self.display_names = stale_disp
            if isinstance(stale_nat, list):
                self.native_catalog = set(stale_nat)
            self._catalog_sections_loaded_at = time.time()

        return self.catalog_sections

    async def get_native_catalog(self) -> set[str]:
        """Fetch exact native catalog item IDs and names (lowercase) recognized natively by Bring! client."""
        if self.native_catalog:
            return self.native_catalog

        if not self.catalog_sections:
            await self.get_catalog_sections()

        if not self.native_catalog and self.catalog_sections:
            # Fallback reconstruction: exact native entries where key matches raw itemId
            for k, v in self.catalog_sections.items():
                if isinstance(v, (list, tuple)) and len(v) >= 1:
                    raw_id = v[0].lower()
                    if k == raw_id:
                        self.native_catalog.add(k)

        return self.native_catalog


    async def get_display_names(self) -> dict[str, str]:
        """Fetch mapping of catalog itemId (lowercase) -> localized display name."""
        if not self.display_names:
            await self.get_catalog_sections()
        return self.display_names


    async def get_item_details_map(self) -> dict[str, dict[str, Any]]:
        """Fetch custom item details (icons, sections) for the list."""
        list_uuid = await self.get_list_uuid()
        if not list_uuid:
            return {}

        url = f"{API_BASE}/v2/bringlists/{list_uuid}/details"
        try:
            details = None
            async with self.session.get(url, headers=self._get_headers()) as resp:
                if resp.status == 401:
                    await self._reauthenticate()
                    async with self.session.get(url, headers=self._get_headers()) as resp2:
                        if resp2.status == 200:
                            details = await resp2.json()
                elif resp.status == 200:
                    details = await resp.json()

            if details is not None:
                det_map = {}
                for d in details:
                    item_id = d.get('itemId')
                    if item_id:
                        det_map[item_id.lower()] = d
                        det_map[item_id] = d
                self.details_cache = det_map
                return self.details_cache
        except Exception as e:
            _LOGGER.error("Error fetching item details: %s", str(e))
        return self.details_cache

    async def save_item_detail(self, item_id: str, icon_item_id: str, section_id: str) -> bool:
        """Assign icon and section/category to an item via Bring! detail API."""
        list_uuid = await self.get_list_uuid()
        if not list_uuid or not item_id or not icon_item_id:
            return False

        existing_det = self.details_cache.get(item_id.lower())
        detail_uuid = (
            existing_det.get('uuid')
            if existing_det and isinstance(existing_det, dict)
            else None
        )

        # If not in cache, fetch fresh details from server before attempting POST
        if not detail_uuid:
            fresh_map = await self.get_item_details_map()
            existing_det = fresh_map.get(item_id.lower())
            detail_uuid = (
                existing_det.get('uuid')
                if existing_det and isinstance(existing_det, dict)
                else None
            )

        # If still no detail UUID exists, create one via POST
        if not detail_uuid:
            url = f"{API_BASE}/v2/bringlistitemdetails/"
            b_id = f"----bring-{uuid.uuid4()}"
            payload = {
                'listUuid': list_uuid,
                'itemId': item_id,
                'userIconItemId': icon_item_id,
                'userSectionId': section_id or '',
                'assignedTo': ''
            }

            chunks = []
            for k, v in payload.items():
                chunks.append(
                    f'--{b_id}\r\n'
                    f'Content-Disposition: form-data; name="{k}"\r\n'
                    f'Content-Type: text/plain; charset=UTF-8\r\n\r\n'
                    f'{v}\r\n'.encode('utf-8')
                )
            chunks.append(f'--{b_id}--\r\n'.encode('utf-8'))
            body_bytes = b"".join(chunks)

            headers = self._get_headers()
            headers['Content-Type'] = f'multipart/form-data; boundary={b_id}'

            try:
                async with self.session.post(url, data=body_bytes, headers=headers) as resp:
                    if resp.status in (200, 201):
                        resp_data = await resp.json()
                        detail_uuid = resp_data.get('uuid')
                    else:
                        _LOGGER.error("Failed to create detail for '%s', status: %s", item_id, resp.status)
                        return False
            except Exception as e:
                _LOGGER.error("Error creating detail for '%s': %s", item_id, str(e))
                return False

        # Bring! backend requires PUT /usericon to reliably apply userIconItemId
        if detail_uuid:
            try:
                if icon_item_id:
                    h_icon = self._get_headers()
                    h_icon['Content-Type'] = 'application/x-www-form-urlencoded'
                    body_icon = {'userIconItemId': icon_item_id}
                    url_icon = f"{API_BASE}/v2/bringlistitemdetails/{detail_uuid}/usericon"
                    async with self.session.put(url_icon, data=body_icon, headers=h_icon) as r_icon:
                        _LOGGER.debug("PUT usericon for '%s' -> %s, status: %s", item_id, icon_item_id, r_icon.status)

                if section_id:
                    h_sec = self._get_headers()
                    h_sec['Content-Type'] = 'application/x-www-form-urlencoded'
                    body_sec = {'userSectionId': section_id}
                    url_sec = f"{API_BASE}/v2/bringlistitemdetails/{detail_uuid}/usersection"
                    async with self.session.put(url_sec, data=body_sec, headers=h_sec) as r_sec:
                        _LOGGER.debug("PUT usersection for '%s' -> %s, status: %s", item_id, section_id, r_sec.status)

                self.details_cache[item_id.lower()] = {
                    'uuid': detail_uuid,
                    'itemId': item_id,
                    'userIconItemId': icon_item_id,
                    'userSectionId': section_id
                }
                self.details_cache[item_id] = self.details_cache[item_id.lower()]
                _LOGGER.info("Successfully assigned detail for '%s': icon='%s', section='%s'", item_id, icon_item_id, section_id)
                return True
            except Exception as e:
                _LOGGER.error("Error updating icon/section for '%s': %s", item_id, str(e))
                return False

        return False

    async def delete_item_detail(self, detail_uuid: str) -> bool:
        """Delete a custom item detail from Bring! by its UUID."""
        if not detail_uuid:
            return False
        url = f"{API_BASE}/v2/bringlistitemdetails/{detail_uuid}"
        h = self._get_headers()
        headers = {k: v for k, v in h.items() if k != 'Content-Type'}
        try:
            async with self.session.delete(url, headers=headers) as resp:
                return resp.status in (200, 204)
        except Exception as e:
            _LOGGER.error("Error deleting detail %s: %s", detail_uuid, str(e))
            return False


