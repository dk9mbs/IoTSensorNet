#
# after iot_manual_sensor_data/insert (async): copies a manually entered value
# to iot_sensor_data and marks the row as done (status_id 20).
#

def _validate(params):
    if 'data' not in params:
        return False
    for name in ['value', 'id', 'external_sensor_id']:
        if name not in params['data']:
            return False

    return True

def execute(context, plugin_context, params, api):
    if not _validate(params):
        api.log.warning(f"Missings params {params}")
        return

    value=params['data']['value']['value']
    external_sensor_id=params['data']['external_sensor_id']['value']
    id=params['data']['id']['value']

    fetch=f"""
    <restapi type="insert">
        <table name="iot_sensor_data"/>
        <fields>
            <field name="sensor_id" value="{api.db.escape(external_sensor_id)}"/>
            <field name="sensor_namespace" value="manual"/>
            <field name="sensor_value" value="{api.db.escape(value)}"/>
        </fields>
    </restapi>
    """
    api.db.fetchxml(fetch, run_as_system=True)

    fetch=f"""
    <restapi type="update">
        <table name="iot_manual_sensor_data"/>
        <fields>
            <field name="status_id" value="20"/>
        </fields>
        <filter>
            <condition field="id" value="{api.db.escape(id)}"/>
        </filter>
    </restapi>
    """
    api.db.fetchxml(fetch, run_as_system=True)
