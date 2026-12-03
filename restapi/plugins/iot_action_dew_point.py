from iot_lib_dew_point import iot_LibDewPoint

#
# Action iot_action_dew_point: dew point from temperature and relative humidity.
#

def config():
    return {"raise_exception": True}

def execute(context, plugin_context, params, api):
    params['output']['success']=False

    input=params.get('input', {})
    if 'temperature' not in input or 'humidity' not in input:
        api.log.error(f"Missings params")
        return

    temperatur=float(input['temperature'])
    humidity=float(input['humidity'])

    dew_point=iot_LibDewPoint(temperatur, humidity)
    dew_point.calc()

    params['output']['success']=True
    params['output']['dew_point']=dew_point.get_dew_point()
    params['output']['temperatur']=temperatur
    params['output']['humidity']=humidity
