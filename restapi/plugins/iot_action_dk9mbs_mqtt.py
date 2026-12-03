from shared.model import iot_device, iot_device_routing

from iot_common import IotLocation

#
# Action iot_action_dk9mbs_mqtt: switches a dk9mbs io node over mqtt.
#

REQUIRED=['session_id', 'device', 'value', 'command']

def config():
    return {"raise_exception": True}

def execute(context, plugin_context, params, api):
    input=params.get('input', {})
    missing=[name for name in REQUIRED if name not in input]
    if missing:
        raise api.errors.BadRequest(f"Missing params: {', '.join(missing)}")

    device_id=input['device']
    port=input.get('port', 0)

    routing=api.db.objects(iot_device_routing).select().where(iot_device_routing.internal_device_id==device_id).to_entity()
    if routing==None:
        api.log.error(f"Devicerouting not found: {device_id}")
        raise api.errors.NotFound(f"Devicerouting not found: {device_id}")

    device=api.db.objects(iot_device).select().where(iot_device.id==routing.external_device_id.value).to_entity()
    if device==None:
        api.log.error(f"Device not found: {device_id}")
        raise api.errors.NotFound(f"Device not found: {device_id}")

    # the device needs a location (raises if there is none)
    IotLocation(api, device_id)

    payload={"id": device_id, "method": "Switch.Set", "port": str(port),
        "src": "restapi/solution/iot/dk9mbs/status/rpc", "status": input['value']}
    api.mqtt.publish(f"restapi/solution/iot/dk9mbs/switch/{device.id.value}/rpc", api.json.dumps(payload))

    params['output']['status_code']=200
    params['output']['payload']="OK"
