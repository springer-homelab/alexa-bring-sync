"""The Alexa-Bring! Sync integration."""
from __future__ import annotations

import asyncio
import logging
import time
import voluptuous as vol

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD, Platform, EVENT_STATE_CHANGED
from homeassistant.core import HomeAssistant, ServiceCall, Event
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers.aiohttp_client import async_get_clientsession
import homeassistant.helpers.config_validation as cv
from homeassistant.helpers.event import async_track_state_change_event

from .const import DOMAIN, CONF_LIST_NAME, SERVICE_SYNC_TEXT, ATTR_SPOKEN_TEXT, CONF_MEDIA_PLAYERS, CONF_TODO_LIST, normalize_bring_icon_id
from .bring_api import BringAPI
from .nlu_parser import NLUParsingEngine, detect_operation, is_voice_question, has_shopping_intent, is_item_match
from .coordinator import BringDataUpdateCoordinator

_LOGGER = logging.getLogger(__name__)
PLATFORMS = [Platform.SENSOR]
TODO_RECONCILE_DEBOUNCE_SECONDS = 3.0

SERVICE_SYNC_SCHEMA = vol.Schema({
    vol.Required(ATTR_SPOKEN_TEXT): cv.string,
})


def compute_reconcile_plan(
    amazon_summaries: list[str],
    bring_names: list[str],
    prev_amazon_summaries: list[str],
    prev_bring_names: list[str],
    initialized: bool,
) -> dict[str, list[str]]:
    """Compute bidirectional sync actions between Amazon Todo and Bring!."""
    unmatched_amazon: list[str] = []
    remaining_bring = list(bring_names)

    for summary in amazon_summaries:
        matched_bring = next(
            (b_item for b_item in remaining_bring if is_item_match(summary, b_item)),
            None,
        )
        if matched_bring is not None:
            remaining_bring.remove(matched_bring)
        else:
            unmatched_amazon.append(summary)

    import_to_bring: list[str] = []
    remove_from_amazon: list[str] = []
    add_to_amazon = remaining_bring

    for summary in unmatched_amazon:
        if not initialized:
            remove_from_amazon.append(summary)
        elif any(is_item_match(summary, prev_b) for prev_b in prev_bring_names):
            # Item was previously in Bring! and is now gone -> checked off in Bring!
            remove_from_amazon.append(summary)
        elif not any(is_item_match(summary, prev_a) for prev_a in prev_amazon_summaries):
            # Brand-new item added on Amazon Todo (App, Fire TV, or voice fallback)
            import_to_bring.append(summary)
        else:
            # Stale unmatched Amazon item from an earlier cycle -> keep Bring! authoritative
            remove_from_amazon.append(summary)

    return {
        "import_to_bring": import_to_bring,
        "remove_from_amazon": remove_from_amazon,
        "add_to_amazon": add_to_amazon,
    }


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Alexa-Bring! Sync from a config entry."""
    session = async_get_clientsession(hass)
    cache_dir = hass.config.path(".storage")
    
    api = BringAPI(
        session=session,
        email=entry.data[CONF_EMAIL],
        password=entry.data[CONF_PASSWORD],
        list_name=entry.data.get(CONF_LIST_NAME, "Einkaufsliste"),
        cache_dir=cache_dir
    )
    
    if not await api.authenticate():
        raise ConfigEntryNotReady("Failed to authenticate with Bring! API; Home Assistant will retry")
        
    nlu_engine = NLUParsingEngine()
    
    # Trigger OTA Vocab Download in background
    hass.async_create_task(nlu_engine.async_update_vocab(session, cache_dir))

    coordinator = BringDataUpdateCoordinator(hass, api, nlu_engine)
    await coordinator.async_config_entry_first_refresh()

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = {
        "api": api,
        "nlu_engine": nlu_engine,
        "coordinator": coordinator,
        "listeners": [],
        "debounce_handles": [],
    }

    # Clean up obsolete/orphaned legacy entities from previous YAML setup
    try:
        from homeassistant.helpers import entity_registry as er
        ent_reg = er.async_get(hass)

        # 1. Purge obsolete command_line sensor
        old_cmd = ent_reg.async_get("sensor.bring_active_items")
        if old_cmd and old_cmd.platform == "command_line":
            _LOGGER.info("Purging orphaned command_line sensor.bring_active_items")
            ent_reg.async_remove("sensor.bring_active_items")

        # 2. Purge obsolete legacy YAML automations & input_texts
        for old_id in [
            "automation.alexa_bring_sprach_sniffer_echtzeit",
            "automation.bring_alexa_amazon_liste_nach_einkauf_leeren",
            "automation.bring_amazon_listen_spiegelung_echtzeit",
            "automation.bring_alexa_gerauschlose_listen_synchronisation_http",
            "automation.bring_amazon_1_way_mirror_reconciler",
            "input_text.bring_synced_items",
            "input_text.bring_last_processed_command",
            "input_text.bring_last_called_timestamp",
        ]:
            if ent_reg.async_get(old_id):
                _LOGGER.info("Purging orphaned legacy entity %s", old_id)
                ent_reg.async_remove(old_id)

        # 3. Rename alexa_bring sensor_2 back to clean sensor.bring_active_items
        our_ent = ent_reg.async_get("sensor.bring_active_items_2")
        if our_ent and our_ent.platform == DOMAIN:
            _LOGGER.info("Renaming sensor.bring_active_items_2 -> sensor.bring_active_items")
            ent_reg.async_update_entity("sensor.bring_active_items_2", new_entity_id="sensor.bring_active_items")
    except Exception as err:
        _LOGGER.warning("Entity registry migration notice: %s", err)

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    async def sync_text_to_bring(
        text: str,
        *,
        op_override: str | None = None,
        refresh: bool = True,
        action_label: str = "sync_spoken_text",
    ) -> bool:
        """Parse text and sync items to Bring! API."""
        cleaned = text.strip()
        if not cleaned:
            return False

        coordinator.last_spoken_text = cleaned
        coordinator.last_action = action_label
        op = op_override or detect_operation(cleaned)
        catalog = await api.get_catalog()
        parsed_items = nlu_engine.parse_items(cleaned, catalog)

        if not parsed_items and op_override == "TO_PURCHASE":
            parsed_items = [{"name": cleaned, "specification": ""}]

        if not parsed_items:
            _LOGGER.info("No valid items parsed from: %s", cleaned)
            return False

        if op == "TO_RECENTLY":
            raw_active = await api.get_active_items()
            active_item_names = [
                it.get("itemId") or it.get("name")
                for it in raw_active
                if it.get("itemId") or it.get("name")
            ]
            for item in parsed_items:
                resolved = nlu_engine.resolve_removal_target(item["name"], active_item_names)
                if resolved != item["name"]:
                    _LOGGER.info("Resolved removal target '%s' -> '%s'", item["name"], resolved)
                    item["name"] = resolved

        changes = [
            {
                "accuracy": "0.0",
                "altitude": "0.0",
                "latitude": "0.0",
                "longitude": "0.0",
                "itemId": item["name"],
                "spec": item["specification"],
                "operation": op,
            }
            for item in parsed_items
        ]

        success = await api.execute_batch_changes(changes)
        if not success:
            _LOGGER.error("Failed to sync items to Bring!")
            return False

        _LOGGER.info("Successfully synced to Bring!: %s", changes)
        if op == "TO_PURCHASE":
            catalog_sections = await api.get_catalog_sections()
            native_catalog = await api.get_native_catalog()
            details_map = await api.get_item_details_map()
            for item in parsed_items:
                item_name = item["name"]
                low_name = item_name.strip().lower()
                icon, section = nlu_engine.resolve_icon_and_section(item_name, catalog_sections)
                if not (icon and section):
                    continue
                norm_icon = normalize_bring_icon_id(icon)
                existing_det = details_map.get(low_name)
                if low_name in native_catalog:
                    if existing_det and existing_det.get("uuid"):
                        await api.delete_item_detail(existing_det["uuid"])
                        details_map.pop(low_name, None)
                    continue

                existing_icon = ((existing_det or {}).get("userIconItemId") or "").strip()
                existing_sec = ((existing_det or {}).get("userSectionId") or "").strip()
                if (
                    not existing_det
                    or existing_icon.lower() != norm_icon.lower()
                    or existing_sec != section
                ):
                    await api.save_item_detail(item_name, norm_icon, section)
                    details_map[low_name] = api.details_cache.get(low_name, {})

        if refresh:
            await coordinator.async_request_refresh()
        return True

    async def handle_sync_spoken_text(call: ServiceCall):
        """Handle the service call."""
        text = call.data.get(ATTR_SPOKEN_TEXT, "")
        await sync_text_to_bring(text, action_label="sync_spoken_text")

    hass.services.async_register(
        DOMAIN, SERVICE_SYNC_TEXT, handle_sync_spoken_text, schema=SERVICE_SYNC_SCHEMA
    )

    # --- NATIVE AUTOMATION LOGIC ---
    media_players = entry.options.get(CONF_MEDIA_PLAYERS, [])
    todo_list = entry.options.get(CONF_TODO_LIST)

    # 1. Alexa Voice Sniffer
    if media_players:
        last_processed = {"summary": "", "time": 0.0}

        async def alexa_state_changed_listener(event: Event):
            new_state = event.data.get("new_state")
            old_state = event.data.get("old_state")
            
            if not new_state or not old_state:
                return
                
            cur_ts = new_state.attributes.get("last_called_timestamp")
            last_ts = old_state.attributes.get("last_called_timestamp")
            
            if cur_ts and cur_ts != last_ts:
                raw = str(new_state.attributes.get("last_called_summary", "")).lower().strip()
                if not raw:
                    return
                
                if not is_voice_question(raw) and has_shopping_intent(raw):
                    summary = new_state.attributes.get("last_called_summary", "").replace('"', '').replace("'", "")
                    now = time.time()
                    if summary.lower() == last_processed["summary"] and (now - last_processed["time"]) < 3.0:
                        return
                    last_processed["summary"] = summary.lower()
                    last_processed["time"] = now

                    _LOGGER.info("Intercepted Alexa shopping intent: %s", summary)
                    coordinator.last_spoken_text = summary
                    coordinator.last_action = "voice_command"
                    # Trigger sync
                    hass.async_create_task(
                        hass.services.async_call(DOMAIN, SERVICE_SYNC_TEXT, {ATTR_SPOKEN_TEXT: summary})
                    )

        listener = async_track_state_change_event(hass, media_players, alexa_state_changed_listener)
        hass.data[DOMAIN][entry.entry_id]["listeners"].append(listener)

    # 2. Bidirectional Todo Reconciler (Bring! + Amazon Todo)
    if todo_list:
        reconcile_lock = asyncio.Lock()
        reconcile_state: dict[str, object] = {
            "prev_bring": list((coordinator.data or {}).get("items", [])),
            "prev_amazon": [],
            "initialized": False,
        }
        pending_debounce: list[asyncio.TimerHandle | None] = [None]

        async def reconcile_amazon_todo():
            """Reconcile Bring! items with Amazon Todo in both directions."""
            async with reconcile_lock:
                if not coordinator.data:
                    return
                bring_names = list(coordinator.data.get("items", []))

                try:
                    response = await hass.services.async_call(
                        "todo",
                        "get_items",
                        {"entity_id": todo_list, "status": "needs_action"},
                        blocking=True,
                        return_response=True,
                    )

                    if not response or todo_list not in response:
                        return

                    amazon_items = response[todo_list].get("items", [])
                    amazon_summaries = [
                        str(a_item.get("summary", "")).strip()
                        for a_item in amazon_items
                        if str(a_item.get("summary", "")).strip()
                    ]

                    plan = compute_reconcile_plan(
                        amazon_summaries=amazon_summaries,
                        bring_names=bring_names,
                        prev_amazon_summaries=reconcile_state["prev_amazon"],
                        prev_bring_names=reconcile_state["prev_bring"],
                        initialized=bool(reconcile_state["initialized"]),
                    )

                    failed_imports: set[str] = set()
                    imported_any = False
                    for item in plan["import_to_bring"]:
                        ok = await sync_text_to_bring(
                            item,
                            op_override="TO_PURCHASE",
                            refresh=False,
                            action_label="todo_import",
                        )
                        if ok:
                            imported_any = True
                        else:
                            failed_imports.add(item)

                    if imported_any:
                        await coordinator.async_refresh()
                        bring_names = list((coordinator.data or {}).get("items", []))

                    for item in plan["remove_from_amazon"]:
                        await hass.services.async_call(
                            "todo", "remove_item", {"entity_id": todo_list, "item": item}
                        )

                    for item in plan["add_to_amazon"]:
                        await hass.services.async_call(
                            "todo", "add_item", {"entity_id": todo_list, "item": item}
                        )

                    removed_set = set(plan["remove_from_amazon"])
                    final_amazon = [
                        s
                        for s in amazon_summaries
                        if s not in removed_set and s not in failed_imports
                    ] + list(plan["add_to_amazon"])
                    reconcile_state["prev_bring"] = list(bring_names)
                    reconcile_state["prev_amazon"] = final_amazon
                    reconcile_state["initialized"] = True

                    if (
                        plan["import_to_bring"]
                        or plan["remove_from_amazon"]
                        or plan["add_to_amazon"]
                    ):
                        _LOGGER.info(
                            "Reconciled %s: ImportedToBring=%s, RemovedFromAmazon=%s, AddedToAmazon=%s",
                            todo_list,
                            len(plan["import_to_bring"]) - len(failed_imports),
                            len(plan["remove_from_amazon"]),
                            len(plan["add_to_amazon"]),
                        )
                except Exception as e:
                    _LOGGER.error("Error reconciling Amazon Todo list: %s", str(e))

        def schedule_debounced_reconcile() -> None:
            handles = (
                hass.data.get(DOMAIN, {}).get(entry.entry_id, {}).get("debounce_handles")
            )
            old_handle = pending_debounce[0]
            if old_handle is not None:
                old_handle.cancel()
                if handles is not None and old_handle in handles:
                    handles.remove(old_handle)

            def _fire() -> None:
                pending_debounce[0] = None
                if handles is not None and new_handle in handles:
                    handles.remove(new_handle)
                hass.async_create_task(reconcile_amazon_todo())

            new_handle = hass.loop.call_later(TODO_RECONCILE_DEBOUNCE_SECONDS, _fire)
            pending_debounce[0] = new_handle
            if handles is not None:
                handles.append(new_handle)

        async def todo_state_changed_listener(event: Event) -> None:
            new_state = event.data.get("new_state")
            if not new_state or new_state.state in ("unavailable", "unknown"):
                return
            schedule_debounced_reconcile()

        def on_coordinator_update():
            hass.async_create_task(reconcile_amazon_todo())

        remove_coord_listener = coordinator.async_add_listener(on_coordinator_update)
        remove_todo_listener = async_track_state_change_event(
            hass, [todo_list], todo_state_changed_listener
        )
        hass.data[DOMAIN][entry.entry_id]["listeners"].extend(
            [remove_coord_listener, remove_todo_listener]
        )
        # Initialize baseline snapshot immediately so changes after boot/reload trigger 2-way import
        hass.async_create_task(reconcile_amazon_todo())

    # Listen for options updates (device/list changes in UI)
    entry.async_on_unload(entry.add_update_listener(async_reload_entry))

    return True

async def async_reload_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload config entry when options change."""
    await hass.config_entries.async_reload(entry.entry_id)

async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        data = hass.data[DOMAIN].pop(entry.entry_id)
        for handle in data.get("debounce_handles", []):
            handle.cancel()
        # Remove listeners
        for listener in data.get("listeners", []):
            listener()
        if not hass.data[DOMAIN]:
            hass.services.async_remove(DOMAIN, SERVICE_SYNC_TEXT)
    return unload_ok
