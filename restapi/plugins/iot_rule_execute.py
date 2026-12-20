import iot_lib_datapoint as datapoints

#
# Action iot_rule_execute (docs/smarthome-datapoint-rule.md, 6.3), the rule
# engine. Called by iot_datapoint_after_update:
#   {"datapoint_id": 2, "old": "off", "new": "on"}   actual value changed
#   {"datapoint_id": 1, "event": "single_push"}      event of a button
# Sets the target value of the action datapoint of every matching enabled
# rule, in the order of sorting. Sending is done by iot_datapoint_after_update.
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

    value=rule['action_value']
    if value not in ACTION_VALUES:
        api.log.warning(f"Rule {rule['id']}: invalid action_value {value}")
        return False

    # toggle is computed from the actual value (5.2, 3)
    if value=='toggle':
        value='off' if target['actual_value']=='on' else 'on'

    api.log.info(f"Rule {rule['id']} ({rule['name']}): datapoint {target['id']} -> {value}")
    datapoints.set_target(api, target['id'], value)
    return True
