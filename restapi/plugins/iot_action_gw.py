import requests

from iot_common import IotLocation

#
# Action iot_action_gw: switches a device (vendor tuya) over the local
# gateway of its location, by http or mqtt.
#

REQUIRED=['session_id', 'device', 'value', 'command']

def config():
    return {"raise_exception": True}

def execute(context, plugin_context, params, api):
    input=params.get('input', {})
    missing=[name for name in REQUIRED if name not in input]
    if missing:
        raise api.errors.BadRequest(f"Missing params: {', '.join(missing)}")

    port=input.get('port', 0)
    config=plugin_context.get('config', {}) or {}

    location=IotLocation(api, input['device'])
    protocol=location.get_location_gateway_protocol()
    url=location.get_location_gateway_url()
    topic=location.get_location_gateway_topic()

    if protocol=="http":
        timeout=int(config.get("timeout", "15"))

        url=url.replace("$session_id$", str(input['session_id']))
        url=url.replace("$device$", str(input['device']))
        url=url.replace("$command$", str(input['command']))
        url=url.replace("$value$", str(input['value']))
        url=url.replace("$port$", str(port))
        r=requests.get(url, json={}, timeout=timeout)

        params['output']['status_code']=r.status_code
        params['output']['payload']=r.text
    elif protocol=="mqtt":
        payload={"session_id": input['session_id'], "internal_device_id": input['device'],
            "attribute": input['command'], "value": input['value'], "port": port}
        api.mqtt.publish(topic, api.json.dumps(payload))

        params['output']['status_code']=200
        params['output']['payload']=""
