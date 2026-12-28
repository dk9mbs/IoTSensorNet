import datetime
import decimal
import random

#
# Helper module (no execute) for the smart home datapoints (iot_datapoint,
# docs/smarthome-datapoint-rule.md). Plugins import it, it is not registered
# in api_event_handler.
#
# An origin is a dict with exactly one of:
#   {"device_id": <iot_device.id>, "channel": <channel>}   Shelly
# A Shelly channel can carry a button (input <n>) next to the switch of the
# same number: events go to the datapoint with capability button, status
# values to the other one.
#   {"sensor_id": <iot_sensor.id>}                          measured value
#   {"iob_state": <ioBroker state id>}                      ioBroker
# A datapoint may also have the origin action (own plugin, called by send)
# or none at all (only confirmed by iot_datapoint_set with ack=true).
#

BROKER="smarthome"
SHELLY_SRC="iot_restapi/shelly/status"

ORIGIN_FIELDS=['device_id', 'channel', 'sensor_id', 'iob_state']

FIELDS=['id', 'name', 'capability', 'device_id', 'channel', 'sensor_id', 'iob_state', 'action',
    'target_value', 'actual_value', 'actual_on', 'last_event', 'last_packet_id', 'ack_state', 'is_enabled',
    'delayed_target_value', 'delayed_target_on']

# actions a datapoint may call to send (field action)
SEND_ACTION_PREFIX="iot_send_"
SWITCH_VALUES=('on', 'off')
# longest delay of a delayed target value: one year in minutes
MAX_DELAY=525600
NO_PLAN={"delayed_target_value": None, "delayed_target_on": None}
# BTHome: how long a packet id is compared with the one of the last event
PACKET_REPEAT_SEC=60
CONTACT_VALUES={"1": "open", "0": "closed"}

class SendError(Exception):
    pass

#
# Delay in minutes as int (whole number from 1 to MAX_DELAY, also as text),
# or None if it is not valid.
#
def parse_delay(value):
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        return None
    text=str(value).strip()
    if not text.isascii() or not text.isdigit() or len(text)>9:
        return None
    delay=int(text)
    return delay if 1<=delay<=MAX_DELAY else None

#
# Plan of a delayed target value (fields of iot_datapoint): value in delay
# minutes from now, executed by iot_datapoint_delayed_target.
#
def plan(value, delay):
    return {"delayed_target_value": normalize_value(value),
        "delayed_target_on": datetime.datetime.now()+datetime.timedelta(minutes=delay)}

def has_plan(datapoint):
    return datapoint['delayed_target_on'] not in (None, "") or datapoint['delayed_target_value'] not in (None, "")

#
# True if the time of the plan is reached.
#
def is_plan_due(datapoint, now=None):
    planned_on=datapoint['delayed_target_on']
    if planned_on in (None, ""):
        return False
    if not isinstance(planned_on, datetime.datetime):
        planned_on=datetime.datetime.fromisoformat(str(planned_on))
    return planned_on<=(now or datetime.datetime.now())

#
# True if send() knows a way to the device (Shelly channel or action).
#
def has_send_origin(datapoint):
    return bool(datapoint.get('device_id') or datapoint.get('action'))

#
# True if the name may be used as action of a datapoint.
#
def is_send_action(name):
    return isinstance(name, str) and name.startswith(SEND_ACTION_PREFIX) and len(name)>len(SEND_ACTION_PREFIX)

#
# Text form of a value: numbers without needless decimals (1.0000 -> 1,
# 58.40 -> 58.4), booleans as on/off, everything else as text.
#
def normalize_value(value):
    if value==None:
        return None
    if isinstance(value, bool):
        return "on" if value else "off"
    if isinstance(value, (int, float, decimal.Decimal)):
        return _number(value)

    text=str(value).strip()
    try:
        number=decimal.Decimal(text)
    except decimal.InvalidOperation:
        return text

    if not number.is_finite():
        return text
    return _number(number)

def _number(value):
    number=decimal.Decimal(str(value))
    if number==number.to_integral_value():
        return str(number.quantize(decimal.Decimal(1)))
    return format(number.normalize(), 'f')

def _select(api, conditions):
    fields="\n".join(f'<field name="{name}" table_alias="d"/>' for name in FIELDS)
    filter="\n".join(conditions)
    fetch=f"""
    <restapi type="select">
        <table name="iot_datapoint" alias="d"/>
        <joins>
            <join type="inner" table="iot_datapoint_capability" alias="c" condition="d.capability=c.id"/>
        </joins>
        <select>
            {fields}
            <field name="is_enabled" table_alias="c" alias="capability_is_enabled"/>
        </select>
        <filter type="and">
            {filter}
        </filter>
    </restapi>
    """
    rs=api.db.fetchxml(fetch, run_as_system=True, fetch_mode=1)
    if rs.get_eof():
        return None
    return rs.get_result()

def _condition(api, name, value, operator="="):
    return f'<condition field="{name}" alias="d" value="{api.db.escape(value)}" operator="{operator}"/>'

#
# Row of iot_device_channel (id, device_id, channel), or None.
#
def read_device_channel(api, channel_id):
    fetch=f"""
    <restapi type="select">
        <table name="iot_device_channel" alias="c"/>
        <select>
            <field name="id" table_alias="c"/>
            <field name="device_id" table_alias="c"/>
            <field name="channel" table_alias="c"/>
        </select>
        <filter>
            <condition field="id" alias="c" value="{api.db.escape(channel_id)}"/>
        </filter>
    </restapi>
    """
    rs=api.db.fetchxml(fetch, run_as_system=True, fetch_mode=1)
    if rs.get_eof():
        return None
    return rs.get_result()

#
# Copies device_id and channel of a device channel to all rows linked to it
# (device_channel_id): datapoints or energy counters.
#
def set_origin_of_channel(api, channel, table="iot_datapoint"):
    fetch=f"""
    <restapi type="update">
        <table name="{table}"/>
        <fields>
            <field name="device_id" value="{api.db.escape(channel['device_id'])}"/>
            <field name="channel" value="{api.db.escape(channel['channel'])}"/>
        </fields>
        <filter>
            <condition field="device_channel_id" value="{api.db.escape(channel['id'])}"/>
        </filter>
    </restapi>
    """
    api.db.fetchxml(fetch, run_as_system=True)

#
# Datapoint by id, or None.
#
def read(api, datapoint_id):
    return _select(api, [_condition(api, "id", datapoint_id)])

#
# Datapoint of an origin, or None. button=True: the button of a Shelly
# input, otherwise the datapoint of the status value.
#
def read_by_origin(api, origin, button=False):
    keys=[name for name in ORIGIN_FIELDS if origin.get(name)!=None]
    if keys==[] or ('device_id' in keys)!=('channel' in keys):
        raise ValueError(f"Invalid origin: {origin}")

    conditions=[_condition(api, name, origin[name]) for name in keys]
    if button:
        conditions.append(_condition(api, "capability", "button"))
    else:
        conditions.append(_condition(api, "capability", "button", "neq"))
    return _select(api, conditions)

#
# True if the datapoint and its capability are enabled.
#
def is_active(datapoint):
    return datapoint['is_enabled']!=0 and datapoint['capability_is_enabled']!=0

def _update(api, datapoint_id, values, run_as_system=True, conditions=()):
    conditions="\n".join(conditions)
    fields="\n".join(f'<field name="{name}" value="{api.db.escape(value)}"/>' for name, value in values.items())
    fetch=f"""
    <restapi type="update">
        <table name="iot_datapoint"/>
        <fields>
            {fields}
        </fields>
        <filter type="and">
            <condition field="id" value="{api.db.escape(datapoint_id)}"/>
            {conditions}
        </filter>
    </restapi>
    """
    api.db.fetchxml(fetch, run_as_system=run_as_system)

#
# Writes the actual value of the datapoint of the origin, only if it changed.
# The update of exactly one datapoint lets iot_datapoint_after_update see
# old_value. Returns True if it wrote the value.
#
def set_actual(api, origin, value):
    datapoint=read_by_origin(api, origin)
    if datapoint==None or not is_active(datapoint):
        return False

    value=normalize_value(value)
    # measured values are numbers (e.g. BTHome window, 1 = open)
    if "sensor_id" in origin and datapoint['capability']=="contact":
        value=CONTACT_VALUES.get(value, value)
    if datapoint['actual_value']==value:
        return False

    _update(api, datapoint['id'], {"actual_value": value, "actual_on": datetime.datetime.now()})
    return True

#
# Writes the event of a button (last_event, actual_on), always, also the
# same event twice: every event triggers the rules. With packet_id (BTHome)
# repetitions of a packet are dropped, returns False then.
#
def set_event(api, origin, event, packet_id=None):
    datapoint=read_by_origin(api, origin, button=True)
    if datapoint==None or not is_active(datapoint):
        return False

    now=datetime.datetime.now()
    values={"last_event": str(event), "actual_on": now}
    if packet_id!=None:
        if _is_known_packet(datapoint, packet_id, now):
            return False
        values['last_packet_id']=packet_id

    _update(api, datapoint['id'], values)
    return True

#
# True if the packet is the one of the last event or an older one (a second
# receiver may be late). The id counts from 0 to 255 and starts again, so it
# is only compared for PACKET_REPEAT_SEC.
#
def _is_known_packet(datapoint, packet_id, now):
    last_id, last_on=datapoint['last_packet_id'], datapoint['actual_on']
    if last_id in (None, "") or last_on in (None, ""):
        return False
    if not isinstance(last_on, datetime.datetime):
        last_on=datetime.datetime.fromisoformat(str(last_on))
    if abs((now-last_on).total_seconds())>=PACKET_REPEAT_SEC:
        return False

    ahead=(packet_id-int(last_id))%256
    return ahead==0 or ahead>=128

#
# Sets the target value of a datapoint (UI, rules). The command to the device
# is sent by iot_datapoint_after_update. delayed: a plan() written in the
# same update, without it iot_datapoint_after_update removes a stored plan.
#
def set_target(api, datapoint_id, value, run_as_system=True, delayed=None):
    values={"target_value": normalize_value(value), "target_on": datetime.datetime.now()}
    _update(api, datapoint_id, {**values, **(delayed or {})}, run_as_system)

#
# Writes only the plan, the target value stays and nothing is sent. Replaces
# a stored plan, NO_PLAN removes it.
#
def set_plan(api, datapoint_id, delayed, run_as_system=True):
    _update(api, datapoint_id, delayed, run_as_system)

#
# Executes a due plan: the planned value becomes the target value, only if
# the plan is still the one that was read (a command may have replaced it).
# keep_plan: the plan stays until the device confirms it, so it is tried
# again with the next run.
#
def execute_plan(api, datapoint, keep_plan):
    value=datapoint['delayed_target_value']
    planned_on=datapoint['delayed_target_on']
    values={"target_value": value, "target_on": datetime.datetime.now()}
    if keep_plan:
        values['delayed_target_value']=value
        values['delayed_target_on']=planned_on
    _update(api, datapoint['id'], values, conditions=[
        f'<condition field="delayed_target_value" value="{api.db.escape(value)}"/>',
        f'<condition field="delayed_target_on" value="{api.db.escape(planned_on)}"/>'])

#
# Active and inactive datapoints with a due plan.
#
def read_due_plans(api):
    fetch=f"""
    <restapi type="select">
        <table name="iot_datapoint" alias="d"/>
        <select>
            <field name="id" table_alias="d"/>
        </select>
        <filter type="and">
            <condition field="delayed_target_on" alias="d" value="{api.db.escape(datetime.datetime.now())}" operator="&lt;="/>
        </filter>
        <orderby>
            <field name="delayed_target_on" alias="d" sort="ASC"/>
            <field name="id" alias="d" sort="ASC"/>
        </orderby>
    </restapi>
    """
    rows=api.db.fetchxml(fetch, run_as_system=True, fetch_mode=0).get_result()
    return [read(api, row['id']) for row in rows]

#
# Feedback without device (iot_datapoint_set with ack=true): target and
# actual value in one update, iot_datapoint_after_update then sets ack and
# runs the rules like after a status message of a device. Nothing is sent.
#
def set_confirmed(api, datapoint_id, value, run_as_system=True, delayed=None):
    now=datetime.datetime.now()
    value=normalize_value(value)
    values={"target_value": value, "target_on": now, "actual_value": value, "actual_on": now}
    _update(api, datapoint_id, {**values, **(delayed or {})}, run_as_system)

#
# Writes ack_state and ack_on (and further fields without effect on the
# plugins), always: datapoint may be an old state. The msgservice reads the
# datapoint before its update waits for the lock of the UI request that
# sends the command, and then still sees the ack_state from before the
# pending (REPEATABLE READ). Skipping "unchanged" values left the
# datapoint pending when the Shelly answered within the same second.
#
def set_ack_state(api, datapoint, ack_state, **values):
    values['ack_state']=ack_state
    values['ack_on']=datetime.datetime.now()
    _update(api, datapoint['id'], values)

#
# Sends the target value to the device. Raises SendError if the datapoint
# can not be switched (capability, origin, value) or the broker fails.
#
def send(api, datapoint, value):
    if datapoint['capability']!='switch':
        raise SendError(f"Capability {datapoint['capability']} can not be sent")
    if value not in SWITCH_VALUES:
        raise SendError(f"Invalid value for a switch: {value}")

    if datapoint.get('device_id'):
        try:
            channel=int(datapoint['channel'])
        except (TypeError, ValueError):
            raise SendError(f"Invalid channel: {datapoint['channel']}")

        payload={"id": random.randint(1, 2**31-1), "src": SHELLY_SRC, "method": "Switch.Set",
            "params": {"id": channel, "on": value=='on'}}
        topic=f"{datapoint['device_id']}/rpc"
    elif datapoint.get('action'):
        _send_by_action(api, datapoint, value)
        return
    else:
        raise SendError(f"Datapoint {datapoint['id']} has no origin that can be sent to")

    try:
        api.mqtt.publish(topic, api.json.dumps(payload), broker=BROKER)
    except Exception as err:
        raise SendError(f"Publish to {topic} failed: {err}")

#
# Origin action: the own plugin switches the device and reports its
# feedback later with iot_datapoint_set (ack=true). Every error of the
# action, also a missing one, is a SendError (nack).
#
def _send_by_action(api, datapoint, value):
    action=datapoint['action']
    if not is_send_action(action):
        raise SendError(f"Action {action} of datapoint {datapoint['id']} must start with {SEND_ACTION_PREFIX}")
    try:
        api.action.call(action, {"datapoint_id": datapoint['id'], "value": value})
    except Exception as err:
        raise SendError(f"Action {action} failed: {err}")
