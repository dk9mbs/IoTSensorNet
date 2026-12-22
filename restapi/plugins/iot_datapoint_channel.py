import iot_lib_datapoint as datapoints

#
# before iot_datapoint/insert and iot_datapoint/update
# (docs/smarthome-datapoint-rule.md, 4.1):
# - with device_channel_id the datapoint takes device_id and channel from
#   that row of iot_device_channel. The origin stays device_id + channel +
#   capability, so the Shelly plugin and sending need no change. An empty
#   device_channel_id changes nothing.
# - action (origin own plugin) must start with iot_send_, and a datapoint
#   has at most one origin: device_id, sensor_id, iob_state or action. An
#   update is checked with the stored values of the fields it does not set.
#

ORIGINS=['device_id', 'sensor_id', 'iob_state', 'action']

def config():
    return {"raise_exception": True}

def execute(context, plugin_context, params, api):
    data=params.get('data', {})
    _copy_channel(api, data)
    _check_origin(api, plugin_context, params, data)

def _copy_channel(api, data):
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

def _check_origin(api, plugin_context, params, data):
    new={name: data[name].get('value') for name in ORIGINS if name in data}
    if new=={}:
        return

    action=_text(new.get('action'))
    if action!="" and not datapoints.is_send_action(action):
        raise api.errors.BadRequest(f"action must start with {datapoints.SEND_ACTION_PREFIX}")

    if plugin_context.get('trigger')=='update':
        for datapoint_id in params.get('affected_record_ids') or []:
            stored=datapoints.read(api, datapoint_id)
            if stored!=None:
                _check_one_origin(api, {**{name: stored.get(name) for name in ORIGINS}, **new})
        return

    _check_one_origin(api, new)

def _check_one_origin(api, origin):
    used=[name for name in ORIGINS if _text(origin.get(name))!=""]
    if len(used)>1:
        raise api.errors.BadRequest(f"A datapoint has at most one origin, not {', '.join(used)}")

def _text(value):
    return "" if value==None else str(value).strip()

def _set(data, name, value):
    if name in data:
        data[name]['value']=value
    else:
        data[name]={"value": value}
