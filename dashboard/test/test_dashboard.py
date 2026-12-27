#
# python -m unittest discover -s test     (no restapi and no broker needed)
#
import json
import os
import sys
import threading
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import create_app
from mqtt_listener import MqttListener
from restapi_client import RestApiClient, RestApiError, Watcher, WidgetRefresher, sensor_role
from store import Store
from widgets import read_widgets

PREFIX="restapi/home/solution/iot/event/"
ROOMS=[{"id": 10, "name": "Büro", "floor": "OG", "floor_name": "OG"}]


def lamp(**values):
    return {"id": 62, "name": "Lampe", "capability": "switch", "room_id": 10, "target_value": "off",
        "actual_value": "off", "actual_on": None, "ack_state": "ack", "ack_on": None, **values}

def message(**values):
    state={**lamp(), "room": "Büro", "is_enabled": True, **values}
    del state['room_id']
    return json.dumps(state)

def sensor(value="19.0"):
    return {"id": "T1", "name": "T1", "room_id": 10, "unit": "°C", "group": None, "role": None, "device": None,
        "value": value, "on": None}


class FakeClient(object):
    def __init__(self):
        self.calls=[]
        self.fail=False

    def watch(self, datapoint_id, started):
        self.watched=datapoint_id

    def read_datapoint(self, datapoint_id):
        return self.answers.pop(0) if len(self.answers)>1 else self.answers[0]

    def set_target(self, datapoint_id, value):
        if self.fail:
            raise RestApiError("no")
        self.calls.append((datapoint_id, value))


class StoreTest(unittest.TestCase):
    def setUp(self):
        self.store=Store()
        self.store.load(ROOMS, [lamp()], [sensor()], time.monotonic())
        self.listener=MqttListener({}, "home", self.store)

    def test_feedback(self):
        self.listener.handle(PREFIX+"iot_datapoint/state/62", message(target_value="on", ack_state="pending"), False)
        self.listener.handle(PREFIX+"iot_datapoint/state/62", message(target_value="on", actual_value="on"), False)
        datapoint=self.store.get_datapoint(62)
        self.assertEqual((datapoint['actual_value'], datapoint['room_id']), ("on", 10))
        self.assertEqual([entry['kind'] for entry in self.store.snapshot()['feed']], ["ack", "pending"])

    def test_retained_is_no_new_message(self):
        self.listener.handle(PREFIX+"iot_datapoint/state/62", message(actual_value="on"), True)
        self.assertEqual(self.store.get_datapoint(62)['actual_value'], "on")
        self.assertEqual(self.store.snapshot()['feed'], [])

    def test_older_rest_result_does_not_overwrite(self):
        started=time.monotonic()
        time.sleep(0.01)
        self.listener.handle(PREFIX+"iot_datapoint/state/62", message(actual_value="on"), False)
        self.store.load(ROOMS, [lamp()], [], started)
        self.assertEqual(self.store.get_datapoint(62)['actual_value'], "on")
        time.sleep(0.01)
        self.store.load(ROOMS, [lamp()], [], time.monotonic())
        self.assertEqual(self.store.get_datapoint(62)['actual_value'], "off")

    # Start: the retained states arrive before the REST result with the rooms
    def test_state_before_rooms(self):
        store=Store()
        started=time.monotonic()
        time.sleep(0.01)
        MqttListener({}, "home", store).handle(PREFIX+"iot_datapoint/state/62", message(actual_value="on"), True)
        store.load(ROOMS, [lamp()], [], started)
        datapoint=store.get_datapoint(62)
        self.assertEqual((datapoint['room_id'], datapoint['actual_value']), (10, "on"))

    def test_deleted_and_disabled(self):
        self.listener.handle(PREFIX+"iot_datapoint/state/62", b"", False)
        self.assertIsNone(self.store.get_datapoint(62))
        self.listener.handle(PREFIX+"iot_datapoint/state/62", message(), False)
        self.assertIsNotNone(self.store.get_datapoint(62))
        self.listener.handle(PREFIX+"iot_datapoint/state/62", message(is_enabled=False), False)
        self.assertIsNone(self.store.get_datapoint(62))

    def test_sensor(self):
        payload=json.dumps({"sensor_id": {"value": "T1"}, "sensor_value": {"value": "20.5"}})
        self.listener.handle(PREFIX+"iot_sensor_data/insert/T1", payload, True)
        self.assertEqual(self.store.snapshot()['sensors'][0]['value'], "19.0")
        self.listener.handle(PREFIX+"iot_sensor_data/insert/T1", payload, False)
        self.assertEqual(self.store.snapshot()['sensors'][0]['value'], "20.5")
        self.listener.handle(PREFIX+"iot_sensor_data/insert/UNKNOWN", payload, False)
        self.assertEqual(len(self.store.snapshot()['sensors']), 1)

    # Window or door: the state is live, it is no feedback of a command
    def test_contact(self):
        contact=lamp(id=158, name="Fenster", capability="contact", target_value=None, actual_value="closed", ack_state=None)
        self.store.load(ROOMS, [lamp(), contact], [], time.monotonic())
        self.listener.handle(PREFIX+"iot_datapoint/state/158", message(id=158, name="Fenster", capability="contact",
            target_value=None, actual_value="open", ack_state=None), False)
        datapoint=self.store.get_datapoint(158)
        self.assertEqual((datapoint['actual_value'], datapoint['room_id']), ("open", 10))
        self.assertEqual(self.store.snapshot()['feed'], [])

    def test_button(self):
        self.listener.handle(PREFIX+"iot_datapoint/event/61", json.dumps({"id": 61, "name": "Taster", "event": "single_push"}), False)
        self.assertEqual(self.store.snapshot()['feed'][0]['text'], "Kurz gedrückt")

    def test_roles(self):
        self.assertEqual(sensor_role("TRV_OG_202_BATTERY"), ("trv", "battery", "TRV_OG_202"))
        self.assertEqual(sensor_role("SBS1_01_smokealarm"), ("smoke", "alarm", "SBS1_01"))
        self.assertEqual(sensor_role("LABTEMP02"), (None, None, None))


class WatcherTest(unittest.TestCase):
    def setUp(self):
        self.store=Store()
        self.store.load(ROOMS, [lamp()], [], time.monotonic())
        self.listener=MqttListener({}, "home", self.store)
        self.client=FakeClient()
        self.client.answers=[lamp(target_value="on", ack_state="pending"), lamp(target_value="on", actual_value="on")]
        self.watcher=Watcher(self.client, self.store, self.listener.hint)
        self.watcher.INTERVALS=[]
        self.watcher.INTERVAL_SEC=0.01
        self.watcher.MQTT_GRACE_SEC=0.01

    def run_watcher(self):
        started=time.monotonic()
        self.watcher._latest[62]=started
        self.watcher._run(62, started)

    def test_feedback_without_mqtt(self):
        self.listener.handle("restapi/dev/solution/iot/event/iot_datapoint/state/62", message(actual_value="x"), True)
        self.run_watcher()
        self.assertEqual(self.store.get_datapoint(62)['actual_value'], "on")
        self.assertEqual([entry['kind'] for entry in self.store.snapshot()['feed']], ["ack", "pending"])
        self.assertIn("„dev“", self.store.snapshot()['status']['mqtt_hint'])
        self.listener.handle(PREFIX+"iot_datapoint/state/62", message(target_value="on", actual_value="on"), False)
        self.assertIsNone(self.store.snapshot()['status']['mqtt_hint'])
        self.assertEqual(len(self.store.snapshot()['feed']), 2)

    def test_no_hint_if_mqtt_works(self):
        self.client.answers=self.client.answers[1:]
        self.watcher.INTERVAL_SEC=0.05
        timer=threading.Timer(0.01, self.listener.handle, (PREFIX+"iot_datapoint/state/62", message(target_value="on", actual_value="on"), False))
        timer.start()
        self.run_watcher()
        self.assertIsNone(self.store.snapshot()['status']['mqtt_hint'])
        self.assertEqual(len(self.store.snapshot()['feed']), 1)


class WidgetTest(unittest.TestCase):
    def setUp(self):
        self.store=Store()
        self.client=RestApiClient("http://localhost", "key")
        self.refresher=WidgetRefresher(self.client, self.store, 900)

    def answer(self, result):
        def request(method, path, **kwargs):
            if isinstance(result, Exception):
                raise result
            return result
        self.client._request=request

    def test_sorted_and_only_known_fields(self):
        widgets=read_widgets({"widgets": [
            {"title": "B", "items": [{"text": "x", "value": 5, "color": "red", "state": "?", "date": "bad", "html": "<b>"}, {"note": "no text"}, "x"]},
            {"title": "A", "sorting": 10, "summary": "S", "items": [{"text": "y", "date": "2026-12-30T00:00:00", "color": "#2F4F4F", "state": "warn"}]},
            {"title": "C", "type": "chart"}, {"items": []}, None]})
        self.assertEqual([widget['title'] for widget in widgets], ["A", "B"])
        self.assertEqual(widgets[0]['items'], [{"text": "y", "note": None, "value": None, "date": "2026-12-30", "color": "#2F4F4F", "state": "warn"}])
        self.assertEqual(widgets[1]['items'], [{"text": "x", "note": None, "value": "5", "date": None, "color": None, "state": None}])
        for output in [None, [], {}, {"widgets": "x"}]:
            self.assertEqual(read_widgets(output), [])

    def test_error_keeps_the_last_tiles(self):
        self.answer({"widgets": [{"title": "A"}]})
        self.assertTrue(self.refresher.refresh())
        self.answer(RestApiError("no", 500))
        self.assertFalse(self.refresher.refresh())
        self.assertEqual(self.store.snapshot()['widgets'][0]['title'], "A")

    # No solution with tiles (any more)
    def test_action_not_registered(self):
        self.store.set_widgets([{"title": "A"}])
        self.answer(RestApiError("no", 404))
        self.assertTrue(self.refresher.refresh())
        self.assertEqual(self.store.snapshot()['widgets'], [])


class AppTest(unittest.TestCase):
    def setUp(self):
        with open(os.path.join(os.path.dirname(__file__), "..", "config.example.json"), encoding="utf-8") as file:
            config=json.load(file)
        self.store=Store()
        self.store.load(ROOMS, [lamp(), lamp(id=61, capability="button")], [], time.monotonic())
        self.client=FakeClient()
        self.http=create_app(config, start=False, store=self.store, client=self.client, watcher=self.client).test_client()

    def post(self, datapoint_id=62, body=None, headers=None, **kwargs):
        return self.http.post(f"/api/datapoint/{datapoint_id}", json=body or {"value": "on"},
            headers=headers if headers is not None else {"X-Dashboard": "1"}, **kwargs)

    def test_switch(self):
        self.assertEqual(self.post().status_code, 200)
        self.assertEqual(self.client.calls, [(62, "on")])
        self.assertEqual(self.client.watched, 62)

    def test_switch_refused(self):
        self.assertEqual(self.post(headers={}).status_code, 400)
        self.assertEqual(self.post(body={"value": "toggle"}).status_code, 400)
        self.assertEqual(self.post(61).status_code, 404)
        self.assertEqual(self.post(99).status_code, 404)
        self.client.fail=True
        self.assertEqual(self.post().status_code, 502)
        self.assertEqual(self.client.calls, [])

    def test_home_network_only(self):
        self.assertEqual(self.http.get("/", environ_base={"REMOTE_ADDR": "8.8.8.8"}).status_code, 403)
        self.assertEqual(self.http.get("/", environ_base={"REMOTE_ADDR": "192.168.2.5"}).status_code, 200)
        self.assertEqual(self.http.get("/", headers={"Host": "evil.example"}).status_code, 403)
        self.assertEqual(self.http.get("/", headers={"Host": "192.168.2.10:5080"}).status_code, 200)

    def test_stream_starts_with_snapshot(self):
        response=self.http.get("/api/stream")
        first=next(response.response)
        response.close()
        self.assertIn("event: snapshot", first if isinstance(first, str) else first.decode())


if __name__=='__main__':
    unittest.main()
