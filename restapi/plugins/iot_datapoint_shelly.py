import iot_lib_datapoint as datapoints

#
# mqtt_message iot_shelly_events (docs/smarthome-datapoint-rule.md, 6.1):
# NotifyStatus/NotifyFullStatus of a Shelly (Gen2) write the actual value
# of the datapoints with origin device_id (= src) and channel, NotifyEvent
# of an input (component input:<n>) the event of the button. Runs next to
# iot_plugin_shelly_notify_status, which stays unchanged.
#

STATUS_METHODS=('NotifyStatus', 'NotifyFullStatus')

def execute(context, plugin_context, params, api):
    data=params.get('data')
    if not isinstance(data, dict) or 'src' not in data:
        return

    method=data.get('method')
    if method=='NotifyEvent':
        _events(api, data)
        return

    if method not in STATUS_METHODS:
        return

    status=data.get('params')
    if not isinstance(status, dict):
        return

    for key, switch in status.items():
        if not str(key).startswith("switch:"):
            continue
        # partial status (e.g. only the power) without output: nothing to do
        if not isinstance(switch, dict) or 'output' not in switch:
            continue

        channel=str(key).split(":", 1)[1]
        datapoints.set_actual(api, {"device_id": data['src'], "channel": channel}, "on" if switch['output'] else "off")

def _events(api, data):
    events=(data.get('params') or {}).get('events')
    if not isinstance(events, list):
        return

    for event in events:
        if not isinstance(event, dict):
            continue
        component=str(event.get('component', ''))
        if not component.startswith("input:") or not event.get('event'):
            continue

        channel=component.split(":", 1)[1]
        datapoints.set_event(api, {"device_id": data['src'], "channel": channel}, event['event'])
