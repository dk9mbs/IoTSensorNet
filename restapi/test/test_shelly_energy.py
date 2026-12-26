import datetime
import time
import unittest

import iot_plugin_shelly_energy
from config import CONFIG
from core.appinfo import AppInfo
from core.database import FetchXmlParser
from core.plugin import Plugin, call_plugin
from services.database import DatabaseServices
from services.plugin_api import PluginApi

DEVICE="ENERGYTEST-shelly"
SENSOR="ENERGYTEST_KWh"
# full hour yesterday
HOUR=int(time.time()//3600*3600)-86400

class TestShellyEnergy(unittest.TestCase):
    def setUp(self):
        AppInfo.init(__name__, CONFIG['default'])
        Plugin.register_api(PluginApi)
        self.context=AppInfo.create_context(AppInfo.login("root","password"))
        self._cleanup()
        self._insert("iot_device", id=DEVICE, name=DEVICE, vendor_id="shelly", address="0.0.0.0")
        self._insert("iot_sensor", id=SENSOR, alias=SENSOR, description=SENSOR, unit="kWh")
        self.channel=self._insert("iot_device_channel", name="ENERGYTEST 0", device_id=DEVICE, channel="0")
        self.counter=self._insert("iot_energy_counter", device_channel_id=self.channel, sensor_id=SENSOR, is_enabled=-1)

    def tearDown(self):
        self._cleanup()
        AppInfo.save_context(self.context, True)
        AppInfo.logoff(self.context)

    def _exec(self, fetch, fetch_mode=0):
        return DatabaseServices.exec(FetchXmlParser(fetch, self.context), self.context, run_as_system=True, fetch_mode=fetch_mode)

    def _insert(self, table, **values):
        fields="".join(f'<field name="{k}" value="{v}"/>' for k, v in values.items())
        rs=self._exec(f'<restapi type="insert"><table name="{table}"/><fields>{fields}</fields></restapi>')
        return rs.get_inserted_id()

    def _update(self, table, id, **values):
        fields="".join(f'<field name="{k}" value="{v}"/>' for k, v in values.items())
        self._exec(f"""<restapi type="update"><table name="{table}"/><fields>{fields}</fields>
            <filter><condition field="id" value="{id}"/></filter></restapi>""")

    def _cleanup(self):
        for table, field in (("iot_energy_counter", "device_id"), ("iot_sensor_data", "sensor_id"),
                ("iot_sensor_routing", "external_sensor_id"), ("iot_sensor", "id"), ("iot_device_channel", "device_id"), ("iot_device", "id")):
            self._exec(f"""<restapi type="delete"><table name="{table}"/>
                <filter><condition field="{field}" value="ENERGYTEST%" operator="like"/></filter></restapi>""", fetch_mode=-1)

    def _select(self, table, field, value):
        return self._exec(f"""<restapi type="select"><table name="{table}"/>
            <filter><condition field="{field}" value="{value}"/></filter></restapi>""").get_result()

    def _send(self, total, ts, component="pm1:0", src=DEVICE, method="NotifyStatus"):
        value={"total_act_energy": total} if component.startswith("em1data") else {"aenergy": {"total": total}, "apower": 1.0}
        call_plugin(iot_plugin_shelly_energy.execute, self.context, {}, {"topic": f"{src}/events/rpc",
            "data": {"src": src, "method": method, "params": {"ts": ts, component: value}}})

    def _counter(self):
        return self._select("iot_energy_counter", "device_id", DEVICE)[0]

    def _values(self):
        return [(str(row['created_on']).replace("T", " "), float(row['sensor_value']), row['sensor_namespace'])
            for row in self._select("iot_sensor_data", "sensor_id", SENSOR)]

    def _hour(self, n):
        return str(datetime.datetime.fromtimestamp(HOUR+n*3600))

    def test_hour(self):
        self._send(5000, HOUR+0.03)
        self.assertEqual(float(self._counter()['hour_wh']), 0)
        self._send(5020, HOUR+60)
        self._send(5100.5, HOUR+3540)
        self.assertEqual(self._values(), [])
        self.assertAlmostEqual(float(self._counter()['hour_wh']), 100.5)

        # closes the hour, the increase counts completely for the old one
        self._send(5164.2, HOUR+3600.03)
        self.assertEqual(self._values(), [(self._hour(0), 0.1642, "shelly.energy.hourly")])
        self.assertEqual(float(self._counter()['hour_wh']), 0)
        self.assertAlmostEqual(float(self._counter()['last_total']), 5164.2)

        self._send(5200, HOUR+7200.03)
        self.assertEqual(self._values()[1:], [(self._hour(1), 0.0358, "shelly.energy.hourly")])

    def test_reset(self):
        self._send(5000, HOUR)
        self._send(5020, HOUR+60)
        self._send(8, HOUR+600)
        self._send(30, HOUR+3600)
        self.assertEqual(self._values()[0][1], 0.05)

    def test_older_message_is_ignored(self):
        self._send(5000, HOUR+60)
        self._send(5020, HOUR+120)
        self._send(5010, HOUR+100)
        self.assertEqual(float(self._counter()['last_total']), 5020)
        self.assertEqual(float(self._counter()['hour_wh']), 20)

    def test_gap(self):
        self._send(5000, HOUR+60)
        self._send(6200, HOUR+3*3600+60)
        self.assertEqual(self._values(), [(self._hour(0), 1.2, "shelly.energy.hourly")])

    def test_without_clock(self):
        self._send(5000, HOUR+60)
        for ts in (None, 12.5, time.time()+86400):
            self._send(5010, ts)
            self.assertAlmostEqual(float(self._counter()['last_ts']), time.time(), delta=30)

    def test_full_status_after_restart(self):
        # clock not synchronized: ts of the time before the restart, sys.unixtime null
        params={"ts": HOUR, "pm1:0": {"id": 0, "aenergy": {"total": 824872.819}}, "sys": {"time": None, "unixtime": None, "uptime": 5}}
        data={"src": DEVICE, "method": "NotifyFullStatus", "params": params}
        call_plugin(iot_plugin_shelly_energy.execute, self.context, {}, {"topic": "x", "data": data})
        self.assertAlmostEqual(float(self._counter()['last_ts']), time.time(), delta=30)
        self.assertEqual(self._values(), [])

        # synchronized: ts of the Shelly
        params['ts']=time.time()+5
        params['sys']['unixtime']=int(params['ts'])
        call_plugin(iot_plugin_shelly_energy.execute, self.context, {}, {"topic": "x", "data": data})
        self.assertAlmostEqual(float(self._counter()['last_ts']), params['ts'], places=2)

    def test_em1data(self):
        self._send(100, HOUR, "em1data:0")
        self._send(150, HOUR+3600, "em1data:0")
        self.assertEqual(self._values()[0][1], 0.05)

    def test_not_used(self):
        self._send(100, HOUR, "pm1:1")
        self._send(100, HOUR, src="ENERGYTEST-other")
        self._send(100, HOUR, method="NotifyEvent")
        call_plugin(iot_plugin_shelly_energy.execute, self.context, {}, {"topic": "x", "data": {"src": DEVICE,
            "method": "NotifyStatus", "params": {"ts": HOUR, "switch:0": {"output": True}, "sys": {"aenergy": 1}}}})
        self.assertIn(self._counter()['last_total'], (None, ""))

        self._exec(f"""<restapi type="update"><table name="iot_energy_counter"/><fields><field name="is_enabled" value="0"/></fields>
            <filter><condition field="device_id" value="{DEVICE}"/></filter></restapi>""")
        self._send(100, HOUR)
        self.assertIn(self._counter()['last_total'], (None, ""))

    # --- device channel ---

    def test_channel_sets_device_and_channel(self):
        self.assertEqual((self._counter()['device_id'], self._counter()['channel']), (DEVICE, "0"))

        # another meter: the last counter is cleared, the next message is only remembered
        self._send(5000, HOUR)
        self._send(5020, HOUR+60)
        other=self._insert("iot_device_channel", name="ENERGYTEST 1", device_id=DEVICE, channel="1")
        self._update("iot_energy_counter", self.counter, device_channel_id=other)
        self.assertEqual(self._counter()['channel'], "1")
        self.assertIn(self._counter()['last_total'], (None, ""))
        self.assertEqual(float(self._counter()['hour_wh']), 0)

        self._send(900000, HOUR+120, "switch:1")
        self.assertEqual(float(self._counter()['last_total']), 900000)
        self.assertEqual(float(self._counter()['hour_wh']), 0)

    def test_same_channel_keeps_counter(self):
        self._send(5000, HOUR)
        self._send(5020, HOUR+60)
        self._update("iot_energy_counter", self.counter, device_channel_id=self.channel, is_enabled=-1)
        self.assertEqual(float(self._counter()['last_total']), 5020)
        self.assertEqual(float(self._counter()['hour_wh']), 20)

    def test_counter_of_the_form_is_ignored(self):
        self._send(5000, HOUR)
        self._send(5020, HOUR+60)
        self._update("iot_energy_counter", self.counter, device_channel_id=self.channel, device_id=DEVICE, channel="0",
            last_total=5000, last_ts=HOUR, hour_wh=0)
        self.assertEqual(float(self._counter()['last_total']), 5020)
        self.assertEqual(float(self._counter()['hour_wh']), 20)

    def test_channel_is_required(self):
        for values in ({"device_channel_id": -1}, {"device_channel_id": ""}, {"device_id": DEVICE, "channel": "5"}):
            with self.assertRaises(Exception) as raised:
                self._insert("iot_energy_counter", sensor_id="ENERGYTEST2_KWh", **values)
            self.assertIn("evice", str(raised.exception))
        with self.assertRaises(Exception):
            self._update("iot_energy_counter", self.counter, device_channel_id="")
        self.assertEqual(self._counter()['device_channel_id'], self.channel)

    def test_changed_device_channel_is_copied(self):
        self._send(5000, HOUR)
        self._update("iot_device_channel", self.channel, name="ENERGYTEST neu")
        self.assertEqual(float(self._counter()['last_total']), 5000)
        self._update("iot_device_channel", self.channel, channel="3")
        self.assertEqual(self._counter()['channel'], "3")
        self.assertIn(self._counter()['last_total'], (None, ""))

if __name__=='__main__':
    unittest.main()
