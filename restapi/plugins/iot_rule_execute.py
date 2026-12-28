import iot_lib_datapoint as datapoints

#
# Action iot_rule_execute (docs/smarthome-datapoint-rule.md, 6.3), the rule
# engine. Called by iot_datapoint_after_update:
#   {"datapoint_id": 2, "old": "off", "new": "on"}   actual value changed
#   {"datapoint_id": 1, "event": "single_push"}      event of a button
# Sets the target value of the action datapoint of every matching enabled
# rule, in the order of sorting. Sending is done by iot_datapoint_after_update.
# A rule with condition_datapoint_id runs only if the actual value of that
# datapoint meets condition_operator (=, !=, < or >, empty means =) and
# condition_value. A disabled or missing condition datapoint, or one without
# actual value, does not meet it.
# delayed_action_value and delay (minutes) are passed to the datapoint as plan
# (delayed_target_value, delayed_target_on), executed by
# iot_datapoint_delayed_target. With an empty action_value only the plan is
# written (switch on delay). Without delay a stored plan is removed.
# output: {"rules": [<id of the executed rules>]}
#

ACTION_VALUES=('on', 'off', 'toggle')

def config():
    return {"raise_exception": True}

def execute(context, plugin_context, params, api):
    input=params.get('input') or {}
    datapoint_id=input.get('datapoint_id')
    if datapoint_id==None or datapoint_id=="":
        raise api.errors.BadRequest("Missing datapoint_id")

    if 'event' in input:
        value=input['event']
    elif 'new' in input:
        value=datapoints.normalize_value(input['new'])
    else:
        raise api.errors.BadRequest("Missing new or event")

    executed=[]
    for rule in _rules(api, datapoint_id):
        if rule['trigger_value']!=value:
            continue
        if _run(api, rule):
            executed.append(rule['id'])

    params['output']['rules']=executed

def _rules(api, datapoint_id):
    fetch=f"""
    <restapi type="select">
        <table name="iot_rule" alias="r"/>
        <select>
            <field name="id" table_alias="r"/>
            <field name="name" table_alias="r"/>
            <field name="trigger_value" table_alias="r"/>
            <field name="action_datapoint_id" table_alias="r"/>
            <field name="action_value" table_alias="r"/>
            <field name="delayed_action_value" table_alias="r"/>
            <field name="delay" table_alias="r"/>
            <field name="condition_datapoint_id" table_alias="r"/>
            <field name="condition_operator" table_alias="r"/>
            <field name="condition_value" table_alias="r"/>
        </select>
        <filter type="and">
            <condition field="trigger_datapoint_id" alias="r" value="{api.db.escape(datapoint_id)}" operator="="/>
            <condition field="is_enabled" alias="r" value="0" operator="neq"/>
        </filter>
        <orderby>
            <field name="sorting" alias="r" sort="ASC"/>
            <field name="id" alias="r" sort="ASC"/>
        </orderby>
    </restapi>
    """
    return api.db.fetchxml(fetch, run_as_system=True, fetch_mode=0).get_result()

def _run(api, rule):
    target=datapoints.read(api, rule['action_datapoint_id'])
    if target==None or not datapoints.is_active(target):
        api.log.info(f"Rule {rule['id']}: action datapoint {rule['action_datapoint_id']} missing or disabled")
        return False

    if not _condition_met(api, rule):
        api.log.info(f"Rule {rule['id']}: condition on datapoint {rule['condition_datapoint_id']} not met")
        return False

    delayed=None
    if rule['delayed_action_value'] not in (None, ""):
        delay=datapoints.parse_delay(rule['delay'])
        if rule['delayed_action_value'] not in datapoints.SWITCH_VALUES or delay==None:
            api.log.warning(f"Rule {rule['id']}: invalid delayed_action_value {rule['delayed_action_value']} or delay {rule['delay']}")
            return False
        delayed=datapoints.plan(rule['delayed_action_value'], delay)

    value=rule['action_value']
    if value in (None, "") and delayed!=None:
        api.log.info(f"Rule {rule['id']} ({rule['name']}): datapoint {target['id']} -> {rule['delayed_action_value']} in {delay} min")
        datapoints.set_plan(api, target['id'], delayed)
        return True

    if value not in ACTION_VALUES:
        api.log.warning(f"Rule {rule['id']}: invalid action_value {value}")
        return False

    # toggle is computed from the actual value (5.2, 3)
    if value=='toggle':
        value='off' if target['actual_value']=='on' else 'on'

    api.log.info(f"Rule {rule['id']} ({rule['name']}): datapoint {target['id']} -> {value}")
    datapoints.set_target(api, target['id'], value, delayed=delayed)
    return True

def _condition_met(api, rule):
    datapoint_id=rule.get('condition_datapoint_id')
    if datapoint_id==None or str(datapoint_id)=="":
        return True

    condition=datapoints.read(api, datapoint_id)
    if condition==None or not datapoints.is_active(condition):
        return False

    actual=datapoints.normalize_value(condition['actual_value'])
    if actual==None or actual=="":
        return False
    expected=datapoints.normalize_value(rule['condition_value'])
    operator=rule.get('condition_operator') or '='

    if operator=='=':
        return actual==expected
    if operator=='!=':
        return actual!=expected

    try:
        actual=float(actual)
        expected=float(expected)
    except (TypeError, ValueError):
        return False
    if operator=='<':
        return actual<expected
    if operator=='>':
        return actual>expected
    api.log.warning(f"Rule {rule['id']}: invalid condition_operator {operator}")
    return False
