from iot_common import get_sensor_value
from iot_lib_dew_point import iot_LibDewPoint

#
# before iot_sensor_data/insert: writes dew point and absolute humidity of all
# iot_dew_point_sensor rows that use the sensor.
#

def _validate(params):
    if 'data' not in params:
        return False
    if 'sensor_value' not in params['data']:
        return False
    if 'sensor_id' not in params['data']:
        return False

    return True

def _insert_value(api, sensor_id, value):
    fetch=f"""
    <restapi type="insert">
        <table name="iot_sensor_data"/>
        <fields>
            <field name="sensor_id" value="{api.db.escape(sensor_id)}"/>
            <field name="sensor_namespace" value="restapi"/>
            <field name="sensor_value" value="{api.db.escape(value)}"/>
        </fields>
    </restapi>
    """
    api.db.fetchxml(fetch, run_as_system=True)

def execute(context, plugin_context, params, api):
    if not _validate(params):
        api.log.warning(f"Missings params")
        return

    sensor_id=params['data']['sensor_id']['value']

    fetch=f"""
    <restapi type="select">
        <table name="iot_dew_point_sensor"/>
        <filter type="or">
            <condition field="temp_sensor_id" value="{api.db.escape(sensor_id)}"/>
            <condition field="rel_hum_sensor_id" value="{api.db.escape(sensor_id)}"/>
        </filter>
    </restapi>
    """
    rs=api.db.fetchxml(fetch, fetch_mode=0, run_as_system=True)

    if rs.get_eof():
        return

    for rec in rs.get_result():
        temp_c=float(get_sensor_value(api, rec['temp_sensor_id'], "last_value", 0))
        rel_hum=float(get_sensor_value(api, rec['rel_hum_sensor_id'], "last_value", 0))
        dew_point=iot_LibDewPoint(temp_c, rel_hum)
        dew_point.calc()

        if rec['dew_point_sensor_id']!=None:
            _insert_value(api, rec['dew_point_sensor_id'], dew_point.get_dew_point())

        if rec['abs_hum_sensor_id']!=None:
            _insert_value(api, rec['abs_hum_sensor_id'], dew_point.get_absolute_humidity())
