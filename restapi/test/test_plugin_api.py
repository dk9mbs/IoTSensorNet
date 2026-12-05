import unittest
from unittest import mock

from config import CONFIG
from core.appinfo import AppInfo
from core.context import ContextProxy
from core.plugin import Plugin, call_plugin
from services.plugin_api import PluginApi

import iot_action_device_switch
import iot_common
from shared.model import iot_device, iot_device_routing, iot_sensor

DEVICE="test_pluginapi_dev"
INTERNAL="test_pluginapi_switch"
SENSOR="test_pluginapi_sensor"

#
# IoT plugins in the new form (restapi docs/plugin-api.md, stage 4)
#
class TestIotPluginApi(unittest.TestCase):
    def setUp(self):
        AppInfo.init(__name__, CONFIG['default'])
        Plugin.register_api(PluginApi)
        session_id=AppInfo.login("root","password")
        self.context=AppInfo.create_context(session_id)
        self.api=Plugin.create_api(self.context, ContextProxy(self.context), {}, __name__)
        self._cleanup()

    def tearDown(self):
        self._cleanup()
        AppInfo.save_context(self.context, True)
        AppInfo.logoff(self.context)

    def _cleanup(self):
        for table, field, value in [("iot_device_routing", "internal_device_id", INTERNAL),
                ("iot_device", "id", DEVICE), ("iot_sensor", "id", SENSOR)]:
            self.api.db.fetchxml(f"""<restapi type="delete"><table name="{table}"/>
                <filter><condition field="{field}" value="{value}"/></filter></restapi>""", run_as_system=True)

    def _create_device(self, vendor_id):
        device=iot_device()
        device.id.value=DEVICE
        device.name.value=DEVICE
        device.vendor_id.value=vendor_id
        device.address.value="0.0.0.0"
        self.api.db.insert(device)

        routing=iot_device_routing()
        routing.internal_device_id.value=INTERNAL
        routing.external_device_id.value=DEVICE
        routing.description.value="test"
        self.api.db.insert(routing)

    def _switch(self, input):
        params={"input": input, "output": {}}
        call_plugin(iot_action_device_switch.execute, self.context, {}, params)
        return params['output']

    def test_switch_missing_params(self):
        with self.assertRaises(self.api.errors.BadRequest):
            self._switch({"device": INTERNAL})

    def test_switch_unknown_device(self):
        with self.assertRaises(self.api.errors.NotFound):
            self._switch({"device": INTERNAL, "value": "on", "command": "power"})

    def test_switch_unknown_vendor(self):
        self._create_device("govee")
        with self.assertRaises(self.api.errors.BadRequest):
            self._switch({"device": INTERNAL, "value": "on", "command": "power"})

    def test_switch_shelly_over_action(self):
        self._create_device("shelly")
        with mock.patch("services.plugin_api._Mqtt.publish") as publish:
            output=Plugin.execute_action(self.context, "iot_action_device_switch",
                {"device": INTERNAL, "value": "on", "command": "power"})

        self.assertEqual(output['status_code'], 200)
        publish.assert_called_once()
        topic, payload=publish.call_args[0]
        self.assertEqual(topic, f"{DEVICE}/rpc")
        self.assertIn('"on": true', payload)

    def test_jinja_functions(self):
        sensor=iot_sensor()
        sensor.id.value=SENSOR
        sensor.alias.value=SENSOR
        sensor.description.value=SENSOR
        sensor.last_value.value=21.5
        self.api.db.insert(sensor)

        # registered like iot_app_start, called with the variable api of the template
        from core.jinjaenv import JinjaEnvironment
        JinjaEnvironment.register_template_function('iot_get_numeric_sensor_value', iot_common.get_numeric_sensor_value)
        JinjaEnvironment.register_template_function('iot_get_sensor_value', iot_common.get_sensor_value)
        try:
            template=self.api.template.from_string(
                "{{ iot_get_numeric_sensor_value(api, '"+SENSOR+"', 'last_value', '{:.1f}', -9) }}|"
                "{{ iot_get_numeric_sensor_value(api, 'does_not_exist', 'last_value', '{:.1f}', -9) }}|"
                "{{ iot_get_sensor_value(api, '"+SENSOR+"', 'description') }}")
            self.assertEqual(template.render(), f"21.5|-9|{SENSOR}")
        finally:
            del JinjaEnvironment._template_functions['iot_get_numeric_sensor_value']
            del JinjaEnvironment._template_functions['iot_get_sensor_value']

    def test_jinja_field_name_checked(self):
        with self.assertRaises(self.api.errors.BadRequest):
            iot_common.get_sensor_value(self.api, SENSOR, "last_value FROM x")

if __name__ == '__main__':
    unittest.main()
