import iot_common

#
# Action iot_get_node_display_text: renders iot_node.display_template for a
# node and sets last_heard_on (and version). The output is the text itself.
#
# In the template, "context" is the plugin facade: the Jinja functions
# iot_get_sensor_value/iot_get_numeric_sensor_value take it as first argument.
#

def execute(context, plugin_context, params, api):
    input=params.get('input', {})
    if 'node_name' not in input:
        api.log.warning(f"Missings params")
        return

    node_name=input['node_name']
    display_text=""

    rs=iot_common.get_node_by_node_name(api, node_name)
    iot_common.set_node_last_heard(api, node_name)

    if 'node_version' in input:
        iot_common.set_node_version(api, node_name, input['node_version'])

    if not rs.get_eof():
        display_text=rs.get_result()['display_template'] or ""

    template=api.template.from_string(display_text)
    display_text=template.render({"rs": rs, "context": api, "api": api})
    rs.close()

    display_text=display_text.replace("\"","").encode("utf-8","ignore").decode("ascii","ignore")
    params['output']=display_text
