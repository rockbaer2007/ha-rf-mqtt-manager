"""Retriggerable momentary input; always off after startup."""

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.core import callback
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.restore_state import RestoreEntity
from hashlib import sha256
import json

from .entity import RFEntity, setup_entities


async def async_setup_entry(hass, entry, async_add_entities):
    setup_entities(hass, entry, async_add_entities, RFImpulse,
                   predicate=lambda config: config.get("kind", "button") != "contact")
    setup_entities(hass, entry, async_add_entities, RFMotion,
                   predicate=lambda config: config.get("kind", "button") != "contact" and config.get("motion_enabled", False))
    setup_entities(hass, entry, async_add_entities, RFContact,
                   predicate=lambda config: config.get("kind") == "contact")


class RFContact(RFEntity, BinarySensorEntity, RestoreEntity):
    """Latched contact: no timer; restore only when the code mapping is unchanged."""

    def __init__(self, manager, uid):
        super().__init__(manager, uid, "contact", "Kontakt")
        self._attr_is_on = None
        self._received = False
        self._signature = self.mapping_signature()

    def mapping_signature(self):
        values = [self.config.get(k) for k in ("source_id", "topic", "open_code", "closed_code")]
        return sha256(json.dumps(values).encode()).hexdigest()

    @property
    def device_class(self):
        return BinarySensorDeviceClass.DOOR if self.config.get("contact_class") == "door" else BinarySensorDeviceClass.WINDOW

    @property
    def icon(self):
        return "mdi:door" if self.config.get("contact_class") == "door" else "mdi:window-closed"

    @property
    def extra_state_attributes(self):
        return {"rf_contact_signature": self._signature}

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        previous = await self.async_get_last_state()
        if not self._received and previous and previous.state in ("on", "off"):
            if previous.attributes.get("rf_contact_signature") == self._signature:
                self._attr_is_on = previous.state == "on"

    @callback
    def config_changed(self):
        signature = self.mapping_signature()
        if signature != self._signature:
            self._signature = signature
            self._attr_is_on = None
        if self.config:
            self.async_write_ha_state()

    @callback
    def packet(self, packet, accepted):
        received = packet.get("code")
        if received not in (self.config.get("open_code"), self.config.get("closed_code")):
            return
        self._received = True
        self._signature = self.mapping_signature()
        self._attr_is_on = received == self.config["open_code"]
        self.async_write_ha_state()


class RFImpulse(RFEntity, BinarySensorEntity):
    _attr_is_on = False
    duration_key = "pulse"
    default_duration = 0.5

    def __init__(self, manager, uid):
        super().__init__(manager, uid, "pulse", "Impuls")
        self._cancel = None

    @callback
    def packet(self, packet, accepted):
        if packet.get("receiver_duplicate") and not self._attr_is_on:
            return
        if self._cancel:
            self._cancel()
        self._attr_is_on = True
        self.async_write_ha_state()
        self._cancel = async_call_later(
            self.hass, self.config.get(self.duration_key, self.default_duration), self.off
        )

    @callback
    def off(self, _now):
        self._cancel = None
        self._attr_is_on = False
        self.async_write_ha_state()

    async def async_will_remove_from_hass(self):
        if self._cancel:
            self._cancel()
            self._cancel = None
        await super().async_will_remove_from_hass()


class RFMotion(RFImpulse):
    """Independent occupancy timer; every matching packet extends detection."""

    _attr_device_class = BinarySensorDeviceClass.MOTION
    duration_key = "motion_duration"
    default_duration = 10

    def __init__(self, manager, uid):
        RFEntity.__init__(self, manager, uid, "motion", "Bewegung")
        self._cancel = None

    @property
    def icon(self):
        return "mdi:motion-sensor"
