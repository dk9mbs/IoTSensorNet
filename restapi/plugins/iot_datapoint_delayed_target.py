import iot_lib_datapoint as datapoints

#
# $timer_every_minute (docs/smarthome-datapoint-rule.md, 6.8): executes due
# plans of datapoints (delayed_target_value, delayed_target_on): the planned
# value becomes the target value, iot_datapoint_after_update sends it.
# The plan stays until the device confirms the value, so an unreachable
# device gets the command again every minute. These repetitions only send,
# ack_state is not touched: it becomes and stays nack (iot_datapoint_pending_timeout)
# until the device answers. Without an origin that can be
# sent to nothing would ever confirm: the plan is executed once (nack).
# A plan of a disabled datapoint is removed without switching.
#

def config():
    return {"raise_exception": False}

def execute(context, plugin_context, params, api):
    for datapoint in datapoints.read_due_plans(api):
        # one faulty datapoint must not stop the others
        try:
            _execute_plan(api, datapoint)
        except Exception as err:
            api.log.error(f"Datapoint {datapoint['id']}: delayed target value failed: {err}")

def _execute_plan(api, datapoint):
    if not datapoints.is_active(datapoint):
        api.log.warning(f"Datapoint {datapoint['id']} is disabled, delayed target value removed")
        datapoints.set_plan(api, datapoint['id'], datapoints.NO_PLAN)
        return

    value=datapoint['delayed_target_value']
    can_send=datapoints.has_send_origin(datapoint)
    if can_send and datapoint['target_value']==value and datapoint['actual_value']!=value:
        api.log.info(f"Datapoint {datapoint['id']}: delayed target value {value} not confirmed, sent again")
        datapoints.send(api, datapoint, value)
        return

    api.log.info(f"Datapoint {datapoint['id']}: delayed target value {value}")
    datapoints.execute_plan(api, datapoint, keep_plan=can_send)
