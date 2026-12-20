import iot_lib_datapoint as datapoints

#
# before iot_rule/insert and iot_rule/update (docs/smarthome-datapoint-rule.md,
# 4.2): the action datapoint must have the capability switch, action_value
# must be on, off or toggle, trigger and action datapoint must differ.
# trigger_value must fit the capability of the trigger datapoint (4.1):
# fixed values for switch, contact and button, a number in the normalized
# form for sensor (1, not 1.0). Other capabilities are not checked.
# An update is checked with the stored values of the fields it does not set.
#

ACTION_VALUES=('on', 'off', 'toggle')
TRIGGER_VALUES={
    "switch": ('on', 'off'),
    "contact": ('open', 'closed'),
    "button": ('single_push', 'double_push', 'triple_push', 'long_push', 'btn_down', 'btn_up'),
}
FIELDS=['trigger_datapoint_id', 'trigger_value', 'action_datapoint_id', 'action_value']

def config():
    return {"raise_exception": True}

def execute(context, plugin_context, params, api):
    data=params.get('data', {})
    new={name: data[name]['value'] for name in FIELDS if name in data}

    if plugin_context.get('trigger')=='update':
        if not any(name in new for name in FIELDS):
            return
        ids=params.get('affected_record_ids') or []
        for rule_id in ids:
            rule=_read(api, rule_id)
            if rule!=None:
                _check(api, {**rule, **new})
        return

    _check(api, new)

def _read(api, rule_id):
    rs=api.db.by_alias("iot_rule", id=rule_id, type="select", fetch_mode=1, run_as_system=True)
    if rs.get_eof():
        return None
    return rs.get_result()

def _check(api, rule):
    for name in FIELDS:
        if str(rule.get(name) or "")=="":
            raise api.errors.BadRequest(f"Missing {name}")

    if rule['action_value'] not in ACTION_VALUES:
        raise api.errors.BadRequest(f"action_value must be one of {', '.join(ACTION_VALUES)}")

    if str(rule['trigger_datapoint_id'])==str(rule['action_datapoint_id']):
        raise api.errors.BadRequest("Trigger and action datapoint must differ")

    trigger=datapoints.read(api, rule['trigger_datapoint_id'])
    if trigger==None:
        raise api.errors.BadRequest(f"Trigger datapoint {rule['trigger_datapoint_id']} not found")
    _check_trigger_value(api, trigger['capability'], str(rule['trigger_value']))

    action=datapoints.read(api, rule['action_datapoint_id'])
    if action==None:
        raise api.errors.BadRequest(f"Action datapoint {rule['action_datapoint_id']} not found")
    if action['capability']!='switch':
        raise api.errors.BadRequest(f"Action datapoint must have the capability switch, not {action['capability']}")

def _check_trigger_value(api, capability, value):
    if capability in TRIGGER_VALUES:
        if value not in TRIGGER_VALUES[capability]:
            raise api.errors.BadRequest(f"trigger_value for {capability} must be one of {', '.join(TRIGGER_VALUES[capability])}")
        return

    if capability=='sensor':
        normalized=datapoints.normalize_value(value)
        if not _is_number(normalized):
            raise api.errors.BadRequest("trigger_value for sensor must be a number")
        if normalized!=value:
            raise api.errors.BadRequest(f"trigger_value for sensor must be written as {normalized}")

def _is_number(value):
    try:
        float(value)
    except (TypeError, ValueError):
        return False
    return value.lower() not in ('nan', 'inf', '-inf', 'infinity', '-infinity')
