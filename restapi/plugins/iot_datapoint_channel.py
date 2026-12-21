import iot_lib_datapoint as datapoints

#
# before iot_datapoint/insert and iot_datapoint/update
# (docs/smarthome-datapoint-rule.md, 4.1): with device_channel_id the
# datapoint takes device_id and channel from that row of iot_device_channel.
# The origin stays device_id + channel + capability, so the Shelly plugin
# and sending need no change. An empty device_channel_id changes nothing.
#

def config():
    return {"raise_exception": True}

def execute(context, plugin_context, params, api):
    data=params.get('data', {})
    field=data.get('device_channel_id')
    if field==None:
        return

    channel_id=field.get('value')
    if channel_id==None or str(channel_id)=="":
        return

    channel=datapoints.read_device_channel(api, channel_id)
    if channel==None:
        raise api.errors.BadRequest(f"Device channel {channel_id} not found")

    _set(data, 'device_id', channel['device_id'])
    _set(data, 'channel', channel['channel'])

def _set(data, name, value):
    if name in data:
        data[name]['value']=value
    else:
        data[name]={"value": value}
