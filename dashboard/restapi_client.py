#
# Access to the restapi: load rooms, datapoints and sensors, set target values.
# The API key stays on the server and never gets to the browser.
#
import logging
import threading
import time

import requests

logger=logging.getLogger(__name__)

TIMEOUT_SEC=15

# Suffix of iot_sensor.id => role. The sensors of a thermostat or a smoke
# alarm share the part before the suffix.
SUFFIXES={
    '_CURRENT': ('trv', 'current'), '_TARGET': ('trv', 'target'), '_BATTERY': ('trv', 'battery'),
    '_smokealarm': ('smoke', 'alarm'), '_smokefault': ('smoke', 'fault'), '_battery': ('smoke', 'battery'),
    '_lifeend': ('smoke', 'lifeend'), '_online': ('smoke', 'online'),
}


class RestApiError(Exception):
    pass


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

    def _request(self, method, path, **kwargs):
        try:
            response=self._session().request(method, f"{self._url}/api/v1.0/data/{path}",
                timeout=TIMEOUT_SEC, allow_redirects=False, **kwargs)
        except requests.RequestException as err:
            raise RestApiError(f"restapi not reachable: {err.__class__.__name__}")
        if response.status_code!=200:
            # may be an expired login, next request starts with a new one
            del self._local.session
            raise RestApiError(f"{method} {path}: HTTP {response.status_code}")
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
        result=[]
        for row in self._list("iot_datapoint"):
            if row['is_enabled'] in (0, False, None, ""):
                continue
            result.append({"id": row['id'], "name": row['name'].strip(), "capability": row['capability'],
                "room_id": none(row['room_id']), "target_value": none(row['target_value']),
                "actual_value": none(row['actual_value']), "actual_on": none(row['actual_on']),
                "ack_state": none(row['ack_state']), "ack_on": none(row['ack_on'])})
        return result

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
            self.refresh()
            time.sleep(self._interval)

    def refresh(self):
        started=time.monotonic()
        try:
            self._store.load(self._client.read_rooms(), self._client.read_datapoints(),
                self._client.read_sensors(self._extra), started)
            self._store.set_status("restapi", True)
        except RestApiError as err:
            logger.error(f"Refresh failed: {err}")
            self._store.set_status("restapi", False)
        except Exception:
            logger.exception("Refresh failed")
            self._store.set_status("restapi", False)
