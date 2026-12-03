import iot_common

#
# mqtt_message iot_sys_pong: sets last_heard_on, version and ip address of a node.
#

def _validate(params):
    if 'data' not in params:
        return False
    for name in ['node_name', 'node_version', 'ip_address']:
        if name not in params['data']:
            return False

    return True

def execute(context, plugin_context, params, api):
    if not _validate(params):
        api.log.warning(f"Missings params")
        return

    node_name=params['data']['node_name']

    iot_common.set_node_last_heard(api, node_name)
    iot_common.set_node_version(api, node_name, params['data']['node_version'])
    iot_common.set_ip_address(api, node_name, params['data']['ip_address'])
