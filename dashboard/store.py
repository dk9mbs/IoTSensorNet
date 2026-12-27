#
# State of the dashboard in memory: rooms, datapoints, sensors and the list of
# messages. Filled by restapi_client (load, refresh) and mqtt_listener (live),
# read by the streams of the browsers. All methods are thread safe.
#
import collections
import datetime
import queue
import threading
import time

FEED_SIZE=100
QUEUE_SIZE=500

DATAPOINT_FIELDS=['id', 'name', 'capability', 'target_value', 'actual_value', 'actual_on', 'ack_state', 'ack_on']


class Store(object):
    def __init__(self):
        self._lock=threading.RLock()
        self._rooms=[]
        self._datapoints={}
        self._sensors={}
        self._widgets=[]
        self._changed={}
        self._feed=collections.deque(maxlen=FEED_SIZE)
        self._status={"mqtt": False, "restapi": False, "loaded": False, "mqtt_hint": None}
        self._state_message_on=None
        self._clients=set()

    # --- streams ---

    # Queue of a new stream, starts with the full state. Registered and filled
    # under the lock, so no change between both is lost.
    def subscribe(self, max_clients):
        with self._lock:
            if len(self._clients)>=max_clients:
                return None
            client=queue.Queue(maxsize=QUEUE_SIZE)
            client.put(("snapshot", self._snapshot()))
            self._clients.add(client)
            return client

    def unsubscribe(self, client):
        with self._lock:
            self._clients.discard(client)

    def is_subscribed(self, client):
        with self._lock:
            return client in self._clients

    def snapshot(self):
        with self._lock:
            return self._snapshot()

    def _snapshot(self):
        return {
            "status": dict(self._status),
            "rooms": list(self._rooms),
            "datapoints": list(self._datapoints.values()),
            "sensors": list(self._sensors.values()),
            "widgets": list(self._widgets),
            "feed": list(self._feed),
        }

    # A client that does not read is dropped, its browser connects again
    def _send(self, event, data):
        for client in list(self._clients):
            try:
                client.put_nowait((event, data))
            except queue.Full:
                self._clients.discard(client)

    # --- writing ---

    def set_status(self, name, value):
        with self._lock:
            if self._status[name]!=value:
                self._status[name]=value
                self._send("status", dict(self._status))

    def set_widgets(self, widgets):
        with self._lock:
            if self._widgets!=widgets:
                self._widgets=widgets
                self._send("widgets", widgets)

    def get_datapoint(self, datapoint_id):
        with self._lock:
            return self._datapoints.get(datapoint_id)

    # Result of a REST query that began at started (time.monotonic()). A value
    # that came by MQTT after started is newer and stays.
    def load(self, rooms, datapoints, sensors, started):
        with self._lock:
            if rooms!=self._rooms:
                self._rooms=rooms
                self._send("rooms", rooms)

            found=set()
            for datapoint in datapoints:
                found.add(datapoint['id'])
                newer=self._datapoints.get(datapoint['id'])
                if self._changed.get(("datapoint", datapoint['id']), -1)<started:
                    self._put_datapoint(datapoint)
                elif newer!=None and newer['room_id']==None:
                    # the state came by MQTT before the rooms were known
                    self._put_datapoint({**newer, "room_id": datapoint['room_id']})
            for datapoint_id in set(self._datapoints)-found:
                if self._changed.get(("datapoint", datapoint_id), -1)<started:
                    self._drop_datapoint(datapoint_id)

            for sensor in sensors:
                if self._changed.get(("sensor", sensor['id']), -1)<started:
                    self._put_sensor(sensor)

            if not self._status['loaded']:
                self.set_status("loaded", True)

    # State message by MQTT. The room id is not part of it, only the name:
    # room_id is kept, or found by the name for a new or moved datapoint.
    def datapoint_message(self, state, topic, retained):
        with self._lock:
            datapoint={name: state.get(name) for name in DATAPOINT_FIELDS}
            old=self._datapoints.get(datapoint['id'])
            self._changed[("datapoint", datapoint['id'])]=time.monotonic()
            if not retained:
                self._state_message_on=time.monotonic()
                self.set_status("mqtt_hint", None)

            if state.get('is_enabled') is False:
                self._drop_datapoint(datapoint['id'])
                return

            datapoint['room_id']=None
            for room in self._rooms:
                if room['name']==state.get('room'):
                    datapoint['room_id']=room['id']
            self._put_datapoint(datapoint)

            if not retained:
                self._feed_change(old, datapoint, topic)

    # Datapoint read by REST after a command (Watcher), started like in load().
    # Returns True if it brought something new.
    def datapoint_read(self, datapoint, source, started):
        with self._lock:
            old=self._datapoints.get(datapoint['id'])
            if old==None or old==datapoint or self._changed.get(("datapoint", datapoint['id']), -1)>=started:
                return False
            self._changed[("datapoint", datapoint['id'])]=time.monotonic()
            self._put_datapoint(datapoint)
            self._feed_change(old, datapoint, source)
            return True

    # Has a live state message come by MQTT since then (time.monotonic())?
    def state_message_since(self, since):
        with self._lock:
            return self._state_message_on!=None and self._state_message_on>=since

    def _feed_change(self, old, datapoint, source):
        if datapoint['capability']!='switch':
            return
        if old==None or any(old[name]!=datapoint[name] for name in ['actual_value', 'target_value', 'ack_state']):
            text, kind=describe(datapoint)
            self.add_feed(datapoint['name'], text, source, kind)

    def datapoint_deleted(self, datapoint_id):
        with self._lock:
            self._changed[("datapoint", datapoint_id)]=time.monotonic()
            self._drop_datapoint(datapoint_id)

    # Only known sensors: name, room and unit come from the restapi
    def sensor_message(self, sensor_id, value):
        with self._lock:
            sensor=self._sensors.get(sensor_id)
            if sensor==None:
                return
            self._changed[("sensor", sensor_id)]=time.monotonic()
            now=datetime.datetime.now().isoformat(timespec='seconds')
            self._put_sensor({**sensor, "value": value, "on": now})

    def add_feed(self, name, text, source, kind):
        with self._lock:
            entry={"name": name, "text": text, "source": source, "kind": kind,
                "on": datetime.datetime.now().isoformat(timespec='seconds')}
            self._feed.appendleft(entry)
            self._send("feed", entry)

    def _put_datapoint(self, datapoint):
        if self._datapoints.get(datapoint['id'])!=datapoint:
            self._datapoints[datapoint['id']]=datapoint
            self._send("datapoint", datapoint)

    def _drop_datapoint(self, datapoint_id):
        if self._datapoints.pop(datapoint_id, None)!=None:
            self._send("datapoint_deleted", {"id": datapoint_id})

    def _put_sensor(self, sensor):
        if self._sensors.get(sensor['id'])!=sensor:
            self._sensors[sensor['id']]=sensor
            self._send("sensor", sensor)


WORDS={'on': 'an', 'off': 'aus'}

def describe(datapoint):
    target=WORDS.get(datapoint['target_value'], datapoint['target_value'])
    actual=WORDS.get(datapoint['actual_value'], datapoint['actual_value'] or 'unbekannt')
    if datapoint['ack_state']=='pending':
        return f"Soll {target}, wartet auf Gerät", "pending"
    if datapoint['ack_state']=='nack':
        return f"Keine Rückmeldung, Soll {target}, Ist {actual}", "nack"
    return f"Ist {actual}, bestätigt", "ack"
