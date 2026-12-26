import datetime
import time

#
# mqtt_message iot_shelly_events (docs/energy-counter.md): consumption per hour
# from the energy counters of the Shellys. Only counters with a row in
# iot_energy_counter and a device channel are used, the row holds the last
# counter and the consumption of the current hour.
#
# The first message of a new hour closes the old one: its increase still counts
# for the old hour, nothing is divided. A counter lower than the last one was
# reset (power failure), then the new counter is the increase.
#

NAMESPACE="shelly.energy.hourly"
STATUS_METHODS=('NotifyStatus', 'NotifyFullStatus')
HOUR=3600
MAX_FUTURE_SEC=300

def execute(context, plugin_context, params, api):
    data=params.get('data')
    if not isinstance(data, dict) or 'src' not in data or data.get('method') not in STATUS_METHODS:
        return

    status=data.get('params')
    if not isinstance(status, dict):
        return

    totals=_read_totals(status)
    if totals=={}:
        return

    ts=_timestamp(status)
    for counter in _read_counters(api, data['src']):
        if counter['channel'] in totals:
            _count(api, counter, totals[counter['channel']], ts)

#
# {channel: total in Wh} of all components with an energy counter:
# switch:0, pm1:0, cover:0 {"aenergy": {"total"}} and em1data:0 {"total_act_energy"}
#
def _read_totals(status):
    result={}
    for key, component in status.items():
        if ":" not in str(key) or not isinstance(component, dict):
            continue
        total=component.get('total_act_energy')
        if total==None and isinstance(component.get('aenergy'), dict):
            total=component['aenergy'].get('total')
        if isinstance(total, (int, float)) and not isinstance(total, bool):
            result[str(key).split(":", 1)[1]]=float(total)
    return result

#
# Without a valid clock (after a restart until the time is synchronized) the
# time of receipt. NotifyFullStatus then has sys.unixtime null, but a ts from
# the time before the restart.
#
def _timestamp(status):
    now=time.time()
    ts=status.get('ts')
    sys=status.get('sys')
    if isinstance(sys, dict) and 'unixtime' in sys and sys['unixtime']==None:
        return now
    if not isinstance(ts, (int, float)) or ts<1600000000 or ts>now+MAX_FUTURE_SEC:
        return now
    return float(ts)

def _count(api, counter, total, ts):
    if counter['last_ts'] in (None, "") or counter['last_total'] in (None, ""):
        _save(api, counter['id'], total, ts, 0)
        return

    last_ts=float(counter['last_ts'])
    last_total=float(counter['last_total'])
    # older message from another lane of the msgservice: would look like a reset
    if ts<last_ts:
        return

    increase=total-last_total if total>=last_total else total
    hour_wh=float(counter['hour_wh'] or 0)+increase

    if int(ts//HOUR)>int(last_ts//HOUR):
        # first the value, then the counter: if the insert fails, the next message tries again
        _insert(api, counter['sensor_id'], hour_wh/1000, last_ts//HOUR*HOUR)
        hour_wh=0

    _save(api, counter['id'], total, ts, hour_wh)

def _read_counters(api, device_id):
    fetch=f"""
    <restapi type="select">
        <table name="iot_energy_counter" alias="c"/>
        <select>
            <field name="id" table_alias="c"/>
            <field name="channel" table_alias="c"/>
            <field name="sensor_id" table_alias="c"/>
            <field name="last_total" table_alias="c"/>
            <field name="last_ts" table_alias="c"/>
            <field name="hour_wh" table_alias="c"/>
        </select>
        <filter type="and">
            <condition field="device_id" alias="c" value="{api.db.escape(device_id)}"/>
            <condition field="is_enabled" alias="c" value="-1"/>
            <condition field="device_channel_id" alias="c" operator="notnull"/>
        </filter>
    </restapi>
    """
    return api.db.fetchxml(fetch, run_as_system=True, fetch_mode=0).get_result() or []

def _save(api, id, total, ts, hour_wh):
    last_on=datetime.datetime.fromtimestamp(ts).replace(microsecond=0)
    fetch=f"""
    <restapi type="update">
        <table name="iot_energy_counter"/>
        <fields>
            <field name="last_total" value="{total:.3f}"/>
            <field name="last_ts" value="{ts:.3f}"/>
            <field name="last_on" value="{last_on}"/>
            <field name="hour_wh" value="{hour_wh:.3f}"/>
        </fields>
        <filter>
            <condition field="id" value="{id}"/>
        </filter>
    </restapi>
    """
    api.db.fetchxml(fetch, run_as_system=True)

# created_on: begin of the hour in local time, as in the values of the ioBroker
def _insert(api, sensor_id, kwh, hour_ts):
    fetch=f"""
    <restapi type="insert">
        <table name="iot_sensor_data"/>
        <fields>
            <field name="sensor_id" value="{api.db.escape(sensor_id)}"/>
            <field name="sensor_namespace" value="{NAMESPACE}"/>
            <field name="sensor_value" value="{kwh:.4f}"/>
            <field name="created_on" value="{datetime.datetime.fromtimestamp(hour_ts)}"/>
        </fields>
    </restapi>
    """
    api.db.fetchxml(fetch, run_as_system=True)
