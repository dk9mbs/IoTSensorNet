import datetime
import json
import unittest
from unittest import mock

from config import CONFIG
from core.plugin import Plugin, call_plugin
from services.plugin_api import PluginApi
import services.plugin_api
from core.appinfo import AppInfo
from core.fetchxmlparser import FetchXmlParser, escape_xml_value
from services.database import DatabaseServices

import iot_lib_datapoint
import iot_datapoint_shelly
import iot_datapoint_pending_timeout
import iot_rule_execute
import iot_plugin_xsense_sensor
import iot_datapoint_set
import iot_datapoint_delayed_target

#
# Tests for docs/smarthome-datapoint-rule.md, stage 1 (iot_datapoint, switching
# a Shelly with target/actual value and ack_state), stage 2 (iot_rule,
# buttons) and stage 3 (X-Sense smoke detectors over iot_sensor). Needs a database with the
# current install.sql and the metadata cache (tools/metadata.py). No broker:
# api.mqtt.publish is replaced and records the messages.
#

PREFIX="test_iot_datapoint"
DEVICE=f"shellyplus1pm-{PREFIX}"
XSENSE=f"SBS50{PREFIX}"

class TestIotDatapoint(unittest.TestCase):
    def setUp(self):
        AppInfo.init(__name__, CONFIG['default'])
        Plugin.register_api(PluginApi)
        session_id=AppInfo.login("root","password")
        self.context=AppInfo.create_context(session_id)

        self._cleanup()
        self._insert("iot_device", id=DEVICE, name=DEVICE, address="0.0.0.0", vendor_id=self._vendor_id())

        self.sent=[]
        self.states=[]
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
        # state for a dashboard (iot_datapoint_publish_state) on the broker default
        if broker=="default" and "/iot_datapoint/" in topic:
            self.states.append({"topic": topic, "payload": json.loads(payload) if payload else None, "retain": retain})
            return
        # only the smart home broker, not e.g. api_mqtt_endpoint of iot_sensor_data
        if broker!="smarthome":
            return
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
        self._delete("iot_rule", "name", f"{PREFIX}%", "like")
        self._delete("iot_datapoint", "name", f"{PREFIX}%", "like")
        self._delete("iot_datapoint", "sensor_id", f"{XSENSE}%", "like")
        self._delete("iot_sensor_data", "sensor_id", f"{XSENSE}%", "like")
        self._delete("iot_sensor_routing", "external_sensor_id", f"{XSENSE}%", "like")
        self._delete("iot_sensor", "id", f"{XSENSE}%", "like")
        self._delete("iot_device_channel", "device_id", DEVICE)
        self._delete("iot_device", "id", DEVICE)

    # --- simulated device and UI ---

    def _ui_set_target(self, id, value):
        self._update("iot_datapoint", id, target_value=value)

    def _shelly_status(self, method="NotifyStatus", device=DEVICE, **switches):
        params={key.replace("_", ":"): value for key, value in switches.items()}
        data={"src": device, "dst": "iot_restapi/shelly/status", "method": method, "params": params}
        call_plugin(iot_datapoint_shelly.execute, self.context, {}, {"data": data, "topic": f"{device}/events/rpc"})

    def _shelly_event(self, channel, event, device=DEVICE):
        data={"src": device, "dst": "iot_restapi/shelly/status", "method": "NotifyEvent",
            "params": {"ts": 1766170000.0, "events": [{"component": f"input:{channel}", "id": channel, "event": event, "ts": 1766170000.0}]}}
        call_plugin(iot_datapoint_shelly.execute, self.context, {}, {"data": data, "topic": f"{device}/events/rpc"})

    def _rule(self, trigger, trigger_value, action, action_value, sorting=100, **fields):
        return self._insert("iot_rule", name=f"{PREFIX} Regel {trigger}-{trigger_value}-{action}-{action_value}-{sorting}",
            trigger_datapoint_id=trigger, trigger_value=trigger_value, action_datapoint_id=action,
            action_value=action_value, sorting=sorting, **fields)

    def _execute_rules(self, **input):
        params={"input": input, "output": {}}
        call_plugin(iot_rule_execute.execute, self.context, {}, params)
        return params['output']['rules']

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

    # --- stage 2: rule engine ---

    def _button(self, channel="0"):
        return self._insert("iot_datapoint", name=f"{PREFIX} Taster {channel}", capability="button", device_id=DEVICE, channel=channel)

    def _second_light(self, name="Treppe", channel="1"):
        return self._insert("iot_datapoint", name=f"{PREFIX} {name}", capability="switch", device_id=DEVICE, channel=channel)

    def test_rule_engine_selects_by_trigger_and_value(self):
        stairs=self._second_light()
        hit=self._rule(self.light, "on", stairs, "on")
        self._rule(self.light, "off", stairs, "off")
        self._rule(stairs, "on", self.light, "off")

        self.assertEqual(self._execute_rules(datapoint_id=self.light, old="off", new="on"), [hit])
        self.assertEqual(self._get(stairs)['target_value'], "on")

    def test_rule_engine_toggle_from_actual_value(self):
        button=self._button()
        rule=self._rule(button, "single_push", self.light, "toggle")

        self._update("iot_datapoint", self.light, actual_value="on")
        self.assertEqual(self._execute_rules(datapoint_id=button, event="single_push"), [rule])
        self.assertEqual(self._get(self.light)['target_value'], "off")

    def test_rule_engine_sorting_and_disabled_rule(self):
        stairs=self._second_light()
        hall=self._second_light("Diele", "2")
        second=self._rule(self.light, "on", stairs, "on", sorting=20)
        first=self._rule(self.light, "on", hall, "on", sorting=10)
        self._rule(self.light, "on", hall, "off", sorting=30, is_enabled=0)

        self.assertEqual(self._execute_rules(datapoint_id=self.light, new="on"), [first, second])
        self.assertEqual(self._get(hall)['target_value'], "on")

    def test_rule_engine_skips_disabled_action_datapoint(self):
        stairs=self._second_light()
        self._update("iot_datapoint", stairs, is_enabled=0)
        self._rule(self.light, "on", stairs, "on")

        self.assertEqual(self._execute_rules(datapoint_id=self.light, new="on"), [])

    def test_rule_engine_numbers_match_without_decimals(self):
        sensor=self._insert("iot_datapoint", name=f"{PREFIX} Rauch", capability="sensor", iob_state=f"{PREFIX}.smoke")
        rule=self._rule(sensor, "1", self.light, "on")

        self.assertEqual(self._execute_rules(datapoint_id=sensor, old="0", new="1.0000"), [rule])

    # --- ack_state with an old state of the datapoint ---

    def test_ack_state_is_written_with_an_old_state(self):
        # the msgservice still sees ack while the UI request has written pending
        self._update("iot_datapoint", self.light, target_value="on", actual_value="on")
        # an update of only ack_state triggers no plugin
        self._update("iot_datapoint", self.light, ack_state="pending")
        self.assertEqual(self._get(self.light)['ack_state'], "pending")
        old=dict(self._get(self.light), ack_state="ack")

        iot_lib_datapoint.set_ack_state(self._api(), old, "ack")

        self.assertEqual(self._get(self.light)['ack_state'], "ack")

    # --- state for a dashboard (iot_datapoint_publish_state) ---

    def _states_of(self, id, kind="state"):
        return [m for m in self.states if m['topic'].endswith(f"/iot_datapoint/{kind}/{id}")]

    def test_state_follows_target_and_ack(self):
        self._shelly_status(switch_0={"id": 0, "output": False})
        self._ui_set_target(self.light, "on")
        last=self._states_of(self.light)[-1]
        self.assertTrue(last['retain'])
        self.assertRegex(last['topic'], r"^restapi/[^/]+/solution/iot/event/iot_datapoint/state/\d+$")
        self.assertEqual((last['payload']['target_value'], last['payload']['actual_value'], last['payload']['ack_state']), ("on", "off", "pending"))
        self.assertEqual(last['payload']['name'], f"{PREFIX} Licht")
        self.assertIs(last['payload']['is_enabled'], True)

        self._shelly_status(switch_0={"id": 0, "output": True})
        last=self._states_of(self.light)[-1]['payload']
        self.assertEqual((last['actual_value'], last['ack_state']), ("on", "ack"))

    def test_state_on_insert_and_delete(self):
        stairs=self._second_light()
        self.assertEqual(self._states_of(stairs)[-1]['payload']['id'], stairs)
        self.assertIsNone(self._states_of(stairs)[-1]['payload']['target_value'])

        self._delete("iot_datapoint", "id", stairs)
        last=self._states_of(stairs)[-1]
        self.assertIsNone(last['payload'])
        self.assertTrue(last['retain'])

    def test_state_on_nack_of_many_datapoints(self):
        stairs=self._second_light()
        self._set_ack(self.light, "pending", 600)
        self._set_ack(stairs, "pending", 600)
        self.states=[]

        self._pending_timeout()

        self.assertEqual(self._states_of(self.light)[-1]['payload']['ack_state'], "nack")
        self.assertEqual(self._states_of(stairs)[-1]['payload']['ack_state'], "nack")

    def test_event_of_button_without_retain(self):
        button=self._button("3")
        self.states=[]
        self._shelly_event(3, "single_push")

        events=self._states_of(button, "event")
        self.assertEqual(len(events), 1)
        self.assertFalse(events[0]['retain'])
        self.assertEqual(events[0]['payload']['event'], "single_push")
        self.assertEqual(self._states_of(button), [])

    # --- action iot_datapoint_set ---

    def _set(self, datapoint_id, value, ack=None):
        input={"datapoint_id": datapoint_id, "value": value}
        if ack!=None:
            input['ack']=ack
        params={"input": input, "output": {}}
        call_plugin(iot_datapoint_set.execute, self.context, {}, params)
        return params['output']

    def test_set_sends_without_ack(self):
        self._shelly_status(switch_0={"id": 0, "output": False})
        output=self._set(self.light, "on")

        self.assertEqual(len(self.sent), 1)
        self.assertEqual(self.sent[0]['payload']['params'], {"id": 0, "on": True})
        self.assertEqual((output['target_value'], output['actual_value'], output['ack_state'], output['sent']), ("on", "off", "pending", True))

    def test_set_with_ack_sends_nothing_and_runs_rules(self):
        stairs=self._second_light()
        self._rule(self.light, "on", stairs, "on")
        self._shelly_status(switch_0={"id": 0, "output": False}, switch_1={"id": 1, "output": False})

        output=self._set(self.light, "on", ack=True)

        self.assertEqual((output['target_value'], output['actual_value'], output['ack_state'], output['sent']), ("on", "on", "ack", False))
        # only the rule sends: the stairs, not the light itself
        self.assertEqual([m['payload']['params'] for m in self.sent], [{"id": 1, "on": True}])

    def test_set_with_ack_confirms_a_pending_target(self):
        self._shelly_status(switch_0={"id": 0, "output": True})
        self._set_ack(self.light, "nack", 600)
        self._update("iot_datapoint", self.light, target_value="on")
        self._set_ack(self.light, "nack", 600)

        self.assertEqual(self._set(self.light, "on", ack=True)['ack_state'], "ack")

    def test_set_toggle(self):
        self._shelly_status(switch_0={"id": 0, "output": True})
        self.assertEqual(self._set(self.light, "toggle")['target_value'], "off")

    def test_set_without_origin(self):
        variable=self._insert("iot_datapoint", name=f"{PREFIX} Automatik", capability="switch")
        self.assertEqual(self._set(variable, "on")['ack_state'], "nack")
        output=self._set(variable, "on", ack=True)
        self.assertEqual((output['actual_value'], output['ack_state'], output['sent']), ("on", "ack", False))
        self.assertEqual(self.sent, [])

    def test_set_rejects(self):
        sensor=self._sensor_datapoint()
        self.assertIn("switch", self._assert_rejected(self._set, sensor, "on"))
        self.assertIn("value", self._assert_rejected(self._set, self.light, "dim"))
        self.assertIn("ack", self._assert_rejected(self._set, self.light, "on", ack="yes"))
        self.assertIn("not found", self._assert_rejected(self._set, 999999999, "on"))
        self._update("iot_datapoint", self.light, is_enabled=0)
        self.assertIn("disabled", self._assert_rejected(self._set, self.light, "on"))

    # --- delayed target value (6.8) ---

    def _delayed(self):
        call_plugin(iot_datapoint_delayed_target.execute, self.context, {}, {"input": {}, "output": {}})

    def _set_input(self, **input):
        params={"input": input, "output": {}}
        call_plugin(iot_datapoint_set.execute, self.context, {}, params)
        return params['output']

    def _make_due(self, id):
        self._update("iot_datapoint", id, delayed_target_on=datetime.datetime.now()-datetime.timedelta(seconds=5))

    def _plan_of(self, id):
        dp=self._get(id)
        return dp['delayed_target_value'], dp['delayed_target_on']

    def _assert_planned(self, id, value, minutes):
        planned, planned_on=self._plan_of(id)
        self.assertEqual(planned, value)
        delta=datetime.datetime.fromisoformat(planned_on)-datetime.datetime.now()
        self.assertAlmostEqual(delta.total_seconds(), minutes*60, delta=10)

    def test_parse_delay(self):
        p=iot_lib_datapoint.parse_delay
        self.assertEqual((p(5), p("5"), p(525600)), (5, 5, 525600))
        for value in (None, "", 0, -1, 1.5, "1.5", True, "x", 525601, "9"*30):
            self.assertIsNone(p(value), value)

    def test_delayed_staircase_light(self):
        button=self._button("3")
        self._rule(button, "single_push", self.light, "on", delayed_action_value="off", delay=5)
        self._shelly_status(switch_0={"id": 0, "output": False})

        self._shelly_event(3, "single_push")
        self._shelly_status(switch_0={"id": 0, "output": True})
        # the confirmation of the device keeps the plan
        self._assert_planned(self.light, "off", 5)

        # not due: nothing happens
        self._delayed()
        self.assertEqual([m['payload']['params']['on'] for m in self.sent], [True])

        self._make_due(self.light)
        self._delayed()
        self.assertEqual([m['payload']['params']['on'] for m in self.sent], [True, False])
        self.assertEqual(self._get(self.light)['ack_state'], "pending")

        self._shelly_status(switch_0={"id": 0, "output": False})
        dp=self._get(self.light)
        self.assertEqual((dp['target_value'], dp['actual_value'], dp['ack_state']), ("off", "off", "ack"))
        self.assertEqual(self._plan_of(self.light), ("", ""))
        self._delayed()
        self.assertEqual(len(self.sent), 2)

    def test_delayed_push_again_restarts_the_time(self):
        button=self._button("3")
        self._rule(button, "single_push", self.light, "on", delayed_action_value="off", delay=5)
        self._shelly_event(3, "single_push")
        self._shelly_status(switch_0={"id": 0, "output": True})
        self._make_due(self.light)

        self._shelly_event(3, "single_push")

        self._assert_planned(self.light, "off", 5)
        self.assertEqual(len(self.sent), 1)

    def test_delayed_switch_on_without_action_value(self):
        button=self._button("3")
        self._rule(button, "single_push", self.light, None, delayed_action_value="on", delay=2)
        self._shelly_status(switch_0={"id": 0, "output": False})

        self._shelly_event(3, "single_push")
        self.assertEqual(self.sent, [])
        self.assertEqual(self._get(self.light)['target_value'], "off")
        self._assert_planned(self.light, "on", 2)

        self._make_due(self.light)
        self._delayed()
        self.assertEqual([m['payload']['params']['on'] for m in self.sent], [True])

    def test_delayed_plan_is_removed_by_a_command_without_plan(self):
        button=self._button("3")
        self._rule(button, "single_push", self.light, "on")
        self._shelly_status(switch_0={"id": 0, "output": True})

        # only target_value (UI, dashboard), also with the same value
        self._set_input(datapoint_id=self.light, delayed_target_value="off", delay=5)
        self._ui_set_target(self.light, "on")
        self.assertEqual(self._plan_of(self.light), ("", ""))

        # rule without delay
        self._set_input(datapoint_id=self.light, delayed_target_value="off", delay=5)
        self._shelly_event(3, "single_push")
        self.assertEqual(self._plan_of(self.light), ("", ""))

        # switched in the Shelly app
        self._set_input(datapoint_id=self.light, delayed_target_value="off", delay=5)
        self._shelly_status(switch_0={"id": 0, "output": False})
        self.assertEqual(self._plan_of(self.light), ("", ""))

    def test_delayed_unreachable_device_is_tried_again_and_nack(self):
        self._shelly_status(switch_0={"id": 0, "output": True})
        self._set_input(datapoint_id=self.light, delayed_target_value="off", delay=5)
        self._make_due(self.light)

        self._delayed()
        self._set_ack(self.light, "pending", 60)
        self._delayed()
        self._pending_timeout()
        self.assertEqual(self._get(self.light)['ack_state'], "nack")
        self._delayed()

        self.assertEqual([m['payload']['params']['on'] for m in self.sent], [False, False, False])
        self.assertEqual(self._get(self.light)['ack_state'], "nack")
        self.assertEqual(self._get(self.light)['delayed_target_value'], "off")

        self._shelly_status(switch_0={"id": 0, "output": False})
        self.assertEqual(self._get(self.light)['ack_state'], "ack")
        self.assertEqual(self._plan_of(self.light), ("", ""))

    def test_delayed_value_already_reached(self):
        self._shelly_status(switch_0={"id": 0, "output": False})
        self._set_input(datapoint_id=self.light, delayed_target_value="off", delay=5)
        self._make_due(self.light)

        self._delayed()

        self.assertEqual(self.sent, [])
        self.assertEqual(self._plan_of(self.light), ("", ""))

    def test_delayed_disabled_datapoint_and_datapoint_without_origin(self):
        variable=self._insert("iot_datapoint", name=f"{PREFIX} Automatik", capability="switch")
        self._set_input(datapoint_id=variable, value="on", ack=True, delayed_target_value="off", delay=5)
        self._assert_planned(variable, "off", 5)
        self._set_input(datapoint_id=self.light, delayed_target_value="on", delay=5)
        self._update("iot_datapoint", self.light, is_enabled=0)
        self._make_due(self.light)
        self._make_due(variable)

        self._delayed()

        self.assertEqual(self.sent, [])
        self.assertEqual(self._plan_of(self.light), ("", ""))
        self.assertEqual(self._get(self.light)['target_value'], "")
        self.assertEqual(self._plan_of(variable), ("", ""))
        self.assertEqual((self._get(variable)['target_value'], self._get(variable)['ack_state']), ("off", "nack"))

    def test_delayed_replaced_plan_is_not_executed(self):
        self._shelly_status(switch_0={"id": 0, "output": True})
        self._set_input(datapoint_id=self.light, delayed_target_value="off", delay=5)
        self._make_due(self.light)
        old=iot_lib_datapoint.read(self._api(), self.light)
        self._set_input(datapoint_id=self.light, delayed_target_value="off", delay=7)

        iot_lib_datapoint.execute_plan(self._api(), old, keep_plan=True)

        self._assert_planned(self.light, "off", 7)
        self.assertEqual(self._get(self.light)['target_value'], "on")
        self.assertEqual(self.sent, [])

    def test_delayed_rule_on_its_own_trigger(self):
        self._rule(self.light, "on", self.light, None, delayed_action_value="off", delay=30)
        self._shelly_status(switch_0={"id": 0, "output": False})
        self._shelly_status(switch_0={"id": 0, "output": True})
        self._assert_planned(self.light, "off", 30)

    def test_delayed_set_output_and_state(self):
        self._shelly_status(switch_0={"id": 0, "output": False})
        output=self._set_input(datapoint_id=self.light, value="on", delayed_target_value="off", delay=10)
        self.assertTrue(output['sent'])
        self.assertEqual((output['target_value'], output['delayed_target_value']), ("on", "off"))
        self._assert_planned(self.light, "off", 10)
        self.assertEqual(output['delayed_target_on'], self._get(self.light)['delayed_target_on'])
        self.assertEqual(self._states_of(self.light)[-1]['payload']['delayed_target_value'], "off")

        output=self._set_input(datapoint_id=self.light, value="on")
        self.assertIsNone(output['delayed_target_value'])
        self.assertIsNone(self._states_of(self.light)[-1]['payload']['delayed_target_on'])

    def test_delayed_set_rejects(self):
        r=lambda **input: self._assert_rejected(self._set_input, datapoint_id=self.light, **input)
        self.assertIn("Missing value", r())
        self.assertIn("together", r(value="on", delay=5))
        self.assertIn("together", r(value="on", delayed_target_value="off"))
        self.assertIn("delayed_target_value must", r(delayed_target_value="toggle", delay=5))
        self.assertIn("delay must", r(delayed_target_value="off", delay=0))
        self.assertIn("ack=true", r(delayed_target_value="off", delay=5, ack=True))

    def test_delayed_validate_rule(self):
        stairs=self._second_light()
        r=lambda value, **fields: self._assert_rejected(self._rule, self.light, "on", stairs, value, **fields)
        self.assertIn("Missing action_value", r(None))
        self.assertIn("together", r("on", delay=5))
        self.assertIn("together", r("on", delayed_action_value="off"))
        self.assertIn("delayed_action_value must", r("on", delayed_action_value="toggle", delay=5))
        self.assertIn("delay must", r("on", delayed_action_value="off", delay=0))

        rule=self._rule(self.light, "on", stairs, None, delayed_action_value="off", delay=5)
        # an update is checked with the stored values
        self.assertIn("Missing action_value", self._assert_rejected(self._update, "iot_rule", rule, delayed_action_value=None, delay=None))
        self._update("iot_rule", rule, action_value="on", delayed_action_value=None, delay=None)

    # --- origin action (own plugin) ---

    def _action_datapoint(self, action="iot_send_test"):
        return self._insert("iot_datapoint", name=f"{PREFIX} Fremdgerät", capability="switch", action=action)

    # only the send actions, every other action (e.g. iot_rule_execute) runs
    def _mock_action(self, side_effect):
        calls=[]
        original=services.plugin_api._Action.call
        def call(facade, name, input, required=True):
            if not name.startswith("iot_send_"):
                return original(facade, name, input, required)
            calls.append((name, input))
            return side_effect(name, input)
        patcher=mock.patch('services.plugin_api._Action.call', autospec=True, side_effect=call)
        patcher.start()
        self.addCleanup(patcher.stop)
        return calls

    def test_action_is_called_and_confirms_later(self):
        datapoint=self._action_datapoint()
        calls=self._mock_action(lambda name, input: {})

        self._ui_set_target(datapoint, "on")
        self.assertEqual(calls, [("iot_send_test", {"datapoint_id": datapoint, "value": "on"})])
        self.assertEqual(self._get(datapoint)['ack_state'], "pending")

        # the own plugin reports the feedback of its device
        self._set(datapoint, "on", ack=True)
        dp=self._get(datapoint)
        self.assertEqual((dp['actual_value'], dp['ack_state']), ("on", "ack"))

    def test_action_confirming_while_sending_stays_ack(self):
        datapoint=self._action_datapoint()
        self._mock_action(lambda name, input: self._set(input['datapoint_id'], input['value'], ack=True))

        self._ui_set_target(datapoint, "on")

        dp=self._get(datapoint)
        self.assertEqual((dp['actual_value'], dp['ack_state']), ("on", "ack"))

    def test_action_error_is_nack(self):
        datapoint=self._action_datapoint()
        def fail(name, input):
            raise RuntimeError("device offline")
        self._mock_action(fail)

        self._ui_set_target(datapoint, "on")
        self.assertEqual(self._get(datapoint)['ack_state'], "nack")

    def test_origin_validation(self):
        self.assertIn("iot_send_", self._assert_rejected(self._action_datapoint, "api_mcp_demo"))
        self.assertIn("at most one origin", self._assert_rejected(self._insert, "iot_datapoint",
            name=f"{PREFIX} Doppelt", capability="switch", iob_state=f"{PREFIX}.x", action="iot_send_test"))
        # an update is checked with the stored origin
        self.assertIn("at most one origin", self._assert_rejected(self._update, "iot_datapoint", self.light, action="iot_send_test"))
        self._update("iot_datapoint", self.light, name=f"{PREFIX} Licht")

    # --- condition of a rule ---

    def _brightness(self, value):
        sensor=self._insert("iot_datapoint", name=f"{PREFIX} Helligkeit", capability="sensor", iob_state=f"{PREFIX}.lux")
        self._update("iot_datapoint", sensor, actual_value=value)
        return sensor

    def test_rule_condition_equal(self):
        button=self._button()
        stairs=self._second_light()
        rule=self._rule(button, "single_push", self.light, "on", condition_datapoint_id=stairs, condition_value="on")

        self._update("iot_datapoint", stairs, actual_value="off")
        self.assertEqual(self._execute_rules(datapoint_id=button, event="single_push"), [])
        self.assertEqual(self._get(self.light)['target_value'], "")

        self._update("iot_datapoint", stairs, actual_value="on")
        self.assertEqual(self._execute_rules(datapoint_id=button, event="single_push"), [rule])
        self.assertEqual(self._get(self.light)['target_value'], "on")

    def test_rule_condition_not_equal(self):
        button=self._button()
        stairs=self._second_light()
        rule=self._rule(button, "single_push", self.light, "on", condition_datapoint_id=stairs, condition_operator="!=", condition_value="on")

        self._update("iot_datapoint", stairs, actual_value="on")
        self.assertEqual(self._execute_rules(datapoint_id=button, event="single_push"), [])
        self._update("iot_datapoint", stairs, actual_value="off")
        self.assertEqual(self._execute_rules(datapoint_id=button, event="single_push"), [rule])

    def test_rule_condition_less_and_greater_compare_numbers(self):
        button=self._button()
        sensor=self._brightness("9.5")
        dark=self._rule(button, "single_push", self.light, "on", condition_datapoint_id=sensor, condition_operator="<", condition_value="50")
        self._rule(button, "single_push", self.light, "off", sorting=200, condition_datapoint_id=sensor, condition_operator=">", condition_value="100")

        # 9.5 < 50 as number, as text it would be greater
        self.assertEqual(self._execute_rules(datapoint_id=button, event="single_push"), [dark])

    def test_rule_condition_without_actual_value_or_disabled(self):
        button=self._button()
        sensor=self._brightness("")
        self._rule(button, "single_push", self.light, "on", condition_datapoint_id=sensor, condition_operator="<", condition_value="50")
        self.assertEqual(self._execute_rules(datapoint_id=button, event="single_push"), [])

        self._update("iot_datapoint", sensor, actual_value="10", is_enabled=0)
        self.assertEqual(self._execute_rules(datapoint_id=button, event="single_push"), [])

    def test_validate_condition(self):
        button=self._button()
        stairs=self._second_light()
        sensor=self._brightness("10")
        self.assertIn("Missing condition_value", self._assert_rejected(self._rule, button, "single_push", self.light, "on", condition_datapoint_id=stairs))
        self.assertIn("need a condition_datapoint_id", self._assert_rejected(self._rule, button, "single_push", self.light, "on", condition_value="on"))
        self.assertIn("condition_operator must", self._assert_rejected(self._rule, button, "single_push", self.light, "on", condition_datapoint_id=stairs, condition_operator="~", condition_value="on"))
        self.assertIn("condition_value for switch", self._assert_rejected(self._rule, button, "single_push", self.light, "on", condition_datapoint_id=stairs, condition_value="1"))
        self.assertIn("capability sensor", self._assert_rejected(self._rule, button, "single_push", self.light, "on", condition_datapoint_id=stairs, condition_operator="<", condition_value="1"))
        self.assertIn("number", self._assert_rejected(self._rule, button, "single_push", self.light, "on", condition_datapoint_id=sensor, condition_operator=">", condition_value="hell"))
        self.assertIn("button", self._assert_rejected(self._rule, stairs, "on", self.light, "on", condition_datapoint_id=button, condition_value="single_push"))

        rule=self._rule(button, "single_push", self.light, "on", condition_datapoint_id=sensor, condition_operator="<", condition_value="50.5")
        # an update is checked with the stored condition, removing it is allowed
        self.assertIn("capability sensor", self._assert_rejected(self._update, "iot_rule", rule, condition_datapoint_id=stairs))
        self._update("iot_rule", rule, condition_datapoint_id=None, condition_operator=None, condition_value=None)

    # --- stage 2: flows ---

    def test_switch_and_button_on_the_same_channel(self):
        button=self._button("0")
        self._rule(button, "single_push", self.light, "toggle")

        self._shelly_status(switch_0={"id": 0, "output": False})
        self._shelly_event(0, "single_push")

        self.assertEqual(self._get(button)['last_event'], "single_push")
        self.assertEqual(self._get(button)['actual_value'], "")
        self.assertEqual(self._get(self.light)['actual_value'], "off")
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(self.sent[0]['payload']['params'], {"id": 0, "on": True})

    def test_flow_button_toggles_light_twice(self):
        button=self._button("3")
        self._rule(button, "single_push", self.light, "toggle")
        self._shelly_status(switch_0={"id": 0, "output": False})

        self._shelly_event(3, "single_push")
        self.assertEqual(self._get(self.light)['ack_state'], "pending")
        self._shelly_status(switch_0={"id": 0, "output": True})
        self.assertEqual(self._get(self.light)['ack_state'], "ack")

        # the same event again triggers again
        self._shelly_event(3, "single_push")
        self._shelly_status(switch_0={"id": 0, "output": False})

        self.assertEqual([m['payload']['params']['on'] for m in self.sent], [True, False])
        dp=self._get(self.light)
        self.assertEqual((dp['target_value'], dp['actual_value'], dp['ack_state']), ("off", "off", "ack"))

    def test_flow_other_event_does_not_match(self):
        button=self._button("3")
        self._rule(button, "single_push", self.light, "toggle")

        self._shelly_event(3, "long_push")

        self.assertEqual(self.sent, [])

    def test_flow_light_follows_light_from_app_and_ui(self):
        stairs=self._second_light()
        self._rule(self.light, "on", stairs, "on")
        self._shelly_status(switch_0={"id": 0, "output": False}, switch_1={"id": 1, "output": False})

        # switched on in the Shelly app: the stairs follow
        self._shelly_status(switch_0={"id": 0, "output": True})
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(self.sent[0]['payload']['params'], {"id": 1, "on": True})
        self.assertEqual(self._get(stairs)['ack_state'], "pending")

        # status without change triggers no rule
        self._shelly_status(switch_0={"id": 0, "output": True})
        self.assertEqual(len(self.sent), 1)

        # off and on again over the UI: the rule runs only after the confirmation
        self._shelly_status(switch_0={"id": 0, "output": False}, switch_1={"id": 1, "output": False})
        self._ui_set_target(self.light, "on")
        self.assertEqual(len(self.sent), 2)
        self._shelly_status(switch_0={"id": 0, "output": True})
        self.assertEqual(len(self.sent), 3)
        self.assertEqual(self.sent[2]['payload']['params'], {"id": 1, "on": True})

    def test_rules_in_a_circle_end(self):
        stairs=self._second_light()
        self._rule(self.light, "on", stairs, "on")
        self._rule(stairs, "on", self.light, "on")
        self._shelly_status(switch_0={"id": 0, "output": False}, switch_1={"id": 1, "output": False})

        self._shelly_status(switch_0={"id": 0, "output": True})
        self._shelly_status(switch_1={"id": 1, "output": True})

        self.assertEqual(len(self.sent), 1)

    # --- stage 2: iot_rule_validate ---

    def _assert_rejected(self, fn, *args, **kwargs):
        with self.assertRaises(Exception) as ctx:
            fn(*args, **kwargs)
        return str(ctx.exception)

    def test_validate_rejects_invalid_action_value(self):
        stairs=self._second_light()
        self.assertIn("action_value", self._assert_rejected(self._rule, self.light, "on", stairs, "dim"))

    def test_validate_rejects_same_datapoint(self):
        self.assertIn("differ", self._assert_rejected(self._rule, self.light, "on", self.light, "off"))

    def test_validate_rejects_action_without_switch(self):
        button=self._button()
        self.assertIn("switch", self._assert_rejected(self._rule, self.light, "on", button, "on"))

    def test_validate_update_checks_stored_values(self):
        stairs=self._second_light()
        rule=self._rule(self.light, "on", stairs, "on")

        self._update("iot_rule", rule, action_value="toggle")
        self.assertIn("differ", self._assert_rejected(self._update, "iot_rule", rule, action_datapoint_id=self.light))
        # an update without rule fields is not checked
        self._update("iot_rule", rule, sorting=5)

    def _sensor_datapoint(self):
        return self._insert("iot_datapoint", name=f"{PREFIX} Sensor", capability="sensor", device_id=DEVICE, channel="5")

    def test_validate_trigger_value_of_switch(self):
        stairs=self._second_light()
        self.assertIn("trigger_value", self._assert_rejected(self._rule, self.light, "single_push", stairs, "on"))
        self._rule(self.light, "off", stairs, "off")

    def test_validate_trigger_value_of_button(self):
        button=self._button()
        self.assertIn("trigger_value", self._assert_rejected(self._rule, button, "on", self.light, "on"))
        for event in ("single_push", "double_push", "long_push"):
            self._rule(button, event, self.light, "toggle")

    def test_validate_trigger_value_of_sensor(self):
        sensor=self._sensor_datapoint()
        self.assertIn("number", self._assert_rejected(self._rule, sensor, "on", self.light, "on"))
        self.assertIn("written as 1", self._assert_rejected(self._rule, sensor, "1.0", self.light, "on"))
        self._rule(sensor, "1", self.light, "on")
        self._rule(sensor, "58.4", self.light, "off")

    def test_validate_update_checks_trigger_value(self):
        button=self._button()
        rule=self._rule(button, "single_push", self.light, "toggle")
        # a new trigger datapoint is checked against the stored trigger_value
        self.assertIn("trigger_value", self._assert_rejected(self._update, "iot_rule", rule, trigger_datapoint_id=self._second_light()))
        self.assertIn("trigger_value", self._assert_rejected(self._update, "iot_rule", rule, trigger_value="on"))

    # --- datapoint linked to a device channel ---

    def _channel(self, channel, name="Kanal"):
        return self._insert("iot_device_channel", name=f"{PREFIX} {name} {channel}", device_id=DEVICE, channel=channel)

    def test_device_channel_sets_origin(self):
        channel=self._channel("2")
        button=self._insert("iot_datapoint", name=f"{PREFIX} Taster ueber Kanal", capability="button", device_channel_id=channel)

        dp=self._get(button)
        self.assertEqual((dp['device_id'], dp['channel']), (DEVICE, "2"))

        # the Shelly event reaches the datapoint over device_id + channel
        self._shelly_event(2, "single_push")
        self.assertEqual(self._get(button)['last_event'], "single_push")

    def test_device_channel_unknown_is_rejected(self):
        self.assertIn("not found", self._assert_rejected(self._insert, "iot_datapoint",
            name=f"{PREFIX} Taster ohne Kanal", capability="button", device_channel_id=-1))

    def test_device_channel_change_of_datapoint(self):
        button=self._insert("iot_datapoint", name=f"{PREFIX} Taster wechselt", capability="button", device_channel_id=self._channel("1"))
        self._update("iot_datapoint", button, device_channel_id=self._channel("3"))
        self.assertEqual(self._get(button)['channel'], "3")

    def test_device_channel_change_is_copied_to_datapoints(self):
        channel=self._channel("1")
        button=self._insert("iot_datapoint", name=f"{PREFIX} Taster folgt", capability="button", device_channel_id=channel)
        switch=self._insert("iot_datapoint", name=f"{PREFIX} Schalter folgt", capability="switch", device_channel_id=channel)

        # a new name changes nothing, a new channel number reaches both datapoints
        self._update("iot_device_channel", channel, name=f"{PREFIX} umbenannt")
        self.assertEqual(self._get(button)['channel'], "1")
        self._update("iot_device_channel", channel, channel="3")
        self.assertEqual((self._get(button)['channel'], self._get(switch)['channel']), ("3", "3"))

    def test_datapoint_without_device_channel_unchanged(self):
        # origin entered directly (e.g. by tests or the API) still works
        self.assertEqual((self._get(self.light)['device_id'], self._get(self.light)['channel']), (DEVICE, "0"))
        self._update("iot_datapoint", self.light, name=f"{PREFIX} Licht neu")
        self.assertEqual(self._get(self.light)['channel'], "0")

    # --- stage 3: X-Sense ---

    def _xsense(self, detector, sensor, kind, payload):
        unique_id=f"{XSENSE}_{detector}_{sensor}"
        topic=f"homeassistant/binary_sensor/{XSENSE}_{detector}/{unique_id}/{kind}"
        call_plugin(iot_plugin_xsense_sensor.execute, self.context, {}, {"data": payload, "topic": topic})
        return unique_id

    def _xsense_config(self, detector="00000008", sensor="smokealarm", name="Smoke Status"):
        return self._xsense(detector, sensor, "config", {"name": name, "unique_id": f"{XSENSE}_{detector}_{sensor}",
            "state_topic": "...", "device_class": "smoke", "payload_on": "Detected", "payload_off": "Cleared",
            "device": {"name": f"{PREFIX} Melder({detector})", "model": "XS01-M"}})

    def _xsense_state(self, status, detector="00000008", sensor="smokealarm"):
        return self._xsense(detector, sensor, "state", {"status": status})

    def _select(self, table, field, value):
        rs=self._exec(f"""<restapi type="select"><table name="{table}"/>
            <filter><condition field="{field}" value="{escape_xml_value(value)}"/></filter></restapi>""", fetch_mode=0)
        return rs.get_result()

    def _datapoint_of(self, sensor_id):
        rows=self._select("iot_datapoint", "sensor_id", sensor_id)
        return rows[0] if rows else None

    def test_xsense_config_creates_sensor_and_datapoint(self):
        sensor_id=self._xsense_config()

        sensor=self._select("iot_sensor", "id", sensor_id)[0]
        self.assertEqual(sensor['alias'], sensor_id)
        self.assertEqual(sensor['description'], f"{PREFIX} Melder(00000008) Smoke Status")
        self.assertEqual(sensor['unit'], "status")
        self.assertEqual(sensor['store_max_interval_sec'], 3600)
        self.assertEqual(sensor['watchdog_warning_sec'], 7200)
        self.assertEqual(sensor['notify'], -1)
        self.assertEqual((float(sensor['min_value']), float(sensor['max_value'])), (0, 0))

        dp=self._datapoint_of(sensor_id)
        self.assertEqual(dp['name'], f"{PREFIX} Melder(00000008) Smoke Status")
        self.assertEqual(dp['capability'], "sensor")
        self.assertEqual(dp['is_enabled'], -1)

    def test_xsense_online_sensor_is_normal_at_1(self):
        sensor_id=self._xsense_config(sensor="online", name="Online Status")
        sensor=self._select("iot_sensor", "id", sensor_id)[0]
        self.assertEqual((float(sensor['min_value']), float(sensor['max_value'])), (1, 1))

    def test_xsense_config_again_keeps_existing_rows(self):
        sensor_id=self._xsense_config()
        dp=self._datapoint_of(sensor_id)
        self._update("iot_datapoint", dp['id'], name=f"{PREFIX} Rauch Flur")

        self._xsense_config()

        self.assertEqual(len(self._select("iot_datapoint", "sensor_id", sensor_id)), 1)
        self.assertEqual(self._datapoint_of(sensor_id)['name'], f"{PREFIX} Rauch Flur")

    def test_xsense_state_writes_value_into_datapoint(self):
        sensor_id=self._xsense_config()

        self._xsense_state("Detected")
        self.assertEqual(self._datapoint_of(sensor_id)['actual_value'], "1")
        self.assertEqual(self._select("iot_sensor", "id", sensor_id)[0]['last_value'], "1.0000")
        values=[row['sensor_value'] for row in self._select("iot_sensor_data", "sensor_id", sensor_id)]
        self.assertIn("1.0000", values)

        self._xsense_state("Cleared")
        self.assertEqual(self._datapoint_of(sensor_id)['actual_value'], "0")

    def test_xsense_values_of_all_sensors(self):
        cases=[("smokefault", "Fault", "1"), ("battery", "Normal", "0"), ("lifeend", "EOL", "1"), ("online", "Offline", "0")]
        for sensor, status, expected in cases:
            sensor_id=self._xsense_config(sensor=sensor, name=sensor)
            self._xsense_state(status, sensor=sensor)
            self.assertEqual(self._datapoint_of(sensor_id)['actual_value'], expected, sensor)

    def test_xsense_state_before_config(self):
        sensor_id=self._xsense_state("Cleared")

        sensor=self._select("iot_sensor", "id", sensor_id)[0]
        self.assertEqual(sensor['description'], sensor_id)
        self.assertEqual(sensor['store_max_interval_sec'], 3600)
        self.assertEqual(sensor['watchdog_warning_sec'], 7200)
        self.assertEqual(sensor['last_value'], "0.0000")
        routing=self._select("iot_sensor_routing", "external_sensor_id", sensor_id)[0]
        self.assertEqual(routing['internal_sensor_id'], sensor_id)

        self._xsense_config()

        self.assertEqual(self._select("iot_sensor", "id", sensor_id)[0]['description'], f"{PREFIX} Melder(00000008) Smoke Status")
        self.assertEqual(self._datapoint_of(sensor_id)['actual_value'], "0")

        self._xsense_state("Detected")
        self.assertEqual(self._datapoint_of(sensor_id)['actual_value'], "1")

    def test_xsense_unknown_status_is_skipped(self):
        sensor_id=self._xsense_config()

        self._xsense_state("Smoldering")

        self.assertEqual(self._select("iot_sensor_data", "sensor_id", sensor_id), [])
        self.assertEqual(self._datapoint_of(sensor_id)['actual_value'], "")

    def test_xsense_name_collision_gets_the_id(self):
        self._insert("iot_datapoint", name=f"{PREFIX} Melder(00000008) Smoke Status", capability="contact", iob_state=f"{PREFIX}.x")

        sensor_id=self._xsense_config()

        self.assertIn(sensor_id, self._datapoint_of(sensor_id)['name'])

    def test_xsense_smoke_triggers_rule(self):
        sensor_id=self._xsense_config()
        self._xsense_state("Cleared")
        self._rule(self._datapoint_of(sensor_id)['id'], "1", self.light, "on")
        self._shelly_status(switch_0={"id": 0, "output": False})

        self._xsense_state("Detected")

        self.assertEqual(len(self.sent), 1)
        self.assertEqual(self.sent[0]['payload']['params'], {"id": 0, "on": True})

    def _api(self):
        from core.context import ContextProxy
        proxy=ContextProxy(self.context)
        return Plugin.create_api(self.context, proxy, {}, __name__)

if __name__ == '__main__':
    unittest.main()
