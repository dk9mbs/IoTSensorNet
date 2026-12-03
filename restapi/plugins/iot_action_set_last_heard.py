import iot_common

#
# Action iot_action_set_last_heard: sets last_heard_on and version of a node.
#

def execute(context, plugin_context, params, api):
    input=params.get('input', {})
    if 'node_name' not in input or 'node_version' not in input:
        api.log.warning(f"Missings params")
        return

    node_name=input['node_name']

    iot_common.set_node_last_heard(api, node_name)
    iot_common.set_node_version(api, node_name, input['node_version'])

    params['output']=""
