"""Unit tests for 2-way reconciler planning, BringAPI cache TTL/401 retry, and setup retries."""
import asyncio
import json
import os
import time
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.exceptions import ConfigEntryNotReady

from custom_components.alexa_bring import async_setup_entry, compute_reconcile_plan
from custom_components.alexa_bring.bring_api import BringAPI, CATALOG_CACHE_TTL_SECONDS


class FakeResponse:
    """Minimal async context manager response for mocked aiohttp sessions."""

    def __init__(self, status: int, payload=None):
        self.status = status
        self._payload = payload

    async def json(self):
        return self._payload

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False


def test_reconcile_initial_sync_keeps_bring_authoritative():
    plan = compute_reconcile_plan(
        amazon_summaries=["Brötchen", "Veraltetes Item"],
        bring_names=["Brötchen", "Milch"],
        prev_amazon_summaries=[],
        prev_bring_names=[],
        initialized=False,
    )
    assert plan["import_to_bring"] == []
    assert plan["remove_from_amazon"] == ["Veraltetes Item"]
    assert plan["add_to_amazon"] == ["Milch"]


def test_reconcile_imports_brand_new_amazon_item():
    plan = compute_reconcile_plan(
        amazon_summaries=["Brötchen", "Flaschenbürste", "Testbirne"],
        bring_names=["Brötchen", "Flaschenbürste"],
        prev_amazon_summaries=["Brötchen", "Flaschenbürste"],
        prev_bring_names=["Brötchen", "Flaschenbürste"],
        initialized=True,
    )
    assert plan["import_to_bring"] == ["Testbirne"]
    assert plan["remove_from_amazon"] == []
    assert plan["add_to_amazon"] == []


def test_reconcile_removes_amazon_item_checked_off_in_bring():
    plan = compute_reconcile_plan(
        amazon_summaries=["Brötchen", "Testbirne"],
        bring_names=["Brötchen"],
        prev_amazon_summaries=["Brötchen", "Testbirne"],
        prev_bring_names=["Brötchen", "Testbirne"],
        initialized=True,
    )
    assert plan["import_to_bring"] == []
    assert plan["remove_from_amazon"] == ["Testbirne"]
    assert plan["add_to_amazon"] == []


def test_reconcile_compound_matching_is_noop():
    plan = compute_reconcile_plan(
        amazon_summaries=["2 Liter Milch", "brötchen"],
        bring_names=["Milch (2 Liter)", "Brötchen"],
        prev_amazon_summaries=["2 Liter Milch", "brötchen"],
        prev_bring_names=["Milch (2 Liter)", "Brötchen"],
        initialized=True,
    )
    assert plan == {
        "import_to_bring": [],
        "remove_from_amazon": [],
        "add_to_amazon": [],
    }


def test_reconcile_mixed_bidirectional_cycle():
    plan = compute_reconcile_plan(
        amazon_summaries=["Brötchen", "Käse", "Eier"],
        bring_names=["Brötchen", "Hafermilch"],
        prev_amazon_summaries=["Brötchen", "Käse"],
        prev_bring_names=["Brötchen", "Käse"],
        initialized=True,
    )
    assert plan["import_to_bring"] == ["Eier"]
    assert plan["remove_from_amazon"] == ["Käse"]
    assert plan["add_to_amazon"] == ["Hafermilch"]


def test_catalog_cache_fresh_vs_stale_refresh_and_offline_fallback(tmp_path):
    async def _run():
        session = MagicMock()
        api = BringAPI(session, "user@example.com", "secret", "Einkaufsliste", str(tmp_path))
        api.list_uuid = "list-1"
        api.auth_data = {"access_token": "tok", "uuid": "u1", "publicUuid": "p1"}

        # 1. Fresh cache skips network requests completely
        with open(api._catalog_file, "w", encoding="utf-8") as f:
            json.dump(["Apfel", "Brot"], f)
        session.get.side_effect = AssertionError("Should not call HTTP when disk cache is fresh")
        fresh_result = await api.get_catalog()
        assert fresh_result == ["Apfel", "Brot"]

        # 2. Stale cache (> TTL) triggers refresh; offline failure falls back to stale cache
        api.catalog_cache = []
        api._catalog_loaded_at = None
        stale_ts = time.time() - (CATALOG_CACHE_TTL_SECONDS + 120)
        os.utime(api._catalog_file, (stale_ts, stale_ts))

        with open(api._catalog_sections_file, "w", encoding="utf-8") as f:
            json.dump({"apfel": ["Apfel", "Früchte & Gemüse"]}, f)
        os.utime(api._catalog_sections_file, (stale_ts, stale_ts))

        def _failing_get(*args, **kwargs):
            return FakeResponse(503, None)

        session.get.side_effect = _failing_get
        fallback_sections = await api.get_catalog_sections()
        assert fallback_sections == {"apfel": ["Apfel", "Früchte & Gemüse"]}

        fallback_catalog = await api.get_catalog()
        assert fallback_catalog == ["Apfel", "Brot"]

        # 3. Stale cache refreshes cleanly when network succeeds
        api.catalog_cache = []
        api._catalog_loaded_at = None
        api.catalog_sections = {}
        api._catalog_sections_loaded_at = None

        def _ok_get(url, *args, **kwargs):
            if "locale/catalog" in url:
                return FakeResponse(
                    200,
                    {
                        "catalog": {
                            "sections": [
                                {
                                    "sectionId": "Früchte & Gemüse",
                                    "items": [{"itemId": "Birne", "name": "Birne"}],
                                }
                            ]
                        }
                    },
                )
            return FakeResponse(200, [{"itemId": "Haferdrink"}])

        session.get.side_effect = _ok_get
        refreshed = await api.get_catalog()
        assert "Birne" in refreshed
        assert "Haferdrink" in refreshed

    asyncio.run(_run())


def test_get_item_details_map_retries_on_401(tmp_path):
    async def _run():
        session = MagicMock()
        api = BringAPI(session, "user@example.com", "secret", "Einkaufsliste", str(tmp_path))
        api.list_uuid = "list-1"
        api.auth_data = {"access_token": "expired", "uuid": "u1", "publicUuid": "p1"}

        with open(api._cache_file, "w", encoding="utf-8") as f:
            json.dump({"access_token": "expired"}, f)

        calls = {"count": 0}

        def _get_details(*args, **kwargs):
            calls["count"] += 1
            if calls["count"] == 1:
                return FakeResponse(401, None)
            return FakeResponse(200, [{"itemId": "Hafermilch", "uuid": "det-1", "userIconItemId": "Milch"}])

        session.get.side_effect = _get_details
        api.authenticate = AsyncMock(return_value=True)

        det_map = await api.get_item_details_map()
        assert calls["count"] == 2
        api.authenticate.assert_awaited_once()
        assert not os.path.exists(api._cache_file)
        assert det_map["hafermilch"]["uuid"] == "det-1"

    asyncio.run(_run())


def test_setup_entry_raises_config_entry_not_ready_on_auth_failure(tmp_path):
    async def _run():
        hass = MagicMock()
        hass.config.path.return_value = str(tmp_path)
        entry = MagicMock()
        entry.data = {
            "email": "user@example.com",
            "password": "secret",
            "list_name": "Einkaufsliste",
        }

        with (
            patch("custom_components.alexa_bring.async_get_clientsession", return_value=MagicMock()),
            patch("custom_components.alexa_bring.BringAPI.authenticate", new=AsyncMock(return_value=False)),
        ):
            with pytest.raises(ConfigEntryNotReady):
                await async_setup_entry(hass, entry)

    asyncio.run(_run())
