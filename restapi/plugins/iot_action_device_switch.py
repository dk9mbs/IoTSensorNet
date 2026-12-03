from shared.model import iot_device, iot_device_routing

#
# Action iot_action_device_switch: switches a device over the action of its
# vendor. Also reachable as /iot/v1.0/device/<device>/<value>[/<port>]/<command>
# (registered by iot_app_start).
#
# input: device (internal_device_id), value, command, optional port and session_id
#

# vendor -> action that switches the device (api_event_handler: publisher=<action>, event=execute)
VENDOR_ACTIONS={
    'tuya': 'iot_action_gw',
    'shelly': 'iot_action_shelly_mqtt',
    'dk9mbs': 'iot_action_dk9mbs_mqtt',
}

REQUIRED=['device', 'value', 'command']

def config():
    return {"raise_exception": True}

def execute(context, plugin_context, params, api):
    input=params.get('input', {})
    missing=[name for name in REQUIRED if name not in input]
    if missing:
        raise api.errors.BadRequest(f"Missing params: {', '.join(missing)}")

    if 'session_id' not in input or input['session_id']=="":
        input['session_id']=context.get_session_id()
    if 'port' not in input:
        input['port']=0

    routing=api.db.objects(iot_device_routing).select().where(iot_device_routing.internal_device_id==input['device']). \
        to_entity()
    if routing==None:
        raise api.errors.NotFound(f"Routing not found for device: {input['device']}")

    device=api.db.objects(iot_device).select().where(iot_device.id==routing.external_device_id.value).to_entity()
    if device==None:
        raise api.errors.NotFound(f"Device not found: {routing.external_device_id.value}")

    action=VENDOR_ACTIONS.get(device.vendor_id.value)
    if action==None:
        raise api.errors.BadRequest(f"Vendor not supported: {device.vendor_id.value}")

    output=api.action.call(action, input)
    params['output'].update(output or {})
