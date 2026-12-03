from iot_lib_device_status import set_power_status

#
# mqtt_message iot_shelly: Switch.Set of a Shelly device (topic <external id>/...).
#

def _validate(params):
    if 'data' not in params:
        return False
    for name in ['method', 'id', 'params']:
        if name not in params['data']:
            return False
    if 'topic' not in params:
        return False

    return True

def execute(context, plugin_context, params, api):
    if not _validate(params):
        api.log.warning(f"Missings params {params}")
        return

    shelly_method=params['data']['method']
    if shelly_method!="Switch.Set":
        api.log.info(f"Method is not for me: {shelly_method}")
        return

    shelly_external_id=params['topic'].split("/")[0]
    internal_value="off"
    if params['data']['params'].get('on')==True:
        internal_value="on"

    set_power_status(api, params['data']['id'], shelly_external_id, internal_value, 0,
        "shelly", "shellyplus1")
