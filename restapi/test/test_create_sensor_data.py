import unittest
from decimal import Decimal

from core.database import CommandBuilderFactory
from core.database import FetchXmlParser
from config import CONFIG
from services.plugin_api import PluginApi
from core.appinfo import AppInfo
from core.plugin import Plugin
from services.database import DatabaseServices

class TestPluginExecution(unittest.TestCase):
    def setUp(self):
        AppInfo.init(__name__, CONFIG['default'])
        Plugin.register_api(PluginApi)
        session_id=AppInfo.login("root","password")
        self.context=AppInfo.create_context(session_id)

    def test_execution(self):
        sensor1="sensor001"
        sensor2="sensor002"
        sensor3="sensor003"
        external_sensor="ext0815"
        value1=87.0000
        value2=15.0000
        value3=99.0000

        self.__delete_sensor(sensor1)
        self.__delete_sensor(sensor2)
        self.__delete_sensor(sensor3)
        self.__delete_sensor(external_sensor)

        #create one sensor
        self.__create_sensor(sensor1, sensor1, sensor1)
        self.__insert_sensor_data(sensor1, value1)

        last_value=self.__read_last_value(sensor1)
        self.assertEqual(last_value, value1)

        # routing from external to internal
        # set value on sensor2 over the external id
        self.__create_sensor(sensor2, sensor2, sensor2)
        self.__create_routing(external_sensor, sensor2)
        self.__insert_sensor_data(external_sensor, value2)

        last_value=self.__read_last_value(sensor1)
        self.assertEqual(last_value, value1)

        last_value=self.__read_last_value(sensor2)
        self.assertEqual(last_value, value2)

        #
        # create sensor and assign automaticly
        #
        self.__create_sensor(sensor3, sensor3, sensor3)
        self.__insert_sensor_data(sensor3, value3)
        last_value=self.__read_last_value(sensor3)
        self.assertEqual(last_value, value3)

    def test_unrouted_sensor_is_not_stored(self):
        sensor="sensor_not_exists"
        self.__delete_sensor(sensor)

        # no error for the caller, twice: without and with existing routing
        for i in range(2):
            self.__insert_sensor_data(sensor, 87)

        self.assertEqual(self.__select("iot_sensor_data", "sensor_id", sensor), [])
        routing=self.__select("iot_sensor_routing", "external_sensor_id", sensor)
        self.assertEqual([(r['internal_sensor_id'], r['status_id']) for r in routing], [("", 0)])
        self.__delete_sensor(sensor)

    def test_disabled_sensor_is_not_stored(self):
        self.__delete_sensor("sensor002")
        self.__delete_sensor("ext0815")
        self.__create_sensor("sensor002", "sensor002", "sensor002")
        self.__create_routing("ext0815", "sensor002", status_id=20)
        before=self.__select("iot_sensor_data", "sensor_id", "sensor002")

        self.__insert_sensor_data("ext0815", 15)

        self.assertEqual(self.__select("iot_sensor_data", "sensor_id", "ext0815"), [])
        self.assertEqual(self.__select("iot_sensor_data", "sensor_id", "sensor002"), before)
        self.assertEqual(self.__select("iot_sensor", "id", "sensor002")[0]['last_value'], "")

    def __select(self, table, field, value):
        fetch=f"""
        <restapi type="select">
            <table name="{table}"/>
            <filter>
                <condition field="{field}" value="{value}"/>
            </filter>
        </restapi>
        """
        fetchparser=FetchXmlParser(fetch, self.context)
        return DatabaseServices.exec(fetchparser, self.context, fetch_mode=0, run_as_system=True).get_result()


    def __read_last_value(self, sensor_id):
        fetch=f"""
        <restapi type="select">
            <table name="iot_sensor" alias="s"/>
            <select>
                <field name="last_value" table_alias="s"/>
            </select>
            <filter type="or">
                <condition field="id" value="{sensor_id}" operator="="/>
            </filter>
        </restapi>
        """
        fetchparser=FetchXmlParser(fetch, self.context)
        rs=DatabaseServices.exec(fetchparser, self.context,fetch_mode=1, run_as_system=True)
        return Decimal(rs.get_result()['last_value'])

    def __insert_sensor_data(self, sensor_id, value):
        fetch=f"""
        <restapi type="insert">
            <table name="iot_sensor_data"/>
            <fields>
                <field name="sensor_id" value="{sensor_id}"/>
                <field name="sensor_namespace" value="testns"/>
                <field name="sensor_value" value="{value}"/>
            </fields>
        </restapi>
        """

        fetchparser=FetchXmlParser(fetch, self.context)
        DatabaseServices.exec(fetchparser, self.context, run_as_system=True)

    def __delete_sensor(self, sensor_id):
        fetch=f"""
        <restapi type="delete">
            <table name="iot_sensor"/>
            <filter>
                <condition field="id" value="{sensor_id}" operator="="/>
            </filter>
        </restapi>
        """
        fetchparser=FetchXmlParser(fetch, self.context)
        DatabaseServices.exec(fetchparser, self.context, run_as_system=True)

        fetch=f"""
        <restapi type="delete">
            <table name="iot_sensor_routing"/>
            <filter type="or">
                <condition field="external_sensor_id" value="{sensor_id}" operator="="/>
                <condition field="internal_sensor_id" value="{sensor_id}" operator="="/>
            </filter>
        </restapi>
        """
        fetchparser=FetchXmlParser(fetch, self.context)
        DatabaseServices.exec(fetchparser, self.context, run_as_system=True)


    def __create_sensor(self, sensor_id, alias, description):
        fetch=f"""
        <restapi type="insert">
            <table name="iot_sensor"/>
            <fields>
                <field name="id" value="{sensor_id}"/>
                <field name="alias" value="{alias}"/>
                <field name="description" value="{description}"/>
            </fields>
        </restapi>
        """
        fetchparser=FetchXmlParser(fetch, self.context)
        DatabaseServices.exec(fetchparser, self.context, run_as_system=True)

    def __create_routing(self, external_sensor_id, internal_sensor_id, status_id=0):
        fetch=f"""
        <restapi type="insert">
            <table name="iot_sensor_routing"/>
            <fields>
                <field name="internal_sensor_id" value="{internal_sensor_id}"/>
                <field name="external_sensor_id" value="{external_sensor_id}"/>
                <field name="description" value="Integrationtest"/>
                <field name="status_id" value="{status_id}"/>
            </fields>
        </restapi>
        """
        fetchparser=FetchXmlParser(fetch, self.context)
        DatabaseServices.exec(fetchparser, self.context, run_as_system=True)


    def tearDown(self):
        AppInfo.save_context(self.context, True)
        AppInfo.logoff(self.context)

if __name__ == '__main__':
    unittest.main()
