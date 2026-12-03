from core.context import ContextProxy
from core.plugin import Plugin

import iot_common

#
# Jinja functions of the solution (registered by iot_app_start).
#
# Templates call them with the variable "context". In portal pages that is
# the real Context of the request, in iot_action_display it is the plugin
# facade api. A real Context gets its own facade here, so the logic in
# iot_common only knows api.
#
# Helper module of the old kind: it imports from core, because Jinja calls
# template functions with the real Context (open point for restapi stage 5).
#

def _api(context):
    if hasattr(context, "db"):
        return context

    return Plugin.create_api(context, ContextProxy(context), {}, __name__)

def get_numeric_sensor_value(context, sensor_id, field_name, format="", default_value=0):
    return iot_common.get_numeric_sensor_value(_api(context), sensor_id, field_name, format=format, default_value=default_value)

def get_sensor_value(context, sensor_id, field_name, default_value=""):
    return iot_common.get_sensor_value(_api(context), sensor_id, field_name, default_value=default_value)
