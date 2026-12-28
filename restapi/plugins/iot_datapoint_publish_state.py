#
# after iot_datapoint/insert, update and delete
# (docs/smarthome-datapoint-rule.md, 6.5): state of the datapoint for a
# dashboard, retained, on broker profile default like the other pushes:
#   restapi/<instance>/solution/iot/event/iot_datapoint/state/<id>
# Always the full state (read again), sent if one of STATE_FIELDS is part of
# the change, also for updates of many datapoints (nack of
# iot_datapoint_pending_timeout). A deleted datapoint gets an empty retained
# message, the topic disappears. Events of buttons go without retain to
#   restapi/<instance>/solution/iot/event/iot_datapoint/event/<id>
# Runs after iot_datapoint_after_update (sorting 200): its nested updates are
# sent first, the last message has the final state. Errors are only logged.
#

TOPIC="restapi/{instance}/solution/iot/event/iot_datapoint/{kind}/{id}"
STATE_FIELDS=['name', 'room_id', 'capability', 'target_value', 'actual_value', 'ack_state', 'is_enabled',
    'delayed_target_value', 'delayed_target_on']

def config():
    return {"raise_exception": False}

def execute(context, plugin_context, params, api):
    trigger=plugin_context.get('trigger')
    data=params.get('data', {})

    if trigger=='insert':
        datapoint_id=(data.get('id') or {}).get('value')
        if datapoint_id!=None:
            _publish_state(api, datapoint_id)
        return

    ids=params.get('affected_record_ids')
    if ids==None:
        if params.get('affected_record_ids_truncated'):
            api.log.warning("Too many datapoints changed, state not published")
        return

    if trigger=='delete':
        for datapoint_id in ids:
            _publish(api, "state", datapoint_id, "", retain=True)
        return

    if any(name in data for name in STATE_FIELDS):
        for datapoint_id in ids:
            _publish_state(api, datapoint_id)

    event=(data.get('last_event') or {}).get('value')
    if event!=None and str(event)!="":
        for datapoint_id in ids:
            _publish_event(api, datapoint_id, str(event))

def _read(api, datapoint_id):
    fetch=f"""
    <restapi type="select">
        <table name="iot_datapoint" alias="d"/>
        <joins>
            <join type="left" table="iot_room" alias="r" condition="d.room_id=r.id"/>
        </joins>
        <select>
            <field name="id" table_alias="d"/>
            <field name="name" table_alias="d"/>
            <field name="capability" table_alias="d"/>
            <field name="name" table_alias="r" alias="room"/>
            <field name="target_value" table_alias="d"/>
            <field name="actual_value" table_alias="d"/>
            <field name="actual_on" table_alias="d"/>
            <field name="ack_state" table_alias="d"/>
            <field name="ack_on" table_alias="d"/>
            <field name="is_enabled" table_alias="d"/>
            <field name="delayed_target_value" table_alias="d"/>
            <field name="delayed_target_on" table_alias="d"/>
        </select>
        <filter>
            <condition field="id" alias="d" value="{api.db.escape(datapoint_id)}"/>
        </filter>
    </restapi>
    """
    rs=api.db.fetchxml(fetch, run_as_system=True, fetch_mode=1)
    if rs.get_eof():
        return None
    return rs.get_result()

def _publish_state(api, datapoint_id):
    row=_read(api, datapoint_id)
    if row==None:
        return
    state={
        "id": row['id'],
        "name": row['name'],
        "capability": row['capability'],
        "room": _none(row['room']),
        "target_value": _none(row['target_value']),
        "actual_value": _none(row['actual_value']),
        "actual_on": _none(row['actual_on']),
        "ack_state": _none(row['ack_state']),
        "ack_on": _none(row['ack_on']),
        "is_enabled": row['is_enabled']!=0,
        "delayed_target_value": _none(row['delayed_target_value']),
        "delayed_target_on": _none(row['delayed_target_on']),
    }
    _publish(api, "state", datapoint_id, api.json.dumps(state), retain=True)

def _publish_event(api, datapoint_id, event):
    row=_read(api, datapoint_id)
    if row==None:
        return
    payload={"id": row['id'], "name": row['name'], "event": event, "on": _none(row['actual_on'])}
    _publish(api, "event", datapoint_id, api.json.dumps(payload), retain=False)

def _publish(api, kind, datapoint_id, payload, retain):
    topic=TOPIC.format(instance=api.instance_id, kind=kind, id=datapoint_id)
    try:
        api.mqtt.publish(topic, payload, retain=retain)
    except Exception as err:
        api.log.error(f"Publish to {topic} failed: {err}")

# NULL comes back as "" (Recordset.get_result)
def _none(value):
    return None if value=="" or value==None else value
