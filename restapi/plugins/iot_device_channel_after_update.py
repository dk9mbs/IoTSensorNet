import iot_lib_datapoint as datapoints

#
# after iot_device_channel/update (docs/smarthome-datapoint-rule.md, 4.1):
# if device_id or channel of a device channel changes (e.g. a replaced
# Shelly), the linked datapoints and energy counters (device_channel_id) take
# the new values.
# Other changes (name, channel_value of the status) do nothing.
#

ORIGIN=('device_id', 'channel')

def config():
    return {"raise_exception": False}

def execute(context, plugin_context, params, api):
    data=params.get('data', {})
    if not any(_changed(data.get(name)) for name in ORIGIN):
        return

    for channel_id in params.get('affected_record_ids') or []:
        channel=datapoints.read_device_channel(api, channel_id)
        if channel!=None:
            datapoints.set_origin_of_channel(api, channel)
            datapoints.set_origin_of_channel(api, channel, "iot_energy_counter")

# without old_value (update of several records) it counts as changed
def _changed(field):
    if field==None:
        return False
    if 'old_value' not in field:
        return True
    return _text(field.get('old_value'))!=_text(field.get('value'))

def _text(value):
    return "" if value==None else str(value)
