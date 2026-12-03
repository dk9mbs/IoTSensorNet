from iot_lib_device_status import set_power_status

#
# mqtt_message iot_dk9mbs_device_status: status message of a dk9mbs io node, e.g.
# {"id":"ebbeflut","method":"Notify","port":"0","src":"1234567890","status":"off","dst":"iot_restapi/dk9mbs/status"}
#

def _validate(params):
    if 'data' not in params:
        return False
    for name in ['method', 'id', 'src', 'status', 'port']:
        if name not in params['data']:
            return False
    if 'topic' not in params:
        return False

    return True

def execute(context, plugin_context, params, api):
    if not _validate(params):
        api.log.warning(f"Missings params {params}")
        return

    method=params['data']['method']
    if method!="Notify":
        api.log.info(f"Method is not for me: {method}")
        return

    set_power_status(api, params['data']['id'], params['data']['src'], params['data']['status'],
        params['data']['port'], "dk9mbs", "dk9mbs_io_node")
