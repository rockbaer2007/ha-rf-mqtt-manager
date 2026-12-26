"""Native HA image entity; use HA's authenticated/tokenized image endpoint."""

from datetime import datetime, timezone
from homeassistant.components.image import ImageEntity
from homeassistant.core import callback

from .entity import RFEntity, setup_entities


async def async_setup_entry(hass, entry, async_add_entities):
    setup_entities(hass, entry, async_add_entities, RFImage)


class RFImage(RFEntity, ImageEntity):
    def __init__(self, manager, uid):
        ImageEntity.__init__(self, manager.hass)
        RFEntity.__init__(self, manager, uid, "image", "Gerätebild")
        self._attr_image_last_updated = datetime.now(timezone.utc)
        self._current_image = self.config.get("image", "")

    @property
    def available(self):
        return self.config.get("image") in self.manager.data["images"]

    @property
    def content_type(self):
        return self.manager.data["images"].get(self.config.get("image"), {}).get("mime", "image/png")

    def image(self):
        import base64
        image = self.manager.data["images"].get(self.config.get("image"))
        return base64.b64decode(image["data"]) if image else None

    @callback
    def config_changed(self):
        if self.config.get("image", "") != self._current_image:
            self._current_image = self.config.get("image", "")
            self._attr_image_last_updated = datetime.now(timezone.utc)
        super().config_changed()
