#
# mqtt_message iot_xsense (docs/smarthome-datapoint-rule.md, 6.1.1): smoke
# detectors of an X-Sense base (SBS50) in the Home Assistant MQTT format.
#   homeassistant/binary_sensor/<detector>/<unique_id>/state   {"status": "Cleared"}
#   homeassistant/binary_sensor/<detector>/<unique_id>/config  name, device.name, ...
# state: measured value 1/0 into iot_sensor_data (namespace xsense), from
#        there over iot_sensor_routing and iot_setlast_value into the datapoint.
# config: creates a missing iot_sensor and iot_datapoint (capability sensor).
# Existing rows are not changed, except the description of a sensor that a
# state message created before its config (placeholder = id). New sensors
# keep at most one value per hour in iot_sensor_data (iot_sensor_throttle)
# and are watched: warning after 2 hours without a message (watchdog agent
# of IoT-Dashboard, watchdog_warning_sec and notify). min_value and max_value
# are the normal value (1 for <id>_online, 0 for all others), so the
# current status of IoT-Dashboard warns only on a deviation (offline,
# smoke, fault, battery, end of life).
#

import iot_lib_datapoint as datapoints

NAMESPACE="xsense"
STORE_MAX_INTERVAL_SEC=3600
WATCHDOG_WARNING_SEC=7200
VALUES={
    "Detected": 1, "Fault": 1, "Low": 1, "EOL": 1, "Online": 1,
    "Cleared": 0, "Normal": 0, "Offline": 0,
}

def execute(context, plugin_context, params, api):
    parts=str(params.get('topic', '')).split("/")
    if len(parts)!=5 or parts[0]!="homeassistant" or parts[1]!="binary_sensor" or parts[3]=="":
        api.log.warning(f"Unexpected topic: {params.get('topic')}")
        return

    unique_id=parts[3]
    data=params.get('data')
    if not isinstance(data, dict):
        api.log.warning(f"{unique_id}: payload is not an object")
        return

    if parts[4]=="state":
        _state(api, unique_id, data)
    elif parts[4]=="config":
        _config(api, unique_id, data)

def _state(api, unique_id, data):
    status=data.get('status')
    if status not in VALUES:
        api.log.warning(f"{unique_id}: unknown status {status}")
        return

    # without iot_sensor the routing would store an unrouted entry and reject all values
    _ensure_sensor(api, unique_id, unique_id)

    fetch=f"""
    <restapi type="insert">
        <table name="iot_sensor_data"/>
        <fields>
            <field name="sensor_id" value="{api.db.escape(unique_id)}"/>
            <field name="sensor_namespace" value="{NAMESPACE}"/>
            <field name="sensor_value" value="{VALUES[status]}"/>
        </fields>
    </restapi>
    """
    api.db.fetchxml(fetch, run_as_system=True)

def _config(api, unique_id, data):
    device=data.get('device') if isinstance(data.get('device'), dict) else {}
    description=" ".join(str(text) for text in (device.get('name'), data.get('name')) if text)
    if description=="":
        description=unique_id

    _ensure_sensor(api, unique_id, description)
    _ensure_datapoint(api, unique_id, description)

def _read_sensor(api, sensor_id):
    rs=api.db.by_alias("iot_sensor", id=sensor_id, type="select", fetch_mode=1, run_as_system=True)
    if rs.get_eof():
        return None
    return rs.get_result()

# value of a detector without problem: online 1, everything else 0
def _normal_value(sensor_id):
    return 1 if str(sensor_id).endswith("_online") else 0

def _ensure_sensor(api, sensor_id, description):
    sensor=_read_sensor(api, sensor_id)
    if sensor==None:
        fetch=f"""
        <restapi type="insert">
            <table name="iot_sensor"/>
            <fields>
                <field name="id" value="{api.db.escape(sensor_id)}"/>
                <field name="alias" value="{api.db.escape(sensor_id)}"/>
                <field name="description" value="{api.db.escape(description[:250])}"/>
                <field name="unit" value="status"/>
                <field name="min_value" value="{_normal_value(sensor_id)}"/>
                <field name="max_value" value="{_normal_value(sensor_id)}"/>
                <field name="store_max_interval_sec" value="{STORE_MAX_INTERVAL_SEC}"/>
                <field name="watchdog_warning_sec" value="{WATCHDOG_WARNING_SEC}"/>
                <field name="notify" value="-1"/>
            </fields>
        </restapi>
        """
        api.db.fetchxml(fetch, run_as_system=True)
        api.log.info(f"Sensor {sensor_id} created")
        return

    # placeholder of a state message before the config
    if sensor['description']==sensor_id and description!=sensor_id:
        fetch=f"""
        <restapi type="update">
            <table name="iot_sensor"/>
            <fields>
                <field name="description" value="{api.db.escape(description[:250])}"/>
            </fields>
            <filter>
                <condition field="id" value="{api.db.escape(sensor_id)}"/>
            </filter>
        </restapi>
        """
        api.db.fetchxml(fetch, run_as_system=True)

def _ensure_datapoint(api, sensor_id, description):
    if datapoints.read_by_origin(api, {"sensor_id": sensor_id})!=None:
        return

    name=description[:100]
    if _name_exists(api, name):
        name=f"{description[:100-len(sensor_id)-3]} [{sensor_id}]"[:100]

    fields={"name": name, "capability": "sensor", "sensor_id": sensor_id, "is_enabled": -1}
    sensor=_read_sensor(api, sensor_id)
    if sensor!=None and str(sensor.get('last_value', ''))!="":
        fields['actual_value']=datapoints.normalize_value(sensor['last_value'])
        fields['actual_on']=sensor['last_value_on']

    field_xml="\n".join(f'<field name="{key}" value="{api.db.escape(value)}"/>' for key, value in fields.items())
    fetch=f"""
    <restapi type="insert">
        <table name="iot_datapoint"/>
        <fields>
            {field_xml}
        </fields>
    </restapi>
    """
    api.db.fetchxml(fetch, run_as_system=True)
    api.log.info(f"Datapoint {name} for sensor {sensor_id} created")

def _name_exists(api, name):
    fetch=f"""
    <restapi type="select">
        <table name="iot_datapoint"/>
        <select><field name="id"/></select>
        <filter>
            <condition field="name" value="{api.db.escape(name)}"/>
        </filter>
    </restapi>
    """
    return not api.db.fetchxml(fetch, run_as_system=True, fetch_mode=1).get_eof()
