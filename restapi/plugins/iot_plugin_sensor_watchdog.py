#
# $timer_every_minute: creates an alert (action api_create_alert of restapi)
# if sensors with notify set have not sent a value for 10 minutes.
#

def execute(context, plugin_context, params, api):
    if 'input' not in params:
        api.log.warning(f"Missings params")
        return

    fetch=f"""
    <restapi type="select">
        <table name="iot_sensor" alias="a"/>
        <select>
            <field name="id" table_alias="a"/>
            <field name="description" table_alias="a"/>
            <field name="last_value" table_alias="a"/>
            <field name="last_value_on" table_alias="a"/>
            <field name="unit" table_alias="a"/>
        </select>

        <filter type="and">
            <condition field="last_value" value="0" operator="notnull" />
            <condition field="last_value_on" value="10" operator="olderThenXMinutes" />
            <condition field="notify" value="0" operator="neq" />
        </filter>
    </restapi>
    """
    rs=api.db.fetchxml(fetch, run_as_system=True, fetch_mode=0)

    if not rs.get_eof():
        api.action.call("api_create_alert", {"subject": "IOT Sensor Fehler (Watchdog)",
            "msg_text": "Ein oder mehrere Sensoren liefern keine Messwerte!",
            "tag": "iot-sensor-watchdog-error", "status_id": 1})
