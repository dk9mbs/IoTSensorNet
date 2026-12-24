#
# Live messages of the restapi (restapi/docs/smarthome-datapoint-rule.md, 6.5):
#   restapi/<instance>/solution/iot/event/iot_datapoint/state/<id>   retained
#   restapi/<instance>/solution/iot/event/iot_datapoint/event/<id>
#   restapi/<instance>/solution/iot/event/iot_sensor_data/insert/<sensor_id>
# The states are subscribed for all instances, only to name the right one if
# "instance" in config.json is wrong. Messages of other instances are not used.
# The dashboard only reads here, it switches over the REST API.
#
import json
import logging

import paho.mqtt.client as mqtt

logger=logging.getLogger(__name__)

EVENTS={'single_push': 'Kurz gedrückt', 'double_push': 'Doppelt gedrückt',
    'triple_push': 'Dreimal gedrückt', 'long_push': 'Lang gedrückt'}


class MqttListener(object):
    def __init__(self, config, instance, store):
        self._config=config
        self._store=store
        self._instance=instance
        self._prefix=f"restapi/{instance}/solution/iot/event/"
        self._others=set()

    # Reason for missing state messages, for the header of the dashboard
    def hint(self):
        if self._others:
            return f"instance ist „{self._instance}“, Meldungen kommen aber von „{'“, „'.join(sorted(self._others))}“"
        return f"nichts empfangen unter restapi/{self._instance}/…, bitte instance, Broker und Leserecht prüfen"

    def start(self):
        # paho 2.x wants the callback version, 1.x does not know it
        if hasattr(mqtt, 'CallbackAPIVersion'):
            client=mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        else:
            client=mqtt.Client()
        if self._config.get('username'):
            client.username_pw_set(self._config['username'], self._config.get('password'))
        if self._config.get('use_tls'):
            client.tls_set(ca_certs=self._config.get('ca_file'))
        client.on_connect=self._on_connect
        client.on_disconnect=self._on_disconnect
        client.on_message=self._on_message
        client.on_subscribe=self._on_subscribe
        client.reconnect_delay_set(1, 30)
        client.connect_async(self._config['host'], int(self._config.get('port', 1883)), 60)
        client.loop_start()
        return client

    def _on_connect(self, client, userdata, flags, reason_code, properties=None):
        if reason_code!=0:
            logger.error(f"MQTT connection refused: {reason_code}")
            return
        client.subscribe([("restapi/+/solution/iot/event/iot_datapoint/state/+", 1), (self._prefix+"iot_datapoint/event/+", 1),
            (self._prefix+"iot_sensor_data/insert/+", 1)])
        self._store.set_status("mqtt", True)

    def _on_subscribe(self, client, userdata, mid, codes, properties=None):
        for code in codes:
            if int(getattr(code, 'value', code))>=128:
                logger.error(f"MQTT subscription refused by the broker: {code}")

    def _on_disconnect(self, client, userdata, *args):
        self._store.set_status("mqtt", False)

    def _on_message(self, client, userdata, message):
        try:
            self.handle(message.topic, message.payload, message.retain)
        except Exception as err:
            logger.error(f"Message {message.topic} ignored: {err.__class__.__name__}: {err}")

    def handle(self, topic, payload, retained):
        if not topic.startswith(self._prefix):
            other=topic.split('/')[1]
            if other not in self._others:
                self._others.add(other)
                logger.info(f"State messages of instance {other} seen, configured is {self._instance}")
            return
        table, kind, key=topic[len(self._prefix):].split('/')
        short=f"…/{table}/{kind}/{key}"

        if table=='iot_sensor_data':
            # Retained is the last stored value, the throttle may have
            # skipped newer ones: iot_sensor.last_value of the refresh is better
            if not retained and payload:
                self._store.sensor_message(key, json.loads(payload)['sensor_value']['value'])
        elif kind=='state':
            if not payload:
                self._store.datapoint_deleted(int(key))
            else:
                self._store.datapoint_message(json.loads(payload), short, retained)
        elif kind=='event' and payload:
            data=json.loads(payload)
            self._store.add_feed(data['name'], EVENTS.get(data['event'], data['event']), short, "event")
