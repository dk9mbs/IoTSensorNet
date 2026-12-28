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
# delayed_target_value (on or off) with delay (minutes): plan for later,
#   executed by iot_datapoint_delayed_target. value may be missing then: only
#   the plan is written. value without a plan removes a stored plan.
# toggle is computed from the actual value. Written with the rights of the
# caller, so the caller needs the right to update iot_datapoint.
# output: datapoint_id, name, target_value, actual_value, ack_state, sent,
#   delayed_target_value, delayed_target_on
#

VALUES=('on', 'off', 'toggle')

def config():
    return {"raise_exception": True}

def execute(context, plugin_context, params, api):
    input=params.get('input') or {}

    datapoint_id=input.get('datapoint_id')
    if datapoint_id==None or str(datapoint_id)=="":
        raise api.errors.BadRequest("Missing datapoint_id")
    delayed=_plan(api, input)
    value=input.get('value')
    if value==None and delayed==None:
        raise api.errors.BadRequest("Missing value (or delayed_target_value with delay)")
    if value!=None and value not in VALUES:
        raise api.errors.BadRequest(f"value must be one of {', '.join(VALUES)}")
    ack=input.get('ack', False)
    if not isinstance(ack, bool):
        raise api.errors.BadRequest("ack must be true or false")
    if ack and value==None:
        raise api.errors.BadRequest("ack=true needs a value")

    datapoint=datapoints.read(api, datapoint_id)
    if datapoint==None:
        raise api.errors.NotFound(f"Datapoint {datapoint_id} not found")
    if not datapoints.is_active(datapoint):
        raise api.errors.BadRequest(f"Datapoint {datapoint_id} is disabled")
    if datapoint['capability']!='switch':
        raise api.errors.BadRequest(f"Datapoint {datapoint_id} has the capability {datapoint['capability']}, only switch can be set")

    if value=='toggle':
        value='off' if datapoint['actual_value']=='on' else 'on'

    if value==None:
        datapoints.set_plan(api, datapoint['id'], delayed, run_as_system=False)
        result=datapoints.read(api, datapoint['id'])
        sent=False
    elif ack:
        datapoints.set_confirmed(api, datapoint['id'], value, run_as_system=False, delayed=delayed)
        result=datapoints.read(api, datapoint['id'])
        # same value as before: no update changed anything, a pending or nack
        # target is confirmed anyway
        if result['ack_state']!='ack':
            datapoints.set_ack_state(api, result, 'ack')
            result=datapoints.read(api, datapoint['id'])
        sent=False
    else:
        datapoints.set_target(api, datapoint['id'], value, run_as_system=False, delayed=delayed)
        result=datapoints.read(api, datapoint['id'])
        sent=datapoint['actual_value']!=value and result['ack_state']!='nack'

    params['output'].update({
        "datapoint_id": result['id'],
        "name": result['name'],
        "target_value": _none(result['target_value']),
        "actual_value": _none(result['actual_value']),
        "ack_state": _none(result['ack_state']),
        "sent": sent,
        "delayed_target_value": _none(result['delayed_target_value']),
        "delayed_target_on": _time(result['delayed_target_on']),
    })

# plan of the input, or None without delayed_target_value and delay
def _plan(api, input):
    value=input.get('delayed_target_value')
    delay=input.get('delay')
    if value==None and delay==None:
        return None
    if value==None or delay==None:
        raise api.errors.BadRequest("delayed_target_value and delay must be set together")
    if value not in datapoints.SWITCH_VALUES:
        raise api.errors.BadRequest(f"delayed_target_value must be one of {', '.join(datapoints.SWITCH_VALUES)}")
    minutes=datapoints.parse_delay(delay)
    if minutes==None:
        raise api.errors.BadRequest(f"delay must be a whole number of minutes from 1 to {datapoints.MAX_DELAY}")
    return datapoints.plan(value, minutes)

def _time(value):
    value=_none(value)
    return value.isoformat() if hasattr(value, 'isoformat') else value

def _none(value):
    return None if value=="" else value
