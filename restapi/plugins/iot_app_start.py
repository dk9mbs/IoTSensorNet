import iot_common

#
# $app_start: registers the Jinja functions.
# Templates call the Jinja functions with the variable api, which the restapi
# provides in every template: {{ iot_get_sensor_value(api, 'WOHNTEMP02', 'last_value') }}
#
def execute(context, plugin_context, params, api):
    api.template.register_function('iot_get_numeric_sensor_value', iot_common.get_numeric_sensor_value)
    api.template.register_function('iot_get_sensor_value', iot_common.get_sensor_value)
    api.log.info("Init Iot jinja2 functions... done")
