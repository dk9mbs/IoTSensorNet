#
# Access to the restapi: load rooms, datapoints and sensors, set target values.
# The API key stays on the server and never gets to the browser.
#
import logging
import threading
import time

import requests

from widgets import read_widgets

logger=logging.getLogger(__name__)

TIMEOUT_SEC=15
RETRY_SEC=5

# Suffix of iot_sensor.id => role. The sensors of a thermostat or a smoke
# alarm share the part before the suffix.
SUFFIXES={
    '_CURRENT': ('trv', 'current'), '_TARGET': ('trv', 'target'), '_BATTERY': ('trv', 'battery'),
    '_smokealarm': ('smoke', 'alarm'), '_smokefault': ('smoke', 'fault'), '_battery': ('smoke', 'battery'),
    '_lifeend': ('smoke', 'lifeend'), '_online': ('smoke', 'online'),
}


class RestApiError(Exception):
    def __init__(self, message, status_code=None):
        super().__init__(message)
        self.status_code=status_code


class RestApiClient(object):
    def __init__(self, url, apikey):
        self._url=url.rstrip('/')
        self._apikey=apikey
        self._local=threading.local()

    # One session per thread: reuses the login of the restapi (cookie)
    def _session(self):
        if not hasattr(self._local, 'session'):
            self._local.session=requests.Session()
            self._local.session.headers['apikey']=self._apikey
        return self._local.session

    def _request(self, method, path, area="data", **kwargs):
        try:
            response=self._session().request(method, f"{self._url}/api/v1.0/{area}/{path}",
                timeout=TIMEOUT_SEC, allow_redirects=False, **kwargs)
        except requests.RequestException as err:
            raise RestApiError(f"restapi not reachable: {err.__class__.__name__}")
        if response.status_code!=200:
            # may be an expired login, next request starts with a new one
            del self._local.session
            raise RestApiError(f"{method} {path}: HTTP {response.status_code}", response.status_code)
        try:
            return response.json()
        except ValueError:
            raise RestApiError(f"{method} {path}: no JSON")

    def _list(self, table):
        rows=self._request("GET", table)
        if not isinstance(rows, list):
            raise RestApiError(f"GET {table}: list expected")
        return rows

    def set_target(self, datapoint_id, value):
        self._request("PUT", f"iot_datapoint/{int(datapoint_id)}", json={"target_value": value})

    def read_rooms(self):
        return [{"id": row['id'], "name": row['name'], "floor": none(row.get('floor_id')),
            "floor_name": none(row.get('__floor_id@name')) or none(row.get('floor_id'))} for row in self._list("iot_room")]

    def read_datapoints(self):
        return [to_datapoint(row) for row in self._list("iot_datapoint")
            if row['is_enabled'] not in (0, False, None, "")]

    def read_datapoint(self, datapoint_id):
        row=self._request("GET", f"iot_datapoint/{int(datapoint_id)}")
        if not isinstance(row, dict) or 'ack_state' not in row:
            raise RestApiError(f"GET iot_datapoint/{datapoint_id}: record expected")
        return to_datapoint(row)

    # Tiles of all installed solutions, none if no solution has registered the action
    def read_widgets(self):
        try:
            return read_widgets(self._request("POST", "iot_dashboard_get_widgets", area="action", json={}))
        except RestApiError as err:
            if err.status_code==404:
                return []
            raise

    def read_sensors(self, extra):
        result=[]
        for row in self._list("iot_sensor"):
            group, role, device=sensor_role(row['id'])
            if group==None and row['id'] not in extra:
                continue
            result.append({"id": row['id'], "name": none(row['description']) or row['id'],
                "room_id": none(row.get('room_id')), "unit": none(row['unit']), "group": group, "role": role,
                "device": device, "value": none(row['last_value']), "on": none(row['last_value_on'])})
        return result


def to_datapoint(row):
    return {"id": row['id'], "name": row['name'].strip(), "capability": row['capability'],
        "room_id": none(row['room_id']), "target_value": none(row['target_value']),
        "actual_value": none(row['actual_value']), "actual_on": none(row['actual_on']),
        "ack_state": none(row['ack_state']), "ack_on": none(row['ack_on'])}

def sensor_role(sensor_id):
    for suffix, (group, role) in SUFFIXES.items():
        if sensor_id.endswith(suffix) and (group!='trv' or sensor_id.startswith('TRV_')):
            return group, role, sensor_id[:-len(suffix)]
    return None, None, None

# The restapi returns NULL as ""
def none(value):
    return None if value=="" else value


class Refresher(threading.Thread):
    def __init__(self, client, store, extra_sensors, interval_sec):
        super().__init__(name="refresher", daemon=True)
        self._client=client
        self._store=store
        self._extra=extra_sensors
        self._interval=interval_sec

    def run(self):
        while True:
            time.sleep(self._interval if self.refresh() else min(RETRY_SEC, self._interval))

    def refresh(self):
        started=time.monotonic()
        try:
            self._store.load(self._client.read_rooms(), self._client.read_datapoints(),
                self._client.read_sensors(self._extra), started)
            self._store.set_status("restapi", True)
            return True
        except RestApiError as err:
            logger.error(f"Refresh failed: {err}")
            self._store.set_status("restapi", False)
        except Exception:
            logger.exception("Refresh failed")
            self._store.set_status("restapi", False)
        return False


# Tiles of other solutions. On its own: a problem here must not disturb the
# datapoints. Not so often, each run is logged in api_process_log.
class WidgetRefresher(threading.Thread):
    RETRY_SEC=60

    def __init__(self, client, store, interval_sec):
        super().__init__(name="widgets", daemon=True)
        self._client=client
        self._store=store
        self._interval=interval_sec

    def run(self):
        while True:
            time.sleep(self._interval if self.refresh() else min(self.RETRY_SEC, self._interval))

    # After an error the last tiles stay
    def refresh(self):
        try:
            self._store.set_widgets(self._client.read_widgets())
            return True
        except RestApiError as err:
            logger.error(f"Widgets: {err}")
        except Exception:
            logger.exception("Widgets failed")
        return False


# After a command: reads the datapoint by REST until the device has answered,
# so the feedback is fast even if the MQTT messages do not arrive. If REST was
# the only one to bring it, the status gets a hint for the header.
class Watcher(object):
    INTERVALS=[0.3, 0.5, 0.7]
    INTERVAL_SEC=1
    TIMEOUT_SEC=120
    MQTT_GRACE_SEC=3

    def __init__(self, client, store, hint):
        self._client=client
        self._store=store
        self._hint=hint
        self._lock=threading.Lock()
        self._latest={}

    def watch(self, datapoint_id, started):
        with self._lock:
            self._latest[datapoint_id]=started
        threading.Thread(target=self._run, args=(datapoint_id, started), name=f"watch-{datapoint_id}", daemon=True).start()

    def _run(self, datapoint_id, started):
        try:
            intervals=iter(self.INTERVALS)
            by_rest=False
            while time.monotonic()-started<self.TIMEOUT_SEC:
                time.sleep(next(intervals, self.INTERVAL_SEC))
                with self._lock:
                    if self._latest.get(datapoint_id)!=started:
                        return      # a newer command has its own thread
                request_started=time.monotonic()
                try:
                    datapoint=self._client.read_datapoint(datapoint_id)
                except RestApiError as err:
                    logger.error(f"Feedback of datapoint {datapoint_id}: {err}")
                    continue
                by_rest=self._store.datapoint_read(datapoint, f"GET iot_datapoint/{datapoint_id}", request_started) or by_rest
                if datapoint['ack_state']!='pending':
                    break

            if by_rest:
                time.sleep(self.MQTT_GRACE_SEC)
                if not self._store.state_message_since(started):
                    hint=self._hint()
                    logger.warning(f"No MQTT state message for datapoint {datapoint_id}: {hint}")
                    self._store.set_status("mqtt_hint", hint)
        except Exception:
            logger.exception(f"Feedback of datapoint {datapoint_id} failed")
