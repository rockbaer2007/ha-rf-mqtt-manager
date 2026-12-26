"""Admin-only API. No MQTT publication or arbitrary paths/URLs."""

import base64
from math import ceil
from time import monotonic
from uuid import uuid4
from paho.mqtt.client import topic_matches_sub

import voluptuous as vol
from homeassistant.components import mqtt, websocket_api
from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import callback
from homeassistant.helpers import device_registry as dr, entity_registry as er

from .const import DOMAIN, VERSION
from .model import device_config, learning_seconds, receive_bindings, source_config, text, validate_image


@callback
def register(hass):
    websocket_api.async_register_command(hass, command)


@websocket_api.websocket_command({
    vol.Required("type"): f"{DOMAIN}/command",
    vol.Required("action"): vol.In([
        "state", "learn", "source_save", "device_save", "device_delete",
        "image_upload", "image_get", "image_delete",
    ]),
    vol.Optional("data", default={}): dict,
})
@websocket_api.async_response
async def command(hass, connection, msg):
    if connection.user is None or not connection.user.is_admin:
        connection.send_error(msg["id"], "unauthorized", "Administrator erforderlich")
        return
    manager = hass.data[DOMAIN]
    action, data = msg["action"], msg["data"]
    try:
        async with manager.lock:
            result = await execute(hass, manager, action, data)
    except (ValueError, KeyError, TypeError, OverflowError) as err:
        connection.send_error(msg["id"], "invalid_input", str(err))
        return
    connection.send_result(msg["id"], result)


async def execute(hass, manager, action, data):
    if action == "state":
        images = []
        for uid, image in manager.data["images"].items():
            used = [d["name"] for d in manager.data["devices"].values() if d.get("image") == uid]
            images.append({"id": uid, "name": image["name"], "mime": image["mime"], "used_by": used})
        return {
            "version": VERSION,
            "sources": [{"id": e.entry_id, **dict(e.data),
                         "learning": manager.learn_until.get(e.entry_id, 0) > monotonic(),
                         "learn_remaining": max(0, ceil(manager.learn_until.get(e.entry_id, 0) - monotonic())),
                         "learn_manual": manager.learn_modes.get(e.entry_id) == "manual",
                         "stats": manager.stats.get(e.entry_id, {})} for e in manager.entries.values()],
            "devices": [{"id": uid, **d} for uid, d in manager.data["devices"].items()
                        if d["source_id"] in manager.entries],
            "images": images,
            "recent": list(manager.recent) if any(t > monotonic() for t in manager.learn_until.values()) else [],
        }
    if action == "learn":
        uid = data["source_id"]
        if uid not in manager.entries:
            raise ValueError("Quelle ist nicht geladen")
        enabled, manual = data.get("enabled", True), data.get("manual", False)
        if not isinstance(enabled, bool) or not isinstance(manual, bool):
            raise ValueError("Anlernen und manueller Modus müssen ein/aus sein")
        seconds = learning_seconds(600 if manual else data.get(
            "duration_seconds", manager.entries[uid].data.get("learn_seconds", 60))) if enabled else 0
        manager.learn_until[uid] = monotonic() + seconds if enabled else 0
        manager.learn_modes[uid] = "manual" if enabled and manual else "timed"
        if enabled:
            manager.recent.clear()
        return {"seconds": seconds, "manual": enabled and manual}
    if action == "source_save":
        source = source_config(data)
        uid = data.get("id")
        for entry in hass.config_entries.async_entries(DOMAIN):
            if entry.entry_id != uid and entry.data["topic"] == source["topic"] and entry.data["code_path"] == source["code_path"]:
                raise ValueError("Diese Quelle existiert bereits")
        if uid:
            entry = manager.entries[uid]
            hass.config_entries.async_update_entry(entry, data=source, title=source["name"],
                                                  unique_id=f"{source['topic']}|{source['code_path']}")
            return {"saved": True}
        if len(hass.config_entries.async_entries(DOMAIN)) >= 20:
            raise ValueError("Maximal 20 Quellen")
        result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER}, data=source)
        if result["type"] != "create_entry":
            raise ValueError("Quelle konnte nicht angelegt werden")
        return {"saved": True}
    if action == "device_save":
        device = device_config(data)
        entry = manager.entries[device["source_id"]]
        if not topic_matches_sub(entry.data["topic"], device["topic"]):
            raise ValueError("Geräte-Topic gehört nicht zur Quelle")
        for source_id, topic in receive_bindings(device):
            receiver = manager.entries.get(source_id)
            if receiver is None or not topic_matches_sub(receiver.data["topic"], topic):
                raise ValueError("Zusatzquelle ist nicht geladen oder das Geräte-Topic passt nicht")
        uid = data.get("id") or uuid4().hex
        if data.get("id") and uid not in manager.data["devices"]:
            raise ValueError("Gerät nicht gefunden")
        if data.get("id") and manager.data["devices"][uid]["source_id"] != device["source_id"]:
            raise ValueError("Quelle eines vorhandenen Geräts nicht verschieben; neues Gerät anlegen")
        if data.get("id") and manager.data["devices"][uid].get("kind", "button") != device.get("kind", "button"):
            raise ValueError("Geräteart nicht ändern; zusätzlichen Kontakt anlegen, bestehende IDs erhalten")
        if not data.get("id") and len(manager.data["devices"]) >= 256:
            raise ValueError("Maximal 256 Geräte")
        if device["image"] and device["image"] not in manager.data["images"]:
            raise ValueError("Bild nicht gefunden")
        for key, other in manager.data["devices"].items():
            if (key != uid and receive_bindings(other) & receive_bindings(device)
                    and other.get("kind", "button") == device.get("kind", "button")
                    and set(other["codes"]) & set(device["codes"])):
                raise ValueError("Dieser Code ist in dieser Quelle und diesem Topic bereits zugeordnet")
        previous = manager.data["devices"].get(uid)
        manager.data["devices"][uid] = device
        try:
            await manager.save()
        except Exception:
            if previous is None:
                manager.data["devices"].pop(uid, None)
            else:
                manager.data["devices"][uid] = previous
            raise
        manager.receiver_dedup.forget(uid)
        registry = dr.async_get(hass)
        if registered := registry.async_get_device_by_identifier((DOMAIN, uid), device["source_id"]):
            registry.async_update_device(registered.id, name=device["name"])
        return {"id": uid}
    if action == "device_delete":
        if data.get("confirm") is not True:
            raise ValueError("Löschen muss bestätigt werden")
        uid = data["id"]
        device = manager.data["devices"].pop(uid)
        try:
            await manager.save()
        except Exception:
            manager.data["devices"][uid] = device
            raise
        manager.debounce.seen.pop(uid, None)
        manager.receiver_dedup.forget(uid)
        registry = er.async_get(hass)
        for entry in er.async_entries_for_config_entry(registry, device["source_id"]):
            if entry.platform == DOMAIN and entry.unique_id in {f"{uid}_{s}" for s in ("pulse", "press", "image", "motion", "contact")}:
                registry.async_remove(entry.entity_id)
        devices = dr.async_get(hass)
        if registered := devices.async_get_device_by_identifier((DOMAIN, uid), device["source_id"]):
            devices.async_remove_device(registered.id)
        return {"deleted": True}
    if action == "image_upload":
        uid, mime, raw = await hass.async_add_executor_job(validate_image, data["data"])
        if uid in manager.data["images"]:
            return {"id": uid, "duplicate": True}
        images = manager.data["images"]
        if len(images) >= 30 or sum(len(i["data"]) for i in images.values()) + len(data["data"]) > 16 * 1024 * 1024:
            raise ValueError("Bildergalerie voll (30 Bilder / 12 MB)")
        images[uid] = {"name": text(data["name"]), "mime": mime, "data": base64.b64encode(raw).decode()}
        try:
            await manager.save()
        except Exception:
            images.pop(uid, None)
            raise
        return {"id": uid, "duplicate": False}
    if action == "image_get":
        return manager.data["images"][data["id"]]
    if action == "image_delete":
        if data.get("confirm") is not True:
            raise ValueError("Löschen muss bestätigt werden")
        uid = data["id"]
        if any(d.get("image") == uid for d in manager.data["devices"].values()):
            raise ValueError("Bild wird verwendet und kann nicht gelöscht werden")
        image = manager.data["images"].pop(uid)
        try:
            await manager.save()
        except Exception:
            manager.data["images"][uid] = image
            raise
        return {"deleted": True}
    raise ValueError("Unbekannte Aktion")
