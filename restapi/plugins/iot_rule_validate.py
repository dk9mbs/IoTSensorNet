import iot_lib_datapoint as datapoints

#
# before iot_rule/insert and iot_rule/update (docs/smarthome-datapoint-rule.md,
# 4.2): the action datapoint must have the capability switch, action_value
# must be on, off or toggle, trigger and action datapoint must differ.
# delayed_action_value (on or off) and delay (minutes) are set together, then
# action_value may be empty, and such a rule may act on its own trigger
# ("light on -> off after 30 minutes").
# trigger_value must fit the capability of the trigger datapoint (4.1):
# fixed values for switch, contact and button, a number in the normalized
# form for sensor (1, not 1.0). Other capabilities are not checked.
# Optional condition (4.2): condition_datapoint_id and condition_value are set
# together, condition_operator is =, != (value like trigger_value), < or >
# (only sensor, a number), empty means =.
# An update is checked with the stored values of the fields it does not set.
#

ACTION_VALUES=('on', 'off', 'toggle')
TRIGGER_VALUES={
    "switch": ('on', 'off'),
    "contact": ('open', 'closed'),
    "button": ('single_push', 'double_push', 'triple_push', 'long_push', 'btn_down', 'btn_up'),
}
REQUIRED_FIELDS=['trigger_datapoint_id', 'trigger_value', 'action_datapoint_id']
ACTION_FIELDS=['action_value', 'delayed_action_value', 'delay']
CONDITION_FIELDS=['condition_datapoint_id', 'condition_operator', 'condition_value']
FIELDS=REQUIRED_FIELDS+ACTION_FIELDS+CONDITION_FIELDS
CONDITION_OPERATORS=('=', '!=', '<', '>')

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
    for name in REQUIRED_FIELDS:
        if str(rule.get(name) or "")=="":
            raise api.errors.BadRequest(f"Missing {name}")

    _check_action(api, rule)

    if _text(rule.get('action_value'))!="" and str(rule['trigger_datapoint_id'])==str(rule['action_datapoint_id']):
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

    _check_condition(api, rule)

def _check_action(api, rule):
    value=_text(rule.get('action_value'))
    delayed_value=_text(rule.get('delayed_action_value'))
    delay=_text(rule.get('delay'))

    if (delayed_value=="")!=(delay==""):
        raise api.errors.BadRequest("delayed_action_value and delay must be set together")
    if delayed_value!="":
        if delayed_value not in datapoints.SWITCH_VALUES:
            raise api.errors.BadRequest(f"delayed_action_value must be one of {', '.join(datapoints.SWITCH_VALUES)}")
        if datapoints.parse_delay(delay)==None:
            raise api.errors.BadRequest(f"delay must be a whole number of minutes from 1 to {datapoints.MAX_DELAY}")

    if value=="":
        if delayed_value=="":
            raise api.errors.BadRequest("Missing action_value (or delayed_action_value with delay)")
    elif value not in ACTION_VALUES:
        raise api.errors.BadRequest(f"action_value must be one of {', '.join(ACTION_VALUES)}")

def _check_condition(api, rule):
    datapoint_id=_text(rule.get('condition_datapoint_id'))
    operator=_text(rule.get('condition_operator'))
    value=_text(rule.get('condition_value'))

    if datapoint_id=="":
        if operator!="" or value!="":
            raise api.errors.BadRequest("condition_operator and condition_value need a condition_datapoint_id")
        return
    if value=="":
        raise api.errors.BadRequest("Missing condition_value")
    if operator=="":
        operator='='
    if operator not in CONDITION_OPERATORS:
        raise api.errors.BadRequest(f"condition_operator must be one of {', '.join(CONDITION_OPERATORS)}")

    condition=datapoints.read(api, datapoint_id)
    if condition==None:
        raise api.errors.BadRequest(f"Condition datapoint {datapoint_id} not found")

    if operator in ('<', '>'):
        if condition['capability']!='sensor':
            raise api.errors.BadRequest(f"condition_operator {operator} needs a condition datapoint with the capability sensor")
        if not _is_number(datapoints.normalize_value(value)):
            raise api.errors.BadRequest("condition_value must be a number")
        return

    if condition['capability']=='button':
        raise api.errors.BadRequest("A button has no actual value, it cannot be a condition")
    _check_trigger_value(api, condition['capability'], value, "condition_value")

def _text(value):
    return "" if value==None else str(value).strip()

def _check_trigger_value(api, capability, value, field="trigger_value"):
    if capability in TRIGGER_VALUES:
        if value not in TRIGGER_VALUES[capability]:
            raise api.errors.BadRequest(f"{field} for {capability} must be one of {', '.join(TRIGGER_VALUES[capability])}")
        return

    if capability=='sensor':
        normalized=datapoints.normalize_value(value)
        if not _is_number(normalized):
            raise api.errors.BadRequest(f"{field} for sensor must be a number")
        if normalized!=value:
            raise api.errors.BadRequest(f"{field} for sensor must be written as {normalized}")

def _is_number(value):
    try:
        float(value)
    except (TypeError, ValueError):
        return False
    return value.lower() not in ('nan', 'inf', '-inf', 'infinity', '-infinity')
