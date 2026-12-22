import iot_lib_datapoint as datapoints

#
# Action iot_datapoint_set (docs/smarthome-datapoint-rule.md, 6.6), also the
# MCP tool smarthome_set_datapoint:
#   {"datapoint_id": 63, "value": "on"|"off"|"toggle", "ack": false}
# ack=false: sets the target value, iot_datapoint_after_update sends it
#   (pending, then ack or nack by the device). Does not wait.
# ack=true: feedback without sending, e.g. of an own plugin (origin action)
#   or for a datapoint used as variable: target and actual value in one
#   update, then ack and the rules like after a status message.
# toggle is computed from the actual value. Written with the rights of the
# caller, so the caller needs the right to update iot_datapoint.
# output: datapoint_id, name, target_value, actual_value, ack_state, sent
#

VALUES=('on', 'off', 'toggle')

def config():
    return {"raise_exception": True}

def execute(context, plugin_context, params, api):
    input=params.get('input') or {}

    datapoint_id=input.get('datapoint_id')
    if datapoint_id==None or str(datapoint_id)=="":
        raise api.errors.BadRequest("Missing datapoint_id")
    value=input.get('value')
    if value not in VALUES:
        raise api.errors.BadRequest(f"value must be one of {', '.join(VALUES)}")
    ack=input.get('ack', False)
    if not isinstance(ack, bool):
        raise api.errors.BadRequest("ack must be true or false")

    datapoint=datapoints.read(api, datapoint_id)
    if datapoint==None:
        raise api.errors.NotFound(f"Datapoint {datapoint_id} not found")
    if not datapoints.is_active(datapoint):
        raise api.errors.BadRequest(f"Datapoint {datapoint_id} is disabled")
    if datapoint['capability']!='switch':
        raise api.errors.BadRequest(f"Datapoint {datapoint_id} has the capability {datapoint['capability']}, only switch can be set")

    if value=='toggle':
        value='off' if datapoint['actual_value']=='on' else 'on'

    if ack:
        datapoints.set_confirmed(api, datapoint['id'], value, run_as_system=False)
        result=datapoints.read(api, datapoint['id'])
        # same value as before: no update changed anything, a pending or nack
        # target is confirmed anyway
        if result['ack_state']!='ack':
            datapoints.set_ack_state(api, result, 'ack')
            result=datapoints.read(api, datapoint['id'])
        sent=False
    else:
        datapoints.set_target(api, datapoint['id'], value, run_as_system=False)
        result=datapoints.read(api, datapoint['id'])
        sent=datapoint['actual_value']!=value and result['ack_state']!='nack'

    params['output'].update({
        "datapoint_id": result['id'],
        "name": result['name'],
        "target_value": _none(result['target_value']),
        "actual_value": _none(result['actual_value']),
        "ack_state": _none(result['ack_state']),
        "sent": sent,
    })

def _none(value):
    return None if value=="" else value
