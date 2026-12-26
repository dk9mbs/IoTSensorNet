import iot_lib_datapoint as datapoints

#
# before iot_energy_counter/insert and iot_energy_counter/update
# (docs/energy-counter.md): the counter takes device_id and channel from the
# device channel (device_channel_id). The channel is required: consumption is
# only measured with a channel. If device or channel change, the last counter
# belongs to another meter and is cleared, the next message starts again.
# Counter values sent together with the channel (form) are ignored, they could
# be older than the stored ones.
#

ORIGIN=('device_id', 'channel')
COUNTER=('last_total', 'last_ts', 'last_on', 'hour_wh')

def config():
    return {"raise_exception": True}

def execute(context, plugin_context, params, api):
    data=params.get('data', {})
    update=plugin_context.get('trigger')=='update'

    # the messages of the Shelly write only the counter
    if update and not any(name in data for name in ORIGIN+('device_channel_id',)):
        return

    for name in COUNTER:
        data.pop(name, None)

    if 'device_channel_id' in data or not update:
        _copy_channel(api, data)

    if update:
        _clear_counter(api, params, data)

def _copy_channel(api, data):
    channel_id=_text(data.get('device_channel_id', {}).get('value'))
    if channel_id=="":
        raise api.errors.BadRequest("device_channel_id is required")

    channel=datapoints.read_device_channel(api, channel_id)
    if channel==None:
        raise api.errors.BadRequest(f"Device channel {channel_id} not found")

    for name in ORIGIN:
        _set(data, name, channel[name])

def _clear_counter(api, params, data):
    for counter_id in params.get('affected_record_ids') or []:
        stored=_read(api, counter_id)
        if stored==None or all(_text(stored[name])==_text(data[name].get('value')) for name in ORIGIN if name in data):
            continue

        for name in ('last_total', 'last_ts', 'last_on'):
            _set(data, name, None)
        _set(data, 'hour_wh', 0)

def _read(api, counter_id):
    fetch=f"""
    <restapi type="select">
        <table name="iot_energy_counter" alias="c"/>
        <select>
            <field name="device_id" table_alias="c"/>
            <field name="channel" table_alias="c"/>
        </select>
        <filter>
            <condition field="id" alias="c" value="{api.db.escape(counter_id)}"/>
        </filter>
    </restapi>
    """
    rs=api.db.fetchxml(fetch, run_as_system=True, fetch_mode=1)
    return None if rs.get_eof() else rs.get_result()

def _text(value):
    return "" if value==None else str(value).strip()

def _set(data, name, value):
    if name in data:
        data[name]['value']=value
    else:
        data[name]={"value": value}
