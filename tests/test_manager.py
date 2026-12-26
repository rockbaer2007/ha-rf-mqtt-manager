"""Deterministic unit tests; real HA API compatibility is verified on HA separately."""

import asyncio
import base64
from io import BytesIO
import importlib.util
import json
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from PIL import Image

ROOT = Path(__file__).parents[1] / "custom_components" / "ugso_rf_manager"
package = types.ModuleType("rf_test")
package.__path__ = [str(ROOT)]
sys.modules["rf_test"] = package


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / file)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


model = load("rf_test.model", "model.py")
const = load("rf_test.const", "const.py")


def module(name, **kwargs):
    mod = types.ModuleType(name)
    mod.__dict__.update(kwargs)
    sys.modules[name] = mod
    return mod


module("homeassistant")
def callback(fn):
    fn.test_loop_callback = True
    return fn

module("homeassistant.core", callback=callback)
module("homeassistant.components", mqtt=MagicMock(), panel_custom=MagicMock())
module("homeassistant.components.http", StaticPathConfig=MagicMock())
signals = MagicMock()
module("homeassistant.helpers")
module("homeassistant.helpers.dispatcher", async_dispatcher_send=signals, async_dispatcher_connect=MagicMock())
module("homeassistant.helpers.storage", Store=MagicMock())


class Entity:
    def __init__(self):
        pass

    def async_write_ha_state(self):
        self.writes = getattr(self, "writes", 0) + 1

    async def async_will_remove_from_hass(self):
        pass

    async def async_added_to_hass(self):
        pass

    def async_on_remove(self, callback):
        pass


module("homeassistant.helpers.entity", Entity=Entity, DeviceInfo=lambda **kw: kw)
module("homeassistant.components.binary_sensor", BinarySensorEntity=type("Binary", (Entity,), {}),
       BinarySensorDeviceClass=types.SimpleNamespace(MOTION="motion", DOOR="door", WINDOW="window"))
class RestoreEntity(Entity):
    async def async_get_last_state(self):
        return getattr(self, "last_state", None)
module("homeassistant.helpers.restore_state", RestoreEntity=RestoreEntity)
timers = []


def call_later(hass, delay, callback):
    timer = {"delay": delay, "callback": callback, "cancelled": False}
    timers.append(timer)
    def cancel():
        timer["cancelled"] = True
    return cancel


module("homeassistant.helpers.event", async_call_later=call_later)
runtime = load("rf_test.runtime", "__init__.py")
entity = load("rf_test.entity", "entity.py")
binary = load("rf_test.binary_sensor", "binary_sensor.py")


class EventBase(Entity):
    def _trigger_event(self, kind, attributes):
        self.events = getattr(self, "events", []) + [(kind, attributes)]


module("homeassistant.components.event", EventEntity=EventBase)
event = load("rf_test.event", "event.py")


class ImageBase(Entity):
    def __init__(self, hass):
        self.hass = hass


module("homeassistant.components.image", ImageEntity=ImageBase)
image_platform = load("rf_test.image", "image.py")

module("homeassistant.components.websocket_api", websocket_command=lambda schema: lambda f:f,
       async_response=lambda f:f, async_register_command=MagicMock())
sys.modules["homeassistant.components"].websocket_api = sys.modules["homeassistant.components.websocket_api"]
module("homeassistant.config_entries", SOURCE_USER="user")
module("homeassistant.helpers.device_registry", async_get=MagicMock())
module("homeassistant.helpers.entity_registry", async_get=MagicMock())
module("paho");module("paho.mqtt")
module("paho.mqtt.client", topic_matches_sub=lambda sub,topic:sub==topic)
websocket = load("rf_test.websocket", "websocket.py")

SOURCE = model.source_config({"name": "Bridge", "topic": "tele/bridge/RESULT"})


def device(**overrides):
    return model.device_config({"name":"Test", "source_id":"one", "topic":"tele/bridge/RESULT",
                                "codes":["001abc"], **overrides})


class ParserTests(unittest.TestCase):
    def test_leading_zeros_and_case(self):
        self.assertEqual(model.code(" 001abc "), "001ABC")

    def test_repeated_code_same_source_second_is_valid(self):
        payload = '{"Time":"2026-12-26T14:00:00","RfReceived":{"Data":"001abc"}}'
        self.assertEqual(model.parse_packet(payload, SOURCE), model.parse_packet(payload, SOURCE))

    def test_optional_missing_time(self):
        self.assertIsNone(model.parse_packet('{"RfReceived":{"Data":"00"}}', SOURCE)["source_time"])

    def test_custom_path(self):
        s = model.source_config({"name":"Other", "topic":"rf/+/data", "code_path":"payload.code", "time_path":""})
        self.assertEqual(model.parse_packet('{"payload":{"code":"00ac"}}', s)["code"], "00AC")

    def test_rejects_bad_payloads(self):
        for value in ("", "{", "[]", '{"RfReceived":{"Data":true}}', '{"RfReceived":{"Data":{}}}', "x"*32769):
            with self.subTest(value=value[:50]), self.assertRaises(ValueError):
                model.parse_packet(value, SOURCE)

    def test_rejects_bad_sources(self):
        for topic in ("#", "+", "tele/foo#", "tele/#/x", "tele/a+b", "a\x00b"):
            with self.subTest(topic=topic), self.assertRaises(ValueError):
                model.source_config({"name":"Test", "topic":topic})

    def test_rejects_code_types(self):
        for value in (None, True, 1.5, {}, [], "", "x"*129):
            with self.subTest(value=value), self.assertRaises(ValueError):
                model.code(value)

    def test_device_limits(self):
        for values in ({"pulse":float("nan")}, {"pulse":0}, {"debounce":-1}, {"image":"../../x"}, {"topic":"tele/+/RESULT"}, {"codes":[]}, {"icon":"<img>"}, {"motion_duration":float("nan")}, {"motion_duration":0}, {"motion_duration":3601}, {"motion_enabled":"yes"}):
            with self.subTest(values=values), self.assertRaises(ValueError):
                device(**values)

    def test_motion_is_opt_in_and_ten_seconds_by_default(self):
        d=device()
        self.assertFalse(d["motion_enabled"])
        self.assertEqual(d["motion_duration"],10)
        self.assertEqual(device(motion_enabled=True,motion_duration=25)["motion_duration"],25)

    def test_burst_and_new_press_same_second(self):
        d=model.Debounce()
        self.assertTrue(d.accept("a",0,0.15))
        self.assertFalse(d.accept("a",0.05,0.15))
        self.assertFalse(d.accept("a",0.1,0.15))
        self.assertTrue(d.accept("a",0.3,0.15))
        self.assertTrue(d.accept("b",0.3,0.15))

    def test_zero_debounce_keeps_every_packet(self):
        d=model.Debounce()
        self.assertTrue(d.accept("a",0,0))
        self.assertTrue(d.accept("a",0,0))


class ImageTests(unittest.TestCase):
    @staticmethod
    def picture(fmt="PNG", color="red"):
        b=BytesIO(); Image.new("RGB",(8,8),color).save(b,format=fmt)
        return base64.b64encode(b.getvalue()).decode()

    def test_all_supported_formats(self):
        for fmt in ("PNG","JPEG","WEBP"):
            digest,mime,raw=model.validate_image(self.picture(fmt))
            self.assertEqual(len(digest),64)
            self.assertTrue(mime.startswith("image/"))
            self.assertTrue(raw)

    def test_content_dedup(self):
        a=model.validate_image(self.picture())
        self.assertEqual(a[0],model.validate_image(self.picture())[0])
        self.assertNotEqual(a[0],model.validate_image(self.picture(color="blue"))[0])

    def test_rejects_svg_and_invalid_and_large(self):
        for value in ("!bad!", base64.b64encode(b'<svg onload="alert(1)"/>').decode(), "a"*3_000_000):
            with self.subTest(value=value[:20]), self.assertRaises(ValueError):
                model.validate_image(value)


class RuntimeTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        signals.reset_mock(); timers.clear()
        self.manager=runtime.Manager(MagicMock())
        self.manager.entries={"one":types.SimpleNamespace(data=SOURCE),"two":types.SimpleNamespace(data=SOURCE)}
        self.manager.data["devices"]={"a":device(),"b":device(source_id="two")}

    def msg(self, code="001abc", retain=False, topic="tele/bridge/RESULT"):
        return types.SimpleNamespace(payload=json.dumps({"Time":"same-second", "RfReceived":{"Data":code}}), topic=topic, retain=retain)

    def test_retained_never_triggers(self):
        self.manager.receive("one",self.msg(retain=True))
        signals.assert_not_called()
        self.assertEqual(self.manager.stats["one"]["retained_ignored"],1)

    def test_source_isolation(self):
        self.manager.receive("one",self.msg())
        self.assertEqual(signals.call_args.args[1],f"{const.SIGNAL_PACKET}_a")
        self.assertEqual(signals.call_count,1)

    def test_topic_isolation(self):
        self.manager.receive("one",self.msg(topic="tele/different/RESULT"))
        signals.assert_not_called()

    def test_invalid_is_counted_not_raised(self):
        self.manager.receive("one",types.SimpleNamespace(payload="invalid",topic="tele/bridge/RESULT",retain=False))
        self.assertEqual(self.manager.stats["one"]["invalid"],1)

    def test_learn_only_opt_in_bounded(self):
        self.manager.receive("one",self.msg());self.assertEqual(len(self.manager.recent),0)
        self.manager.learn_until["one"]=float("inf")
        for _ in range(120):self.manager.receive("one",self.msg())
        self.assertEqual(len(self.manager.recent),100)
        self.assertNotIn("payload",self.manager.recent[0])

    def test_two_presses_same_sender_time(self):
        with patch.object(runtime,"monotonic",side_effect=[1.0,1.3]):
            self.manager.receive("one",self.msg());self.manager.receive("one",self.msg())
        self.assertTrue(all(call.args[-1] for call in signals.call_args_list))

    async def test_pulse_retrigger_and_unload(self):
        b=binary.RFImpulse(self.manager,"a");b.hass=self.manager.hass
        self.assertFalse(b._attr_is_on)
        b.packet({},True);first=timers[-1]
        self.assertTrue(b._attr_is_on);self.assertEqual(first["delay"],0.5)
        b.packet({},False);self.assertTrue(first["cancelled"])
        timers[-1]["callback"](None);self.assertFalse(b._attr_is_on)
        b.packet({},True);await b.async_will_remove_from_hass();self.assertTrue(timers[-1]["cancelled"])

    def test_delayed_receiver_copy_cannot_start_second_pulse(self):
        pulse=binary.RFImpulse(self.manager,"a");pulse.hass=self.manager.hass
        pulse.packet({},True);timers[-1]["callback"](None)
        count=len(timers);writes=pulse.writes
        pulse.packet({"receiver_duplicate":True},False)
        self.assertFalse(pulse._attr_is_on)
        self.assertEqual(len(timers),count);self.assertEqual(pulse.writes,writes)

    def test_receiver_copy_extends_only_active_pulse(self):
        pulse=binary.RFImpulse(self.manager,"a");pulse.hass=self.manager.hass
        pulse.packet({},True);first=timers[-1]
        pulse.packet({"receiver_duplicate":True},False)
        self.assertTrue(pulse._attr_is_on);self.assertTrue(first["cancelled"])
        self.assertEqual(len(timers),2)

    def test_receiver_copy_cannot_restart_finished_motion(self):
        self.manager.data["devices"]["a"]=device(motion_enabled=True)
        motion=binary.RFMotion(self.manager,"a");motion.hass=self.manager.hass
        motion.packet({},True);timers[-1]["callback"](None)
        count=len(timers);motion.packet({"receiver_duplicate":True},False)
        self.assertFalse(motion._attr_is_on);self.assertEqual(len(timers),count)

    async def test_mqtt_callback_runs_on_event_loop(self):
        hass=MagicMock();hass.data={const.DOMAIN:self.manager}
        hass.config_entries.async_forward_entry_setups=AsyncMock()
        entry=MagicMock();entry.entry_id="one";entry.data=SOURCE
        with patch.object(runtime.mqtt,"async_subscribe",new=AsyncMock()) as subscribe:
            await runtime.async_setup_entry(hass,entry)
            cb=subscribe.call_args.args[2]
            self.assertTrue(cb.test_loop_callback)
            cb(self.msg())
        self.assertEqual(signals.call_count,1)

    def test_event_independent_of_impulse(self):
        e=event.RFPress(self.manager,"a")
        p={"code":"00", "topic":"t", "source_time":"same", "received_at":"now"}
        e.packet(p,True);e.packet(p,False);e.packet(p,True)
        self.assertEqual(len(e.events),2)

    def test_image_callback_is_explicitly_event_loop_safe(self):
        i=image_platform.RFImage(self.manager,"a")
        self.assertTrue(i.config_changed.test_loop_callback)
        i.config_changed()
        self.assertEqual(i.writes,1)

    def test_image_change_updates_timestamp_and_content(self):
        i=image_platform.RFImage(self.manager,"a")
        old=i._attr_image_last_updated
        encoded=ImageTests.picture()
        uid,mime,raw=model.validate_image(encoded)
        self.manager.data["images"][uid]={"mime":mime,"data":encoded}
        self.manager.data["devices"]["a"]["image"]=uid
        i.config_changed()
        self.assertGreaterEqual(i._attr_image_last_updated,old)
        self.assertTrue(i.available);self.assertEqual(i.image(),raw)

    async def test_motion_retrigger_is_independent_of_short_pulse(self):
        self.manager.data["devices"]["a"]=device(motion_enabled=True)
        pulse=binary.RFImpulse(self.manager,"a");pulse.hass=self.manager.hass
        motion=binary.RFMotion(self.manager,"a");motion.hass=self.manager.hass
        pulse.packet({},True);pulse_timer=timers[-1]
        motion.packet({},True);first_motion_timer=timers[-1]
        self.assertEqual(pulse_timer["delay"],0.5)
        self.assertEqual(first_motion_timer["delay"],10)
        self.assertEqual(motion._attr_device_class,"motion")
        self.assertNotEqual(pulse._attr_unique_id,motion._attr_unique_id)
        pulse_timer["callback"](None)
        self.assertFalse(pulse._attr_is_on);self.assertTrue(motion._attr_is_on)
        motion.packet({},False)
        self.assertTrue(first_motion_timer["cancelled"])
        timers[-1]["callback"](None)
        self.assertFalse(motion._attr_is_on)
        motion.packet({},True);await motion.async_will_remove_from_hass()
        self.assertTrue(timers[-1]["cancelled"])

    def test_motion_duration_can_be_changed_without_changing_id(self):
        self.manager.data["devices"]["a"]=device(motion_enabled=True,motion_duration=25)
        motion=binary.RFMotion(self.manager,"a");motion.hass=self.manager.hass
        motion.packet({},True)
        self.assertEqual(timers[-1]["delay"],25)
        self.assertEqual(motion._attr_unique_id,"a_motion")

    def test_motion_entities_are_only_added_when_enabled(self):
        self.manager.data["devices"]["a"]=device(motion_enabled=True)
        hass=MagicMock();hass.data={const.DOMAIN:self.manager}
        entry=MagicMock();entry.entry_id="one"
        added=MagicMock()
        entity.setup_entities(hass,entry,added,binary.RFMotion,lambda d:d.get("motion_enabled",False))
        added.assert_called_once()
        self.assertEqual(added.call_args.args[0][0]._attr_unique_id,"a_motion")


class MultiReceiverTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        signals.reset_mock()
        self.manager=runtime.Manager(MagicMock())
        self.manager.entries={"one":types.SimpleNamespace(data=SOURCE),"two":types.SimpleNamespace(data=SOURCE)}
        self.multi=device(multi_source=True,receivers=[{"source_id":"two","topic":"tele/bridge/RESULT"}],debounce=0)
        self.manager.data["devices"]["a"]=self.multi

    def msg(self, code="001ABC",topic="tele/bridge/RESULT"):
        return types.SimpleNamespace(topic=topic,retain=False,payload=json.dumps({"RfReceived":{"Data":code}}))

    def test_explicit_opt_in_and_concrete_topics(self):
        self.assertNotIn("multi_source",device())
        for extra in ({"multi_source":"yes"},{"receivers":[]},{"receivers":[{"source_id":"one","topic":"tele/bridge/RESULT"}]},
                      {"receivers":[{"source_id":"two","topic":"tele/+/RESULT"}]},{"multi_source":False},
                      {"receivers":[{"source_id":"two","topic":"tele/bridge/RESULT"}]*2}):
            with self.subTest(extra=extra),self.assertRaises(ValueError):
                device(**{**self.multi,**extra})

    def test_same_code_from_both_receivers_creates_one_event_even_without_debounce(self):
        with patch.object(runtime,"monotonic",side_effect=[1.0,1.1]):
            self.manager.receive("one",self.msg());self.manager.receive("two",self.msg())
        self.assertEqual([c.args[-1] for c in signals.call_args_list],[True,False])
        self.assertEqual(self.manager.stats["two"]["duplicate_receipts"],1)
        self.assertNotIn("receiver_duplicate",signals.call_args_list[0].args[2])
        self.assertTrue(signals.call_args_list[1].args[2]["receiver_duplicate"])

    def test_same_receiver_new_press_stays_independent(self):
        with patch.object(runtime,"monotonic",side_effect=[1.0,1.1]):
            self.manager.receive("one",self.msg());self.manager.receive("one",self.msg())
        self.assertTrue(all(c.args[-1] for c in signals.call_args_list))

    def test_other_receiver_after_window_is_new_press(self):
        with patch.object(runtime,"monotonic",side_effect=[1.0,1.51]):
            self.manager.receive("one",self.msg());self.manager.receive("two",self.msg())
        self.assertTrue(all(c.args[-1] for c in signals.call_args_list))

    def test_configured_window_catches_delayed_bridge_replicas(self):
        self.multi["duplicate_window"]=2.5
        with patch.object(runtime,"monotonic",side_effect=[1.0,2.8,3.5]):
            self.manager.receive("one",self.msg());self.manager.receive("two",self.msg());self.manager.receive("two",self.msg())
        self.assertEqual([c.args[-1] for c in signals.call_args_list],[True,False,True])

    def test_extended_window_keeps_same_receiver_events(self):
        self.multi["duplicate_window"]=2.5
        with patch.object(runtime,"monotonic",side_effect=[1.0,1.3]):
            self.manager.receive("one",self.msg());self.manager.receive("one",self.msg())
        self.assertEqual([c.args[-1] for c in signals.call_args_list],[True,True])

    def test_zero_disables_cross_receiver_filter(self):
        self.multi["duplicate_window"]=0
        with patch.object(runtime,"monotonic",side_effect=[1.0,1.0]):
            self.manager.receive("one",self.msg());self.manager.receive("two",self.msg())
        self.assertEqual([c.args[-1] for c in signals.call_args_list],[True,True])

    def test_window_validation_and_legacy_default(self):
        self.assertNotIn("duplicate_window",device())
        self.assertEqual(device(duplicate_window=2.5)["duplicate_window"],2.5)
        for value in (True,-1,10.1,float("nan"),float("inf")):
            with self.subTest(value=value),self.assertRaises(ValueError):
                device(duplicate_window=value)

    def test_delayed_open_copy_after_close_with_extended_window(self):
        self.manager.data["devices"]["a"]=device(**{**self.multi,"duplicate_window":2.5,"kind":"contact","codes":["001ABC","002ABC"],"open_code":"001ABC","closed_code":"002ABC"})
        with patch.object(runtime,"monotonic",side_effect=[1.0,1.5,2.8]):
            self.manager.receive("one",self.msg());self.manager.receive("one",self.msg("002ABC"));self.manager.receive("two",self.msg())
        self.assertEqual([c.args[2]["code"] for c in signals.call_args_list],["001ABC","002ABC"])

    def test_unselected_source_and_wrong_topic_never_match(self):
        self.manager.entries["three"]=types.SimpleNamespace(data=SOURCE)
        self.manager.receive("three",self.msg());self.manager.receive("two",self.msg(topic="tele/other/RESULT"))
        signals.assert_not_called()

    def test_delayed_open_copy_does_not_reopen_closed_contact(self):
        self.manager.data["devices"]["a"]=device(**{**self.multi,"kind":"contact","codes":["001ABC","002ABC"],"open_code":"001ABC","closed_code":"002ABC"})
        with patch.object(runtime,"monotonic",side_effect=[1.0,1.1,1.2]):
            self.manager.receive("one",self.msg());self.manager.receive("one",self.msg("002ABC"));self.manager.receive("two",self.msg())
        self.assertEqual([c.args[2]["code"] for c in signals.call_args_list],["001ABC","002ABC"])

    def test_missing_primary_cannot_drive_unloaded_entities(self):
        self.manager.entries.pop("one")
        self.manager.receive("two",self.msg());signals.assert_not_called()

    def test_forget_clears_only_one_device(self):
        dedup=model.ReceiverDedup()
        packet={"source_id":"one","topic":"t","code":"x"}
        dedup.duplicate("a",packet,1);dedup.duplicate("b",packet,1)
        dedup.forget("a")
        self.assertEqual(list(dedup.seen),[("b","x")])


class ContactTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        timers.clear()
        self.manager=runtime.Manager(MagicMock())
        self.config=device(kind="contact",codes=["001abc","002abc"],open_code="001abc",closed_code="002abc")
        self.manager.data["devices"]["contact"]=self.config
        self.contact=binary.RFContact(self.manager,"contact")
        self.contact.hass=self.manager.hass

    def test_strict_code_assignment(self):
        for extra in ({"closed_code":"001abc"},{"codes":["001abc"]},{"open_code":"003abc"},
                      {"contact_class":"motion"},{"motion_enabled":True},{"kind":"unknown"}):
            with self.subTest(extra=extra),self.assertRaises(ValueError):
                device(**{**self.config,**extra})

    def test_state_is_unknown_then_latched_without_timer(self):
        self.assertIsNone(self.contact._attr_is_on)
        self.contact.packet({"code":"001ABC"},True)
        self.assertTrue(self.contact._attr_is_on)
        self.contact.packet({"code":"002ABC"},False)
        self.assertFalse(self.contact._attr_is_on)
        self.contact.packet({"code":"other"},True)
        self.assertFalse(self.contact._attr_is_on)
        self.assertEqual(timers,[])

    async def test_restore_with_identical_mapping(self):
        self.contact.last_state=types.SimpleNamespace(state="on",attributes=self.contact.extra_state_attributes)
        await self.contact.async_added_to_hass()
        self.assertTrue(self.contact._attr_is_on)

    async def test_changed_mapping_does_not_restore_stale_state(self):
        self.contact.last_state=types.SimpleNamespace(state="off",attributes={"rf_contact_signature":"old"})
        await self.contact.async_added_to_hass()
        self.assertIsNone(self.contact._attr_is_on)

    def test_edit_mapping_invalidates_state_but_not_id(self):
        self.contact.packet({"code":"001ABC"},True)
        self.config["open_code"],self.config["closed_code"]=self.config["closed_code"],self.config["open_code"]
        self.contact.config_changed()
        self.assertIsNone(self.contact._attr_is_on)
        self.assertEqual(self.contact._attr_unique_id,"contact_contact")

    def test_metadata_edit_preserves_known_state(self):
        self.contact.packet({"code":"001ABC"},True)
        self.config["name"]="New name"
        self.contact.config_changed()
        self.assertTrue(self.contact._attr_is_on)

    def test_native_contact_classes(self):
        self.assertEqual(self.contact.device_class,"window")
        self.config["contact_class"]="door"
        self.assertEqual(self.contact.device_class,"door")

    async def test_platform_filters_existing_button_and_contact(self):
        self.manager.data["devices"]["button"]=device()
        hass=MagicMock();hass.data={const.DOMAIN:self.manager}
        entry=MagicMock();entry.entry_id="one";added=MagicMock()
        await binary.async_setup_entry(hass,entry,added)
        ids=[call.args[0][0]._attr_unique_id for call in added.call_args_list]
        self.assertEqual(set(ids),{"button_pulse","contact_contact"})
        added.reset_mock();await event.async_setup_entry(hass,entry,added)
        self.assertEqual(added.call_args.args[0][0]._attr_unique_id,"button_press")


class WebSocketTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.hass=MagicMock()
        async def executor(fn,*args):return fn(*args)
        self.hass.async_add_executor_job=executor
        self.manager=runtime.Manager(self.hass)
        self.manager.store.async_save=AsyncMock()
        self.manager.entries={"one":types.SimpleNamespace(data=SOURCE)}
        self.hass.data={const.DOMAIN:self.manager}

    async def test_admin_required_before_any_data(self):
        connection=MagicMock()
        connection.user=types.SimpleNamespace(is_admin=False)
        await websocket.command(self.hass,connection,{"id":1,"action":"state","data":{}})
        connection.send_result.assert_not_called()
        connection.send_error.assert_called_once_with(1,"unauthorized","Administrator erforderlich")

    async def test_missing_user_denied(self):
        connection=MagicMock();connection.user=None
        await websocket.command(self.hass,connection,{"id":1,"action":"state","data":{}})
        connection.send_result.assert_not_called()

    async def test_admin_state_success(self):
        connection=MagicMock();connection.user=types.SimpleNamespace(is_admin=True)
        self.manager.entries["one"].entry_id="one"
        await websocket.command(self.hass,connection,{"id":1,"action":"state","data":{}})
        connection.send_result.assert_called_once()
        connection.send_error.assert_not_called()

    async def test_learning_uses_saved_duration_and_expires(self):
        self.manager.entries["one"].data={**SOURCE,"learn_seconds":120}
        self.manager.entries["one"].entry_id="one"
        with patch.object(websocket,"monotonic",return_value=10):
            result=await websocket.execute(self.hass,self.manager,"learn",{"source_id":"one"})
        self.assertEqual(result["seconds"],120)
        with patch.object(websocket,"monotonic",return_value=129):
            state=await websocket.execute(self.hass,self.manager,"state",{})
        self.assertTrue(state["sources"][0]["learning"])
        self.assertEqual(state["sources"][0]["learn_remaining"],1)
        with patch.object(websocket,"monotonic",return_value=130):
            state=await websocket.execute(self.hass,self.manager,"state",{})
        self.assertFalse(state["sources"][0]["learning"])
        self.assertEqual(state["sources"][0]["learn_remaining"],0)
        with patch.object(runtime,"monotonic",return_value=130):
            self.manager.receive("one",types.SimpleNamespace(topic=SOURCE["topic"],retain=False,payload='{"RfReceived":{"Data":"001ABC"}}'))
        self.assertEqual(list(self.manager.recent),[])

    async def test_manual_learning_is_capped_and_can_stop(self):
        with patch.object(websocket,"monotonic",return_value=10):
            result=await websocket.execute(self.hass,self.manager,"learn",{"source_id":"one","manual":True,"duration_seconds":9999})
        self.assertEqual(result,{"seconds":600,"manual":True})
        self.assertEqual(self.manager.learn_until["one"],610)
        self.manager.entries["one"].entry_id="one"
        with patch.object(websocket,"monotonic",return_value=610):
            state=await websocket.execute(self.hass,self.manager,"state",{})
        self.assertFalse(state["sources"][0]["learning"])
        await websocket.execute(self.hass,self.manager,"learn",{"source_id":"one","enabled":False})
        self.assertEqual(self.manager.learn_until["one"],0)

    async def test_learning_input_validation_no_change_on_error(self):
        for value in (0,601,True,1.5,"60"):
            with self.subTest(value=value),self.assertRaises(ValueError):
                await websocket.execute(self.hass,self.manager,"learn",{"source_id":"one","duration_seconds":value})
        self.assertEqual(self.manager.learn_until,{})
        for data in ({"enabled":"yes"},{"manual":"yes"}):
            with self.assertRaises(ValueError):
                await websocket.execute(self.hass,self.manager,"learn",{"source_id":"one",**data})

    async def test_source_duration_validation_keeps_legacy_config(self):
        self.assertNotIn("learn_seconds",model.source_config(SOURCE))
        self.assertEqual(model.source_config({**SOURCE,"learn_seconds":600})["learn_seconds"],600)
        for value in (0,601,True,"60",1.5):
            with self.subTest(value=value),self.assertRaises(ValueError):
                model.source_config({**SOURCE,"learn_seconds":value})

    async def test_upload_dedup_and_used_image_guard(self):
        data={"name":"one.png","data":ImageTests.picture()}
        a=await websocket.execute(self.hass,self.manager,"image_upload",data)
        b=await websocket.execute(self.hass,self.manager,"image_upload",{**data,"name":"different-name.png"})
        self.assertFalse(a["duplicate"]);self.assertTrue(b["duplicate"])
        self.assertEqual(len(self.manager.data["images"]),1)
        self.manager.data["devices"]["a"]=device(image=a["id"])
        with self.assertRaises(ValueError):
            await websocket.execute(self.hass,self.manager,"image_delete",{"id":a["id"],"confirm":True})
        self.assertIn(a["id"],self.manager.data["images"])

    async def test_save_maintains_uuid_and_rejects_duplicate(self):
        self.manager.data["devices"]["stable"]=device()
        await websocket.execute(self.hass,self.manager,"device_save",{"id":"stable",**device(name="Renamed")})
        self.assertEqual(list(self.manager.data["devices"]),["stable"])
        with self.assertRaises(ValueError):
            await websocket.execute(self.hass,self.manager,"device_save",device(name="Duplicate"))

    async def test_failed_storage_rolls_back(self):
        self.manager.store.async_save.side_effect=OSError("disk full")
        with self.assertRaises(OSError):
            await websocket.execute(self.hass,self.manager,"device_save",device())
        self.assertEqual(self.manager.data["devices"],{})

    async def test_contact_keeps_existing_buttons_and_rejects_second_contact(self):
        self.manager.data["devices"]["existing"]=device()
        before=dict(self.manager.data["devices"]["existing"])
        contact=device(kind="contact",codes=["001abc","002abc"],open_code="001abc",closed_code="002abc")
        result=await websocket.execute(self.hass,self.manager,"device_save",contact)
        self.assertEqual(self.manager.data["devices"]["existing"],before)
        self.assertNotEqual(result["id"],"existing")
        with self.assertRaises(ValueError):
            await websocket.execute(self.hass,self.manager,"device_save",contact)
        with self.assertRaises(ValueError):
            await websocket.execute(self.hass,self.manager,"device_save",{**contact,"id":"existing"})

    async def test_state_does_not_expose_image_bytes(self):
        await websocket.execute(self.hass,self.manager,"image_upload",{"name":"a.png","data":ImageTests.picture()})
        self.manager.entries["one"].entry_id="one"
        state=await websocket.execute(self.hass,self.manager,"state",{})
        self.assertNotIn("data",state["images"][0])

    async def test_multi_receiver_save_keeps_uuid_and_checks_overlap(self):
        self.manager.entries["two"]=types.SimpleNamespace(data=SOURCE)
        self.manager.data["devices"]["existing"]=device()
        multi=device(multi_source=True,receivers=[{"source_id":"two","topic":SOURCE["topic"]}])
        await websocket.execute(self.hass,self.manager,"device_save",{"id":"existing",**multi})
        self.assertEqual(set(self.manager.data["devices"]),{"existing"})
        with self.assertRaises(ValueError):
            await websocket.execute(self.hass,self.manager,"device_save",device(source_id="two"))
        self.manager.entries.pop("two")
        with self.assertRaises(ValueError):
            await websocket.execute(self.hass,self.manager,"device_save",{"id":"existing",**multi})


if __name__ == "__main__":
    unittest.main()
