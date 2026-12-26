"""An event for every accepted press, including presses while pulse is on."""

from homeassistant.components.event import EventEntity
from homeassistant.core import callback

from .entity import RFEntity, setup_entities


async def async_setup_entry(hass, entry, async_add_entities):
    setup_entities(hass, entry, async_add_entities, RFPress,
                   predicate=lambda config: config.get("kind", "button") != "contact")


class RFPress(RFEntity, EventEntity):
    _attr_event_types = ["press"]

    def __init__(self, manager, uid):
        super().__init__(manager, uid, "press", "Tastendruck")

    @callback
    def packet(self, packet, accepted):
        if accepted:
            self._trigger_event("press", {k: packet[k] for k in ("code", "topic", "source_time", "received_at")})
            self.async_write_ha_state()
