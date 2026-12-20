import datetime

import iot_lib_datapoint as datapoints

#
# before iot_sensor_data/insert: sets last_value and last_value_on of the sensor
# and the actual value of its datapoint (iot_datapoint with origin sensor_id).
#

def _validate(params):
    if 'data' not in params:
        return False
    if 'sensor_value' not in params['data']:
        return False
    if 'sensor_id' not in params['data']:
        return False

    return True

def execute(context, plugin_context, params, api):
    if not _validate(params):
        api.log.warning(f"Missings params")
        return

    value=params['data']['sensor_value']['value']
    sensor_id=params['data']['sensor_id']['value']
    now=datetime.datetime.now()

    fetch=f"""
    <restapi type="update">
        <table name="iot_sensor"/>
        <fields>
            <field name="last_value" value="{api.db.escape(value)}"/>
            <field name="last_value_on" value="{api.db.escape(now)}"/>
        </fields>
        <filter>
            <condition field="id" value="{api.db.escape(sensor_id)}"/>
        </filter>
    </restapi>
    """
    api.db.fetchxml(fetch, run_as_system=True)

    datapoints.set_actual(api, {"sensor_id": sensor_id}, value)
