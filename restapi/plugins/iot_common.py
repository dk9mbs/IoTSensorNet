import datetime

#
# Helper module (no execute()): every function gets the plugin facade api
# from the calling plugin (restapi docs/plugin-api.md, 8.3).
#

NOT_FOUND="!na"

def isnumeric(value):
    try:
        float(value)
        return True
    except (TypeError, ValueError):
        return False

def _update_node(api, node_name, field_name, value):
    fetch=f"""
    <restapi type="update">
        <table name="iot_node"/>
        <fields>
            <field name="{field_name}" value="{api.db.escape(value)}"/>
        </fields>
        <filter>
            <condition field="name" value="{api.db.escape(node_name)}" operator="="/>
        </filter>
    </restapi>
    """
    api.db.fetchxml(fetch, run_as_system=True)

def set_node_last_heard(api, node_name):
    _update_node(api, node_name, "last_heard_on", datetime.datetime.now())

def set_ip_address(api, node_name, ip_address):
    _update_node(api, node_name, "ip_address", ip_address)

def set_node_version(api, node_name, node_version):
    if node_version=="":
        node_version="???"

    _update_node(api, node_name, "version", node_version)

def get_node_by_node_name(api, node_name):
    fetch=f"""
    <restapi type="select">
        <table name="iot_node" alias="n"/>
        <select>
            <field name="id" table_alias="n"/>
            <field name="display_template" table_alias="n"/>
        </select>
        <filter>
            <condition field="name" value="{api.db.escape(node_name)}" operator="="/>
        </filter>
    </restapi>
    """
    return api.db.fetchxml(fetch, run_as_system=True, fetch_mode=1)


def get_numeric_sensor_value(api, sensor_id, field_name, format="", default_value=0):
    value=_get_sensor_by_sensor_id(api, sensor_id, field_name, format=format, default_value=default_value)

    if value==NOT_FOUND:
        return default_value

    if format!="" and isnumeric(value):
        return format.format(float(value))
    else:
        api.log.error(f"Value is not numeric! :{value}")
        return default_value


def get_sensor_value(api, sensor_id, field_name, default_value=""):
    return _get_sensor_by_sensor_id(api, sensor_id, field_name, default_value=default_value)


class IotLocation:
    def __init__(self, api, device_id: str):
        self._location_gateway_url=""
        self._location_gateway_topic=""
        self._location_gateway_protocol="mqtt"
        self._api=api
        self._device_id=device_id
        self._get_location_url()

    def get_location_gateway_topic(self):
        return self._location_gateway_topic

    def get_location_gateway_protocol(self):
        return self._location_gateway_protocol

    def get_location_gateway_url(self):
        return self._location_gateway_url

    def _get_location_url(self) -> bool:
        api=self._api
        device_id=self._device_id
        fetch_xml=f"""<restapi type="select">
        <table name="iot_device" alias="d"/>
        <filter type="or">
            <condition field="internal_device_id" alias="r" value="{api.db.escape(device_id)}" operator="="/>
        </filter>
        <joins>
            <join type="inner" table="iot_device_routing" alias="r" condition="r.external_device_id=d.id"/>
            <join type="inner" table="iot_location" alias="l" condition="d.location_id=l.id"/>
        </joins>
        <orderby>
            <field name="created_on" alias="d" sort="DESC"/>
        </orderby>
        <select>
            <field name="id" table_alias="d"/>
            <field name="location_id" table_alias="d"/>
            <field name="local_gateway_url" table_alias="l"/>
            <field name="local_gateway_topic" table_alias="l"/>
            <field name="local_gateway_protocol" table_alias="l"/>
        </select>
        </restapi>"""
        rs=api.db.fetchxml(fetch_xml, fetch_mode=1, run_as_system=False)

        if rs.get_eof():
            raise api.errors.NotFound(f"Location for {device_id} not found!")

        loc=rs.get_result()

        if loc['local_gateway_protocol']=="http" and (loc['local_gateway_url'] == '' or loc['local_gateway_url'] == None):
            raise Exception(f"Location url for {device_id} is empty!")

        if loc['local_gateway_protocol']=="mqtt" and (loc['local_gateway_topic'] == '' or loc['local_gateway_topic'] == None):
            raise Exception(f"Location topic for {device_id} is empty!")

        self._location_gateway_protocol=loc['local_gateway_protocol']
        self._location_gateway_topic=loc['local_gateway_topic']
        self._location_gateway_url=loc['local_gateway_url']

        return True


#
# field_name comes from templates (display_template, portal content):
# only plain column names are allowed.
#
def _get_sensor_by_sensor_id(api, sensor_id, field_name, format="", default_value=""):
    if not str(field_name).replace("_", "").isalnum():
        raise api.errors.BadRequest(f"Invalid field name: {field_name}")

    fetch=f"""
    <restapi type="select">
    <table name="iot_sensor" alias="s"/>
    <select>
        <field name="{field_name}" table_alias="s" alias="value"/>
    </select>
    <filter>
        <condition field="id" value="{api.db.escape(sensor_id)}" operator="="/>
    </filter>
    </restapi>
    """
    rs=api.db.fetchxml(fetch, fetch_mode=1, run_as_system=True)

    if rs.get_eof():
        rs.close()
        api.log.error(f"Sensor not found: {sensor_id}")
        return NOT_FOUND

    value=rs.get_result()['value']
    rs.close()

    if format!="" and isnumeric(value):
        return format.format(float(value))
    else:
        return value
