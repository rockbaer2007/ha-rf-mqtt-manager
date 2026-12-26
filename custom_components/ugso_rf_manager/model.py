"""Bounded parsing and validation. No eval, templates or network access."""

from __future__ import annotations

import base64
import binascii
from hashlib import sha256
from io import BytesIO
import json
import math
import re

from PIL import Image, UnidentifiedImageError

MAX_IMAGE = 2 * 1024 * 1024
MAX_PAYLOAD = 32768
IMAGE_ID = re.compile(r"^[0-9a-f]{64}$")
PATH = re.compile(r"^[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+)*$")


def text(value, limit=128):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError("Text fehlt oder ist zu lang")
    return value.strip()


def code(value):
    """Normalize strings without stripping significant leading zeros."""
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        raise ValueError("Code muss Text oder Ganzzahl sein")
    return text(str(value)).upper()


def path_value(payload, path):
    if not PATH.fullmatch(path):
        raise ValueError("Datenpfad muss z. B. RfReceived.Data sein")
    current = payload
    for key in path.split("."):
        if not isinstance(current, dict) or key not in current:
            raise ValueError("Datenpfad nicht gefunden")
        current = current[key]
    return current


def validate_topic(topic, wildcard=True):
    topic = text(topic, 512)
    if "\x00" in topic or topic.startswith("$share/"):
        raise ValueError("Ungültiges Topic")
    for i, level in enumerate(topic.split("/")):
        if ("#" in level and (level != "#" or i != len(topic.split("/")) - 1)) or (
            "+" in level and level != "+"
        ):
            raise ValueError("Ungültiger MQTT-Platzhalter")
    if not wildcard and ("+" in topic or "#" in topic):
        raise ValueError("Für Geräte ein konkretes Topic verwenden")
    if topic in ("#", "+"):
        raise ValueError("Bitte das Topic der Funkquelle eingrenzen")
    return topic


def source_config(data):
    result = {
        "name": text(data.get("name")),
        "topic": validate_topic(data.get("topic")),
        "code_path": text(data.get("code_path", "RfReceived.Data")),
        "time_path": str(data.get("time_path", "Time")).strip(),
    }
    for key in ("code_path", "time_path"):
        if result[key] and not PATH.fullmatch(result[key]):
            raise ValueError("Ungültiger Datenpfad")
    if "learn_seconds" in data:
        result["learn_seconds"] = learning_seconds(data["learn_seconds"])
    return result


def learning_seconds(value):
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 600:
        raise ValueError("Anlernzeit muss eine ganze Zahl zwischen 1 und 600 Sekunden sein")
    return value


def parse_packet(payload, config):
    if not isinstance(payload, str) or len(payload) > MAX_PAYLOAD:
        raise ValueError("Nachricht zu groß")
    try:
        obj = json.loads(payload)
    except (ValueError, RecursionError) as err:
        raise ValueError("Kein gültiges JSON") from err
    result = {"code": code(path_value(obj, config["code_path"])), "source_time": None}
    if config.get("time_path"):
        try:
            value = path_value(obj, config["time_path"])
            if isinstance(value, (str, int, float)) and not isinstance(value, bool):
                result["source_time"] = str(value)[:128]
        except ValueError:
            pass
    return result


def device_config(data):
    kind = data.get("kind", "button")
    if kind not in ("button", "contact"):
        raise ValueError("Unbekannte Geräteart")
    codes = data.get("codes", [])
    if not isinstance(codes, list) or not 1 <= len(codes) <= 16:
        raise ValueError("Ein bis 16 Codes angeben")
    pulse = float(data.get("pulse", 0.5))
    debounce = float(data.get("debounce", 0.15))
    motion_enabled = data.get("motion_enabled", False)
    motion_duration = float(data.get("motion_duration", 10))
    if not isinstance(motion_enabled, bool):
        raise ValueError("Bewegungserkennung muss ein/aus sein")
    if not math.isfinite(motion_duration) or not 0.5 <= motion_duration <= 3600:
        raise ValueError("Bewegungsdauer muss zwischen 0,5 und 3600 s liegen")
    if not math.isfinite(pulse) or not 0.05 <= pulse <= 60:
        raise ValueError("Impulsdauer muss zwischen 0,05 und 60 s liegen")
    if not math.isfinite(debounce) or not 0 <= debounce <= 5:
        raise ValueError("Entprellzeit muss zwischen 0 und 5 s liegen")
    icon = text(data.get("icon", "mdi:gesture-tap-button"))
    if not re.fullmatch(r"mdi:[a-z0-9-]+", icon):
        raise ValueError("Ein mdi: Icon verwenden")
    image = str(data.get("image", ""))
    if image and not IMAGE_ID.fullmatch(image):
        raise ValueError("Ungültige Bildreferenz")
    result = {
        "name": text(data.get("name")),
        "source_id": text(data.get("source_id")),
        "topic": validate_topic(data.get("topic"), wildcard=False),
        "codes": sorted({code(c) for c in codes}),
        "pulse": pulse,
        "debounce": debounce,
        "motion_enabled": motion_enabled,
        "motion_duration": motion_duration,
        "icon": icon,
        "image": image,
    }
    if "duplicate_window" in data:
        value = data["duplicate_window"]
        if isinstance(value, bool):
            raise ValueError("Dublettenfenster muss zwischen 0 und 10 Sekunden liegen")
        value = float(value)
        if not math.isfinite(value) or not 0 <= value <= 10:
            raise ValueError("Dublettenfenster muss zwischen 0 und 10 Sekunden liegen")
        result["duplicate_window"] = value
    if kind == "contact":
        opened, closed = code(data.get("open_code")), code(data.get("closed_code"))
        if opened == closed or set(result["codes"]) != {opened, closed}:
            raise ValueError("Zwei verschiedene Codes eindeutig offen/geschlossen zuordnen")
        contact_class = data.get("contact_class", "window")
        if contact_class not in ("door", "window"):
            raise ValueError("Kontaktart muss Tür oder Fenster sein")
        if motion_enabled:
            raise ValueError("Öffnungskontakte verwenden keinen Bewegungs-Timer")
        result.update(kind=kind, open_code=opened, closed_code=closed, contact_class=contact_class)
    multi_source = data.get("multi_source", False)
    receivers = data.get("receivers", [])
    if not isinstance(multi_source, bool) or not isinstance(receivers, list) or len(receivers) > 19:
        raise ValueError("Mehrquellenempfang benötigt eine gültige Empfängerauswahl")
    if multi_source:
        if not receivers:
            raise ValueError("Mindestens eine zusätzliche Quelle auswählen")
        extra, seen = [], {result["source_id"]}
        for receiver in receivers:
            if not isinstance(receiver, dict):
                raise ValueError("Ungültiger Empfänger")
            source_id = text(receiver.get("source_id"))
            if source_id in seen:
                raise ValueError("Jede zusätzliche Quelle nur einmal auswählen")
            seen.add(source_id)
            extra.append({"source_id": source_id, "topic": validate_topic(receiver.get("topic"), wildcard=False)})
        result.update(multi_source=True, receivers=extra)
    elif receivers:
        raise ValueError("Zusätzliche Empfänger nur bei aktiviertem Mehrquellenempfang")
    return result


def receive_bindings(device):
    """Explicit concrete topic allowlist; newly configured sources never join silently."""
    bindings = {(device["source_id"], device["topic"])}
    if device.get("multi_source", False):
        bindings.update((r["source_id"], r["topic"]) for r in device.get("receivers", []))
    return bindings


class ReceiverDedup:
    """Same-code replicas from another receiver, within the device's window."""

    def __init__(self):
        self.seen = {}

    def duplicate(self, uid, packet, now, window=0.5):
        key = (uid, packet["code"])
        binding = (packet["source_id"], packet["topic"])
        previous = self.seen.get(key)
        if previous and previous[:2] != binding and 0 <= now - previous[2] < window:
            return True
        self.seen[key] = (*binding, now)
        return False

    def forget(self, uid):
        for key in list(self.seen):
            if key[0] == uid:
                del self.seen[key]


def validate_image(encoded):
    """Decode only raster images; preserve exact bytes for content deduplication."""
    if not isinstance(encoded, str) or len(encoded) > (MAX_IMAGE * 4 // 3 + 8):
        raise ValueError("Bild ist größer als 2 MB")
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error) as err:
        raise ValueError("Ungültige Bilddaten") from err
    if not raw or len(raw) > MAX_IMAGE:
        raise ValueError("Bild ist leer oder zu groß")
    try:
        with Image.open(BytesIO(raw)) as image:
            if image.format not in ("PNG", "JPEG", "WEBP"):
                raise ValueError("Nur PNG, JPEG und WebP erlaubt")
            if image.width * image.height > 16_000_000 or max(image.size) > 8192:
                raise ValueError("Bildauflösung zu groß")
            mime = Image.MIME[image.format]
            image.verify()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as err:
        raise ValueError("Ungültiges Bild") from err
    return sha256(raw).hexdigest(), mime, raw


class Debounce:
    """Collapse radio bursts by reception time, not second-resolution sender time."""

    def __init__(self):
        self.seen = {}

    def accept(self, device_id, now, interval):
        previous = self.seen.get(device_id)
        self.seen[device_id] = now
        return previous is None or now - previous >= interval
