import datetime
import re

import iot_lib_bthome as bthome
import iot_lib_datapoint as datapoints

#
# mqtt_message iot_shelly_bthome (docs/smarthome-datapoint-rule.md, 6.1.2):
# BTHome devices (Shelly BLU H&T, Door/Window, Motion, Wall Switch), received by a Shelly
# with the BLE script of the ioBroker Shelly adapter.
#   <topic_prefix>/events/ble
#   {"src": <Shelly>, "srcBle": {"type", "mac", "rssi"}, "payload": <hex>}
# Every value becomes a measured value in iot_sensor_data with the external
# sensor id <mac>.<suffix>, from there over iot_sensor_routing and
# iot_setlast_value into the datapoint.
#
# Buttons have no value: their event goes directly to the datapoint with
# capability button, device_id = mac and channel = number of the button
# (0 = first one). The packet id detects the repetitions of an event.
#
# An unknown sensor gets a routing without internal sensor (status New) and
# is ignored until somebody assigns an iot_sensor. This is done here and not
# by the insert, which would raise and log an error for every message.
#
# A device sends every packet several times and several Shellys receive it:
# the same value within REPEAT_SEC is a repetition and is dropped.
#

NAMESPACE="shelly.ble"
REPEAT_SEC=20
STATUS_NEW=0
STATUS_DISABLED=20

# .temp and .hum: as in iot_plugin_shelly_ble_sensor, existing routings stay valid
SUFFIXES={
    "temperature": "temp",
    "humidity": "hum",
    "battery": "battery",
    "illuminance": "lux",
    "pressure": "pressure",
    "window": "window",
    "door": "door",
    "opening": "opening",
    "motion": "motion",
}

# same names as the events of a wired Shelly input. Not used: 0x00 (button
# not pressed) and hold (0x80, 0xFE), long_push follows on release.
BUTTON_EVENTS={
    0x01: "single_push",
    0x02: "double_push",
    0x03: "triple_push",
    0x04: "long_push",
}

def execute(context, plugin_context, params, api):
    data=params.get('data')
    if not isinstance(data, dict) or not isinstance(data.get('srcBle'), dict):
        api.log.warning(f"Unexpected message: {params.get('topic')}")
        return

    mac=str(data['srcBle'].get('mac', '')).lower()
    if not re.fullmatch(r"([0-9a-f]{2}:){5}[0-9a-f]{2}", mac):
        api.log.warning(f"Invalid mac {mac}: {params.get('topic')}")
        return

    try:
        decoded=bthome.decode(data.get('payload'))
    except bthome.BTHomeEncrypted:
        api.log.info(f"{mac}: encrypted, ignored")
        return
    except bthome.BTHomeError as err:
        api.log.warning(f"{mac}: {err}")
        return

    # first the buttons: somebody is waiting for the light
    for channel, event_id in enumerate(decoded.get('buttons', [])):
        if event_id in BUTTON_EVENTS:
            datapoints.set_event(api, {"device_id": mac, "channel": str(channel)}, BUTTON_EVENTS[event_id],
                packet_id=decoded.get('packet_id'))

    values={f"{mac}.{SUFFIXES[name]}": value for name, value in decoded.items() if name in SUFFIXES}
    if values=={}:
        return

    routings=_read_routings(api, mac)
    now=datetime.datetime.now()
    for sensor_id, value in values.items():
        routing=routings.get(sensor_id)
        if routing==None:
            if not _sensor_exists(api, sensor_id):
                _create_routing(api, sensor_id, data, now)
                continue
        elif routing['status_id']==STATUS_DISABLED or not routing['internal_sensor_id']:
            continue
        elif _is_repetition(routing, value, now):
            continue
        _insert(api, sensor_id, value)

#
# All routings of the device with the last value of the internal sensor,
# one query for every message: {external_sensor_id: row}
#
def _read_routings(api, mac):
    fetch=f"""
    <restapi type="select">
        <table name="iot_sensor_routing" alias="r"/>
        <joins>
            <join type="left" table="iot_sensor" alias="s" condition="r.internal_sensor_id=s.id"/>
        </joins>
        <select>
            <field name="external_sensor_id" table_alias="r"/>
            <field name="internal_sensor_id" table_alias="r"/>
            <field name="status_id" table_alias="r"/>
            <field name="last_value" table_alias="s"/>
            <field name="last_value_on" table_alias="s"/>
        </select>
        <filter>
            <condition field="external_sensor_id" alias="r" value="{mac}.%" operator="like"/>
        </filter>
    </restapi>
    """
    rs=api.db.fetchxml(fetch, run_as_system=True, fetch_mode=0)
    return {row['external_sensor_id'].lower(): row for row in rs.get_result() or []}

def _is_repetition(routing, value, now):
    last_on=routing['last_value_on']
    if last_on==None or last_on=="" or routing['last_value'] in (None, ""):
        return False
    if not isinstance(last_on, datetime.datetime):
        last_on=datetime.datetime.fromisoformat(str(last_on))
    if abs((now-last_on).total_seconds())>=REPEAT_SEC:
        return False
    return abs(float(routing['last_value'])-value)<0.0001

def _sensor_exists(api, sensor_id):
    rs=api.db.by_alias("iot_sensor", id=sensor_id, type="select", fetch_mode=1, run_as_system=True)
    return not rs.get_eof()

def _create_routing(api, sensor_id, data, now):
    name=data['srcBle'].get('type') or "BTHome"
    fetch=f"""
    <restapi type="insert">
        <table name="iot_sensor_routing"/>
        <fields>
            <field name="external_sensor_id" value="{api.db.escape(sensor_id)}"/>
            <field name="description" value="{api.db.escape(f"{name} über {data.get('src')}"[:50])}"/>
            <field name="last_value_on" value="{api.db.escape(now)}"/>
            <field name="status_id" value="{STATUS_NEW}"/>
        </fields>
    </restapi>
    """
    api.db.fetchxml(fetch, run_as_system=True)
    api.log.info(f"New BTHome sensor {sensor_id}, assign an iot_sensor in iot_sensor_routing")

def _insert(api, sensor_id, value):
    fetch=f"""
    <restapi type="insert">
        <table name="iot_sensor_data"/>
        <fields>
            <field name="sensor_id" value="{api.db.escape(sensor_id)}"/>
            <field name="sensor_namespace" value="{NAMESPACE}"/>
            <field name="sensor_value" value="{value}"/>
        </fields>
    </restapi>
    """
    api.db.fetchxml(fetch, run_as_system=True)
