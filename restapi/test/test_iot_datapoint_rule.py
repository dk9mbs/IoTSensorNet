import datetime
import json
import unittest
from unittest import mock

from config import CONFIG
from core.plugin import Plugin, call_plugin
from services.plugin_api import PluginApi
from core.appinfo import AppInfo
from core.fetchxmlparser import FetchXmlParser, escape_xml_value
from services.database import DatabaseServices

import iot_lib_datapoint
import iot_datapoint_shelly
import iot_datapoint_pending_timeout

#
# Tests for docs/smarthome-datapoint-rule.md, stage 1 (iot_datapoint, switching
# a Shelly with target/actual value and ack_state). Needs a database with the
# current install.sql and the metadata cache (tools/metadata.py). No broker:
# api.mqtt.publish is replaced and records the messages.
#

PREFIX="test_iot_datapoint"
DEVICE=f"shellyplus1pm-{PREFIX}"

class TestIotDatapoint(unittest.TestCase):
    def setUp(self):
        AppInfo.init(__name__, CONFIG['default'])
        Plugin.register_api(PluginApi)
        session_id=AppInfo.login("root","password")
        self.context=AppInfo.create_context(session_id)

        self._cleanup()
        self._insert("iot_device", id=DEVICE, name=DEVICE, address="0.0.0.0", vendor_id=self._vendor_id())

        self.sent=[]
        self.publish_error=None
        patcher=mock.patch('services.plugin_api._Mqtt.publish', autospec=True, side_effect=self._publish)
        patcher.start()
        self.addCleanup(patcher.stop)

        self.light=self._insert("iot_datapoint", name=f"{PREFIX} Licht", capability="switch", device_id=DEVICE, channel="0")

    def tearDown(self):
        self._cleanup()
        AppInfo.save_context(self.context, True)
        AppInfo.logoff(self.context)

    def _publish(self, mqtt, topic, payload, retain=False, broker="default", qos=None):
        if self.publish_error!=None:
            raise self.publish_error
        self.sent.append({"topic": topic, "payload": json.loads(payload), "broker": broker})

    # --- database helpers ---

    def _exec(self, xml, fetch_mode=-1):
        return DatabaseServices.exec(FetchXmlParser(xml, self.context), self.context, fetch_mode=fetch_mode, run_as_system=True)

    def _fields(self, fields):
        return "".join(f'<field name="{k}" value="{escape_xml_value(v)}"/>' for k,v in fields.items())

    def _insert(self, table, **fields):
        rs=self._exec(f"""<restapi type="insert"><table name="{table}"/>
            <fields>{self._fields(fields)}</fields></restapi>""", fetch_mode=0)
        return rs.get_inserted_id()

    def _update(self, table, id, **fields):
        self._exec(f"""<restapi type="update"><table name="{table}"/>
            <fields>{self._fields(fields)}</fields>
            <filter><condition field="id" value="{escape_xml_value(id)}"/></filter></restapi>""")

    def _delete(self, table, field, value, operator="="):
        self._exec(f"""<restapi type="delete"><table name="{table}"/>
            <filter><condition field="{field}" value="{escape_xml_value(value)}" operator="{operator}"/></filter></restapi>""")

    # NULL comes back as "" and datetimes as ISO text (Recordset.get_result)
    def _get(self, id):
        rs=self._exec(f"""<restapi type="select"><table name="iot_datapoint"/>
            <filter><condition field="id" value="{escape_xml_value(id)}"/></filter></restapi>""", fetch_mode=1)
        return rs.get_result()

    def _vendor_id(self):
        rs=self._exec("""<restapi type="select"><table name="iot_device_vendor"/></restapi>""", fetch_mode=1)
        return rs.get_result()['id']

    def _cleanup(self):
        self._delete("iot_datapoint", "name", f"{PREFIX}%", "like")
        self._delete("iot_device_channel", "device_id", DEVICE)
        self._delete("iot_device", "id", DEVICE)

    # --- simulated device and UI ---

    def _ui_set_target(self, id, value):
        self._update("iot_datapoint", id, target_value=value)

    def _shelly_status(self, method="NotifyStatus", device=DEVICE, **switches):
        params={key.replace("_", ":"): value for key, value in switches.items()}
        data={"src": device, "dst": "iot_restapi/shelly/status", "method": method, "params": params}
        call_plugin(iot_datapoint_shelly.execute, self.context, {}, {"data": data, "topic": f"{device}/events/rpc"})

    def _set_ack(self, id, ack_state, seconds_ago):
        self._update("iot_datapoint", id, ack_state=ack_state,
            ack_on=datetime.datetime.now()-datetime.timedelta(seconds=seconds_ago))

    def _pending_timeout(self):
        call_plugin(iot_datapoint_pending_timeout.execute, self.context, {}, {"input": {}, "output": {}})

    # --- normalize_value ---

    def test_normalize_value(self):
        n=iot_lib_datapoint.normalize_value
        self.assertEqual(n("1.0000"), "1")
        self.assertEqual(n("58.40"), "58.4")
        self.assertEqual(n(0), "0")
        self.assertEqual(n(1.5), "1.5")
        self.assertEqual(n("-0.5000"), "-0.5")
        self.assertEqual(n(True), "on")
        self.assertEqual(n(False), "off")
        self.assertEqual(n("on"), "on")
        self.assertEqual(n(None), None)

    # --- target value (UI) ---

    def test_target_differs_sends_one_command_and_pending(self):
        self._update("iot_datapoint", self.light, actual_value="off")

        self._ui_set_target(self.light, "on")

        self.assertEqual(len(self.sent), 1)
        msg=self.sent[0]
        self.assertEqual(msg['topic'], f"{DEVICE}/rpc")
        self.assertEqual(msg['broker'], "smarthome")
        self.assertEqual(msg['payload']['method'], "Switch.Set")
        self.assertEqual(msg['payload']['params'], {"id": 0, "on": True})

        dp=self._get(self.light)
        self.assertEqual(dp['ack_state'], "pending")
        self.assertNotEqual(dp['ack_on'], "")
        self.assertNotEqual(dp['target_on'], "")

    def test_target_equal_to_actual_sends_nothing_and_ack(self):
        self._update("iot_datapoint", self.light, actual_value="on")

        self._ui_set_target(self.light, "on")

        self.assertEqual(self.sent, [])
        self.assertEqual(self._get(self.light)['ack_state'], "ack")

    def test_send_error_sets_nack(self):
        self.publish_error=RuntimeError("broker down")

        self._ui_set_target(self.light, "on")

        self.assertEqual(self._get(self.light)['ack_state'], "nack")

    def test_invalid_target_value_is_not_sent(self):
        self._ui_set_target(self.light, "maybe")

        self.assertEqual(self.sent, [])
        self.assertEqual(self._get(self.light)['ack_state'], "nack")

    def test_new_command_while_pending_restarts_waiting_time(self):
        self._update("iot_datapoint", self.light, actual_value="off", target_value="on")
        self._set_ack(self.light, "pending", 600)
        self.sent.clear()

        self._ui_set_target(self.light, "off")
        self._ui_set_target(self.light, "on")

        dp=self._get(self.light)
        self.assertEqual(dp['ack_state'], "pending")
        self.assertLess(datetime.datetime.now()-datetime.datetime.fromisoformat(dp['ack_on']), datetime.timedelta(seconds=60))
        self.assertEqual(len(self.sent), 1)

    # --- actual value (device) ---

    def test_set_actual_only_on_change(self):
        self.assertTrue(iot_lib_datapoint.set_actual(self._api(), {"device_id": DEVICE, "channel": "0"}, "on"))
        self.assertFalse(iot_lib_datapoint.set_actual(self._api(), {"device_id": DEVICE, "channel": "0"}, "on"))

    def test_actual_change_aligns_target_without_sending(self):
        self._shelly_status(switch_0={"id": 0, "output": True})

        dp=self._get(self.light)
        self.assertEqual(dp['actual_value'], "on")
        self.assertEqual(dp['target_value'], "on")
        self.assertEqual(dp['ack_state'], "ack")
        self.assertEqual(self.sent, [])

    def test_late_confirmation_after_nack_sets_ack(self):
        self._update("iot_datapoint", self.light, actual_value="off")
        self._ui_set_target(self.light, "on")
        self._set_ack(self.light, "nack", 120)

        self._shelly_status(switch_0={"id": 0, "output": True})

        self.assertEqual(self._get(self.light)['ack_state'], "ack")

    def test_number_without_needless_decimals(self):
        dp=self._insert("iot_datapoint", name=f"{PREFIX} Zahl", capability="contact", iob_state=f"{PREFIX}.state")
        iot_lib_datapoint.set_actual(self._api(), {"iob_state": f"{PREFIX}.state"}, "1.0000")
        self.assertEqual(self._get(dp)['actual_value'], "1")

    # --- Shelly status ---

    def test_shelly_status_other_channel_and_device_ignored(self):
        self._shelly_status(switch_1={"id": 1, "output": True})
        self._shelly_status(device=f"{DEVICE}-other", switch_0={"id": 0, "output": True})

        self.assertEqual(self._get(self.light)['actual_value'], "")

    def test_shelly_partial_status_without_output_does_nothing(self):
        self._update("iot_datapoint", self.light, actual_value="off")

        self._shelly_status(switch_0={"id": 0, "apower": 12.5})

        self.assertEqual(self._get(self.light)['actual_value'], "off")

    def test_shelly_full_status_and_other_methods(self):
        self._shelly_status(method="NotifyEvent", switch_0={"id": 0, "output": True})
        self.assertEqual(self._get(self.light)['actual_value'], "")

        self._shelly_status(method="NotifyFullStatus", switch_0={"id": 0, "output": False})
        self.assertEqual(self._get(self.light)['actual_value'], "off")

    # --- disabled ---

    def test_disabled_datapoint_is_not_updated_and_sends_nothing(self):
        self._update("iot_datapoint", self.light, is_enabled=0)

        self._shelly_status(switch_0={"id": 0, "output": True})
        self._ui_set_target(self.light, "on")

        dp=self._get(self.light)
        self.assertEqual(dp['actual_value'], "")
        self.assertEqual(dp['ack_state'], "")
        self.assertEqual(self.sent, [])

    def test_disabled_capability_has_no_effect(self):
        dp=self._insert("iot_datapoint", name=f"{PREFIX} Dimmer", capability="dimmer", device_id=DEVICE, channel="1")

        self._shelly_status(switch_1={"id": 1, "output": True})
        self._ui_set_target(dp, "on")

        row=self._get(dp)
        self.assertEqual(row['actual_value'], "")
        self.assertEqual(row['ack_state'], "")
        self.assertEqual(self.sent, [])

    # --- pending timeout ---

    def test_pending_timeout_old_pending_becomes_nack(self):
        young=self._insert("iot_datapoint", name=f"{PREFIX} Jung", capability="switch", device_id=DEVICE, channel="2")
        self._set_ack(self.light, "pending", 600)
        self._set_ack(young, "pending", 5)

        self._pending_timeout()

        self.assertEqual(self._get(self.light)['ack_state'], "nack")
        self.assertEqual(self._get(young)['ack_state'], "pending")
        self.assertEqual(self.sent, [])

    # --- flows 5.4 and 5.5 ---

    def test_flow_switch_over_ui(self):
        self._shelly_status(switch_0={"id": 0, "output": False})
        self.assertEqual(self._get(self.light)['ack_state'], "ack")

        self._ui_set_target(self.light, "on")
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(self._get(self.light)['ack_state'], "pending")

        self._shelly_status(switch_0={"id": 0, "output": True})
        dp=self._get(self.light)
        self.assertEqual((dp['target_value'], dp['actual_value'], dp['ack_state']), ("on", "on", "ack"))
        self.assertEqual(len(self.sent), 1)

        # status without change: nothing happens
        self._shelly_status(switch_0={"id": 0, "output": True})
        self.assertEqual(len(self.sent), 1)

    def test_flow_switch_in_shelly_app(self):
        self._shelly_status(switch_0={"id": 0, "output": False})
        self._shelly_status(switch_0={"id": 0, "output": True})

        dp=self._get(self.light)
        self.assertEqual((dp['target_value'], dp['actual_value'], dp['ack_state']), ("on", "on", "ack"))
        self.assertEqual(self.sent, [])

    def _api(self):
        from core.context import ContextProxy
        proxy=ContextProxy(self.context)
        return Plugin.create_api(self.context, proxy, {}, __name__)

if __name__ == '__main__':
    unittest.main()
