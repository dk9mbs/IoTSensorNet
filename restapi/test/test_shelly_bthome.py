import datetime
import unittest
import unittest.mock

import iot_lib_datapoint as datapoints
import iot_plugin_shelly_bthome
from config import CONFIG
from core.appinfo import AppInfo
from core.database import FetchXmlParser
from core.plugin import Plugin, call_plugin
from services.database import DatabaseServices
from services.plugin_api import PluginApi

MAC="0a:00:00:00:00:01"
WINDOW_OPEN="4400440164050000002d013f0000"
WINDOW_CLOSED="4400450164050000002d003f0000"

class TestShellyBTHome(unittest.TestCase):
    def setUp(self):
        AppInfo.init(__name__, CONFIG['default'])
        Plugin.register_api(PluginApi)
        self.context=AppInfo.create_context(AppInfo.login("root","password"))
        self._cleanup()

    def tearDown(self):
        self._cleanup()
        AppInfo.save_context(self.context, True)
        AppInfo.logoff(self.context)

    def _exec(self, fetch, fetch_mode=0):
        return DatabaseServices.exec(FetchXmlParser(fetch, self.context), self.context, run_as_system=True, fetch_mode=fetch_mode)

    def _insert(self, table, **values):
        fields="".join(f'<field name="{k}" value="{v}"/>' for k, v in values.items())
        self._exec(f'<restapi type="insert"><table name="{table}"/><fields>{fields}</fields></restapi>')

    def _cleanup(self):
        for table, field, value in (("iot_datapoint", "name", "BTHOMETEST%"), ("iot_sensor_data", "sensor_id", "BTHOMETEST%"),
                ("iot_sensor_routing", "external_sensor_id", f"{MAC}%"), ("iot_sensor", "id", "BTHOMETEST%"),
                ("iot_device", "id", MAC)):
            self._exec(f"""<restapi type="delete"><table name="{table}"/>
                <filter><condition field="{field}" value="{value}" operator="like"/></filter></restapi>""", fetch_mode=-1)

    def _select(self, table, field, value):
        return self._exec(f"""<restapi type="select"><table name="{table}"/>
            <filter><condition field="{field}" value="{value}"/></filter></restapi>""").get_result()

    def _send(self, payload, mac=MAC, src="shelly-test"):
        call_plugin(iot_plugin_shelly_bthome.execute, self.context, {}, {"topic": f"{src}/events/ble",
            "data": {"scriptVersion": "1.2", "src": src, "payload": payload,
                "srcBle": {"type": "SBDW-002C", "mac": mac, "rssi": -60}}})

    def _sensor(self, suffix, capability=None):
        sensor_id=f"BTHOMETEST_{suffix}"
        self._insert("iot_sensor", id=sensor_id, alias=sensor_id, description=sensor_id, unit="x")
        self._insert("iot_sensor_routing", internal_sensor_id=sensor_id, external_sensor_id=f"{MAC}.{suffix}", status_id=10)
        if capability!=None:
            self._insert("iot_datapoint", name=sensor_id, capability=capability, sensor_id=sensor_id, is_enabled=-1)
        return sensor_id

    def _values(self, sensor_id):
        return [float(row['sensor_value']) for row in self._select("iot_sensor_data", "sensor_id", sensor_id)]

    def test_contact(self):
        sensor_id=self._sensor("window", "contact")

        self._send(WINDOW_OPEN)
        self.assertEqual(self._select("iot_datapoint", "sensor_id", sensor_id)[0]['actual_value'], "open")

        self._send(WINDOW_CLOSED)
        self.assertEqual(self._select("iot_datapoint", "sensor_id", sensor_id)[0]['actual_value'], "closed")
        self.assertEqual(self._values(sensor_id), [1, 0])

    def test_motion_as_sensor(self):
        sensor_id=self._sensor("motion", "sensor")
        self._send("44000a016405803e002101")
        self.assertEqual(self._select("iot_datapoint", "sensor_id", sensor_id)[0]['actual_value'], "1")

    def test_temperature_uses_existing_routing(self):
        temp, hum=self._sensor("temp"), self._sensor("hum")
        self._send("4000ee01642e3a45e900", mac=MAC.upper())
        self.assertEqual((self._values(temp), self._values(hum)), ([23.3], [58]))

    def test_repetition_is_stored_once(self):
        sensor_id=self._sensor("window")
        self._send(WINDOW_OPEN)
        self._send(WINDOW_OPEN, src="other-gateway")
        self.assertEqual(self._values(sensor_id), [1])

    def test_unknown_device_gets_routing_only(self):
        for i in range(2):
            self._send(WINDOW_OPEN)
        rows=self._select("iot_sensor_routing", "external_sensor_id", f"{MAC}.window")
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]['internal_sensor_id'], rows[0]['status_id']), ("", 0))
        self.assertEqual(rows[0]['description'], "SBDW-002C über shelly-test")

    def test_disabled_routing(self):
        self._insert("iot_sensor_routing", internal_sensor_id="BTHOMETEST_X", external_sensor_id=f"{MAC}.window", status_id=20)
        self._send(WINDOW_OPEN)
        self.assertEqual(self._select("iot_sensor_data", "sensor_id", "BTHOMETEST_X"), [])

    # --- buttons ---

    def _button(self, channel):
        if self._select("iot_device", "id", MAC)==[]:
            self._insert("iot_device", id=MAC, name="BTHOMETEST", address="-", vendor_id="shelly")
        self._insert("iot_datapoint", name=f"BTHOMETEST_{channel}", capability="button", device_id=MAC, channel=channel, is_enabled=-1)

    def _press(self, packet_id, *events, src="shelly-test"):
        buttons="".join(f"3a{event:02x}" for event in events)
        before=self.events[:]
        self._send(f"4400{packet_id:02x}0164{buttons}", src=src)
        return self.events[len(before):]

    def _record_events(self):
        self.events=[]
        original=datapoints._update
        def update(api, id, values, *args, **kwargs):
            if 'last_event' in values:
                self.events.append(values['last_event'])
            return original(api, id, values, *args, **kwargs)
        patcher=unittest.mock.patch.object(datapoints, "_update", update)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_button_events(self):
        self._button("0")
        self._button("2")
        self._record_events()
        self.assertEqual(self._press(1, 1, 0, 0, 0), ["single_push"])
        self.assertEqual(self._press(2, 0, 0, 2, 0), ["double_push"])
        self.assertEqual(self._press(3, 4, 0, 3, 0), ["long_push", "triple_push"])
        self.assertEqual(self._select("iot_datapoint", "name", "BTHOMETEST_0")[0]['last_event'], "long_push")
        # hold, not pressed, button without datapoint
        self.assertEqual(self._press(4, 0xfe, 0, 0x80, 0), [])
        self.assertEqual(self._press(5, 0, 1, 0, 1), [])

    def test_button_repetition_and_second_press(self):
        self._button("0")
        self._record_events()
        self.assertEqual(self._press(255, 1, 0, 0, 0), ["single_push"])
        self.assertEqual(self._press(255, 1, 0, 0, 0), [])
        self.assertEqual(self._press(255, 1, 0, 0, 0, src="other-gateway"), [])
        # pressed again at once, the packet id starts again at 0
        self.assertEqual(self._press(0, 1, 0, 0, 0), ["single_push"])
        # late message of the other gateway
        self.assertEqual(self._press(255, 1, 0, 0, 0, src="other-gateway"), [])

    def test_button_same_packet_id_later(self):
        self._button("0")
        self._record_events()
        self._press(7, 1, 0, 0, 0)
        old=datetime.datetime.now()-datetime.timedelta(seconds=61)
        self._exec(f"""<restapi type="update"><table name="iot_datapoint"/><fields><field name="actual_on" value="{old}"/></fields>
            <filter><condition field="name" value="BTHOMETEST_0"/></filter></restapi>""", fetch_mode=-1)
        self.assertEqual(self._press(7, 1, 0, 0, 0), ["single_push"])

    def test_invalid_messages_are_ignored(self):
        self._send("41a47266c95f73")
        self._send("zz")
        self._send(WINDOW_OPEN, mac="' or 1=1")
        call_plugin(iot_plugin_shelly_bthome.execute, self.context, {}, {"topic": "x/events/ble", "data": []})
        self.assertEqual(self._select("iot_sensor_routing", "external_sensor_id", f"{MAC}.window"), [])

if __name__ == '__main__':
    unittest.main()
