"""Shared dynamic entity setup; device UUIDs survive edits and reloads."""

from homeassistant.core import callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity import DeviceInfo, Entity

from .const import DOMAIN, SIGNAL_CONFIG, SIGNAL_PACKET


def setup_entities(hass, entry, async_add_entities, factory, predicate=None):
    manager = hass.data[DOMAIN]
    known = {}

    @callback
    def sync():
        wanted = {uid for uid, device in manager.data["devices"].items()
                  if device["source_id"] == entry.entry_id and (predicate is None or predicate(device))}
        for uid, device in manager.data["devices"].items():
            if uid in wanted and uid not in known:
                entity = factory(manager, uid)
                known[uid] = entity
                async_add_entities([entity])
        for uid, entity in list(known.items()):
            if uid not in wanted:
                known.pop(uid)
                hass.async_create_task(entity.async_remove())

    entry.async_on_unload(async_dispatcher_connect(hass, SIGNAL_CONFIG, sync))
    sync()


class RFEntity(Entity):
    _attr_should_poll = False
    _attr_has_entity_name = True

    def __init__(self, manager, uid, suffix, name):
        self.manager = manager
        self.uid = uid
        self._attr_unique_id = f"{uid}_{suffix}"
        self._attr_name = name

    @property
    def config(self):
        return self.manager.data["devices"].get(self.uid, {})

    @property
    def icon(self):
        return self.config.get("icon", "mdi:radio-tower")

    @property
    def device_info(self):
        return DeviceInfo(identifiers={(DOMAIN, self.uid)}, name=self.config.get("name", "Funkgerät"),
                          manufacturer="UGSo", model="MQTT RF", configuration_url="homeassistant://ugso-rf-manager")

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self.async_on_remove(async_dispatcher_connect(self.hass, SIGNAL_CONFIG, self.config_changed))
        self.async_on_remove(async_dispatcher_connect(self.hass, f"{SIGNAL_PACKET}_{self.uid}", self.packet))

    @callback
    def config_changed(self):
        if self.config:
            self.async_write_ha_state()

    @callback
    def packet(self, packet, accepted):
        pass
