import json
import os
import re
import unittest

#
# Filters of the two entries for +/events/ble in api_mqtt_message_bus
# (docs/smarthome-datapoint-rule.md, 3.4). No database: reads install.sql.
#
INSTALL_SQL=os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'database', 'install.sql')

FAST=100000009
SLOW=100000007

def _read_filter(id):
    with open(INSTALL_SQL, encoding='utf-8') as f:
        sql=f.read()
    found=re.findall(rf"SET payload_regex='([^']*)'\s+WHERE id={id} AND", sql)
    assert len(found)==1, f"{id}: {len(found)} filters"
    return found[0].replace("\\\\", "\\")

class TestMessageBusFilter(unittest.TestCase):
    def _lanes(self, payload):
        text=json.dumps({"src": "shellyplusi4-d48afc424ebc", "srcBle": {"mac": "7c:c6:b6:9e:f0:0b"}, "payload": payload})
        return [id for id in (FAST, SLOW) if re.search(_read_filter(id), text, re.DOTALL)]

    def test_fast(self):
        for name, payload in {
                "motion": "4400aa01642101", "no motion": "4400aa01642100",
                "window open": "4400fd014a050000002d013f0000", "window closed": "4400fd014a050000002d003f0000",
                "wall switch, first button": "4400aa01643a013a003a003a00",
                "wall switch, third button held": "4400aa01643a003a003afe3a00",
                "one button": "44000501643a01", "one button, no battery": "4400053a04",
                "upper case": "4400AA01643A013A003A003A00"}.items():
            with self.subTest(name):
                self.assertEqual(self._lanes(payload), [FAST])

    # 3a00 and 3a01 at the end of a temperature are no button
    def test_slow(self):
        for name, payload in {
                "thermometer": "4400d2013f2e3a45c200", "5.8 degrees": "44000101642e34453a00",
                "31.4 degrees": "44000101642e34453a01", "battery only": "44000a0164"}.items():
            with self.subTest(name):
                self.assertEqual(self._lanes(payload), [SLOW])

    def test_radiator_thermostat_dropped(self):
        self.assertEqual(self._lanes("44002a016445be0045e900540134"), [])

    def test_first_filter_is_the_same(self):
        with open(INSTALL_SQL, encoding='utf-8') as f:
            sql=f.read()
        self.assertEqual(sql.count(f"'{_read_filter(FAST)}'".replace("\\s", "\\\\s")), 2)

if __name__=='__main__':
    unittest.main()
