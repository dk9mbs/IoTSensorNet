import datetime

#
# $timer_every_minute (docs/smarthome-datapoint-rule.md, 6.4): datapoints
# whose target value has been pending for longer than
# iot.datapoint.pending_timeout_sec become nack. No resend, no rule, no alarm.
#

SETTING="iot.datapoint.pending_timeout_sec"
DEFAULT_TIMEOUT_SEC=30

def execute(context, plugin_context, params, api):
    now=datetime.datetime.now()
    limit=now-datetime.timedelta(seconds=_timeout_sec(api))

    fetch=f"""
    <restapi type="update">
        <table name="iot_datapoint"/>
        <fields>
            <field name="ack_state" value="nack"/>
            <field name="ack_on" value="{api.db.escape(now)}"/>
        </fields>
        <filter type="and">
            <condition field="ack_state" value="pending" operator="="/>
            <condition field="ack_on" value="{api.db.escape(limit)}" operator="&lt;="/>
        </filter>
    </restapi>
    """
    api.db.fetchxml(fetch, run_as_system=True)

def _timeout_sec(api):
    value=api.setting.get_value(SETTING, str(DEFAULT_TIMEOUT_SEC))
    try:
        return int(value)
    except (TypeError, ValueError):
        api.log.warning(f"Invalid {SETTING}: {value}, using {DEFAULT_TIMEOUT_SEC}")
        return DEFAULT_TIMEOUT_SEC
