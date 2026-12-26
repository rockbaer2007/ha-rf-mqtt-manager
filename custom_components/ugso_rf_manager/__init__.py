"""Read-only MQTT RF management with native HA entities."""

from __future__ import annotations

import asyncio
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from time import monotonic

from homeassistant.components import mqtt, panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import callback
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.storage import Store

from .const import DOMAIN, PLATFORMS, SIGNAL_CONFIG, SIGNAL_PACKET, VERSION
from .model import Debounce, ReceiverDedup, parse_packet, receive_bindings


class Manager:
    def __init__(self, hass):
        self.hass = hass
        self.store = Store(hass, 1, DOMAIN)
        self.data = {"devices": {}, "images": {}}
        self.entries = {}
        self.learn_until = {}
        self.learn_modes = {}
        self.recent = deque(maxlen=100)
        self.debounce = Debounce()
        self.receiver_dedup = ReceiverDedup()
        self.lock = asyncio.Lock()
        self.stats = {}

    async def save(self):
        await self.store.async_save(self.data)
        async_dispatcher_send(self.hass, SIGNAL_CONFIG)

    @callback
    def receive(self, source_id, msg):
        stats = self.stats.setdefault(source_id, {"received": 0, "retained_ignored": 0, "invalid": 0})
        if msg.retain:
            stats["retained_ignored"] += 1
            return
        try:
            packet = parse_packet(msg.payload, self.entries[source_id].data)
        except (ValueError, KeyError):
            stats["invalid"] += 1
            return
        stats["received"] += 1
        now = monotonic()
        packet.update(source_id=source_id, topic=msg.topic,
                      received_at=datetime.now(timezone.utc).isoformat())
        if self.learn_until.get(source_id, 0) > now:
            self.recent.appendleft(packet)
        for uid, device in self.data["devices"].items():
            if ((source_id, msg.topic) not in receive_bindings(device)
                    or device["source_id"] not in self.entries or packet["code"] not in device["codes"]):
                continue
            duplicate = device.get("multi_source", False) and self.receiver_dedup.duplicate(
                uid, packet, now, device.get("duplicate_window", 0.5))
            if duplicate:
                stats["duplicate_receipts"] = stats.get("duplicate_receipts", 0) + 1
                if device.get("kind") == "contact":
                    continue
            accepted = not duplicate and self.debounce.accept(uid, now, device["debounce"])
            dispatched = {**packet, "receiver_duplicate": True} if duplicate else packet
            async_dispatcher_send(self.hass, f"{SIGNAL_PACKET}_{uid}", dispatched, accepted)


async def async_setup(hass, config):
    manager = Manager(hass)
    manager.data = await manager.store.async_load() or manager.data
    hass.data[DOMAIN] = manager
    from .websocket import register
    register(hass)
    await hass.http.async_register_static_paths([
        StaticPathConfig("/ugso_rf_manager/panel.js", str(Path(__file__).parent / "panel.js"), False)
    ])
    await panel_custom.async_register_panel(
        hass, frontend_url_path="ugso-rf-manager", webcomponent_name="ugso-rf-manager",
        sidebar_title="RF MQTT Manager", sidebar_icon="mdi:radio-tower",
        module_url=f"/ugso_rf_manager/panel.js?v={VERSION}", require_admin=True,
    )
    return True


async def async_setup_entry(hass, entry):
    manager = hass.data[DOMAIN]
    manager.entries[entry.entry_id] = entry
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    @callback
    def receive_message(msg):
        manager.receive(entry.entry_id, msg)

    try:
        unsub = await mqtt.async_subscribe(
            hass, entry.data["topic"], receive_message, qos=0
        )
    except Exception:
        await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
        manager.entries.pop(entry.entry_id, None)
        raise
    entry.async_on_unload(unsub)
    entry.async_on_unload(entry.add_update_listener(_reload))
    return True


async def _reload(hass, entry):
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass, entry):
    if await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        manager = hass.data[DOMAIN]
        manager.entries.pop(entry.entry_id, None)
        manager.learn_until.pop(entry.entry_id, None)
        manager.learn_modes.pop(entry.entry_id, None)
        return True
    return False
