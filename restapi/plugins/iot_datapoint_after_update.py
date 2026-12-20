import datetime

import iot_lib_datapoint as datapoints

#
# after iot_datapoint/update (docs/smarthome-datapoint-rule.md, 6.2):
#  actual_value changed: align the target value, ack_state ack, start the rules
#  last_event written:   start the rules with the event (every event)
#  target_value set:     target != actual: send, ack_state pending (nack if
#                        sending fails); target == actual: ack_state ack
# Updates that only write ack_state/ack_on/target_on trigger nothing.
#

def config():
    return {"raise_exception": False}

def execute(context, plugin_context, params, api):
    data=params.get('data', {})
    ids=params.get('affected_record_ids') or []

    if 'actual_value' in data and len(ids)==1:
        _actual_changed(api, ids[0], data['actual_value'])

    if 'last_event' in data and len(ids)==1:
        _event(api, ids[0], data['last_event'].get('value'))

    if 'target_value' in data:
        for datapoint_id in ids:
            _target_changed(api, datapoint_id, 'target_on' not in data)

def _actual_changed(api, datapoint_id, field):
    old=datapoints.normalize_value(field.get('old_value'))
    new=datapoints.normalize_value(field.get('value'))
    if old==new:
        return

    datapoint=datapoints.read(api, datapoint_id)
    if datapoint==None or not datapoints.is_active(datapoint):
        return

    if datapoint['capability']=='switch':
        if datapoint['target_value']!=new:
            # the target update runs this plugin again and sets ack_state ack
            datapoints.set_target(api, datapoint_id, new)
        else:
            datapoints.set_ack_state(api, datapoint, 'ack')

    api.action.call('iot_rule_execute', {"datapoint_id": datapoint_id, "old": old, "new": new}, required=False)

def _event(api, datapoint_id, event):
    if event==None or event=="":
        return

    datapoint=datapoints.read(api, datapoint_id)
    if datapoint==None or not datapoints.is_active(datapoint) or datapoint['capability']!='button':
        return

    api.action.call('iot_rule_execute', {"datapoint_id": datapoint_id, "event": event}, required=False)

def _target_changed(api, datapoint_id, set_target_on):
    datapoint=datapoints.read(api, datapoint_id)
    if datapoint==None or not datapoints.is_active(datapoint):
        return

    target=datapoint['target_value']
    if target==None or target=="":
        return

    values={}
    if set_target_on:
        values['target_on']=datetime.datetime.now()

    if target==datapoint['actual_value']:
        datapoints.set_ack_state(api, datapoint, 'ack', **values)
        return

    try:
        datapoints.send(api, datapoint, target)
    except datapoints.SendError as err:
        api.log.error(f"Datapoint {datapoint_id}: {err}")
        datapoints.set_ack_state(api, datapoint, 'nack', **values)
        return

    # a new command restarts the waiting time, also when it was pending before
    values['ack_on']=datetime.datetime.now()
    datapoints.set_ack_state(api, datapoint, 'pending', **values)
