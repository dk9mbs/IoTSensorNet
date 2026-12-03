from shared.model import iot_sensor_data

#
# mqtt_message iot_shelly_ble_events: humidity and temperature of a Shelly BLE sensor.
#

def _validate(params):
    if 'data' not in params:
        return False
    if 'addr' not in params['data']:
        return False
    if 'service_data' not in params['data']:
        return False
    return True

def _insert(api, sensor_id, value):
    sensor_data=iot_sensor_data()
    sensor_data.sensor_id.value=sensor_id
    sensor_data.sensor_namespace.value='shelly.ble'
    sensor_data.sensor_value.value=value
    api.db.insert(sensor_data)

def execute(context, plugin_context, params, api):
    if not _validate(params):
        api.log.warning(f"Missings params {params}")
        return

    addr=params['data']['addr']
    service_data=params['data']['service_data']

    if service_data.get('humidity')!=None:
        api.log.info(f"Rel. Luftfeuchtigkeit in %: {service_data['humidity']} {addr}")
        _insert(api, f"{addr}.hum", service_data['humidity'])

    if service_data.get('temperature')!=None:
        api.log.info(f"Temperatur in c°: {service_data['temperature']} {addr}")
        _insert(api, f"{addr}.temp", service_data['temperature'])
