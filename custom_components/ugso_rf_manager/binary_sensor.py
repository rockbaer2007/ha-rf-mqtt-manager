"""Retriggerable momentary input; always off after startup."""

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.core import callback
from homeassistant.helpers.event import async_call_later

from .entity import RFEntity, setup_entities


async def async_setup_entry(hass, entry, async_add_entities):
    setup_entities(hass, entry, async_add_entities, RFImpulse)
    setup_entities(hass, entry, async_add_entities, RFMotion,
                   predicate=lambda config: config.get("motion_enabled", False))


class RFImpulse(RFEntity, BinarySensorEntity):
    _attr_is_on = False
    duration_key = "pulse"
    default_duration = 0.5

    def __init__(self, manager, uid):
        super().__init__(manager, uid, "pulse", "Impuls")
        self._cancel = None

    @callback
    def packet(self, packet, accepted):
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
