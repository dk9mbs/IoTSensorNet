from shared.model import iot_device, iot_device_routing

#
# Action iot_action_shelly_mqtt: switches a Shelly device (Switch.Set over mqtt).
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

    routing=api.db.objects(iot_device_routing).select().where(iot_device_routing.internal_device_id==device_id).to_entity()
    if routing==None:
        api.log.error(f"Devicerouting not found: {device_id}")
        raise api.errors.NotFound(f"Devicerouting not found: {device_id}")

    device=api.db.objects(iot_device).select().where(iot_device.id==routing.external_device_id.value).to_entity()
    if device==None:
        api.log.error(f"Device not found: {device_id}")
        raise api.errors.NotFound(f"Device not found: {device_id}")

    payload={"id": device_id, "src": "iot_restapi/shelly/status", "method": "Switch.Set",
        "params": {"id": 0, "on": input['value']=='on'}}
    api.mqtt.publish(f"{device.id.value}/rpc", api.json.dumps(payload))

    params['output']['status_code']=200
    params['output']['payload']="OK"
