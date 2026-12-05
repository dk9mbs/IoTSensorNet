import iot_common

#
# $app_start: registers the Jinja functions and the device endpoints.
# Templates call the Jinja functions with the variable api, which the restapi
# provides in every template: {{ iot_get_sensor_value(api, 'WOHNTEMP02', 'last_value') }}
# The endpoints are a second address for the action iot_action_device_switch
# (also reachable as POST /api/v1.0/action/iot_action_device_switch).
#
def execute(context, plugin_context, params, api):
    api.template.register_function('iot_get_numeric_sensor_value', iot_common.get_numeric_sensor_value)
    api.template.register_function('iot_get_sensor_value', iot_common.get_sensor_value)
    api.log.info("Init Iot jinja2 functions... done")

    api.endpoint.register("/iot/v1.0/device/<device>/<value>/<command>", action="iot_action_device_switch", methods=['POST'])
    api.endpoint.register("/iot/v1.0/device/<device>/<value>/<port>/<command>", action="iot_action_device_switch", methods=['POST'])
    api.log.info("Add endpoint for control iot devices... done")
