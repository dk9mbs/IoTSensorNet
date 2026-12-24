# Smarthome-Dashboard

Eigene Flask-App für die Datenpunkte der restapi (`iot_datapoint`). Sie zeigt Räume, Lampen, Thermostate, Rauchmelder und die Rückmeldungen der Geräte. Grundlage ist [smarthome-datapoint-rule.md](../restapi/docs/smarthome-datapoint-rule.md), Abschnitt 6.5.

| Weg | Technik |
|---|---|
| Schalten | Browser → App → `PUT /api/v1.0/data/iot_datapoint/<id>` mit `target_value` |
| Rückmeldungen und Taster | `restapi/<instance>/solution/iot/event/iot_datapoint/state/+` und `…/event/+` (MQTT) → App → Browser (SSE) |
| Rückmeldung ohne MQTT | Nach jedem Befehl liest die App den Datenpunkt per REST, bis das Gerät geantwortet hat (höchstens 2 Minuten) |
| Messwerte | `…/iot_sensor_data/insert/+` (MQTT), dazu alle 60 Sekunden `iot_sensor.last_value` per REST |

Der API-Key und der MQTT-Benutzer bleiben auf dem Server. Der Broker braucht deshalb **keinen** WebSocket-Listener.

## Anzeige

- Der Schalter zeigt den Sollwert, die Lampe den Istwert. Gestrichelt blau: `pending`, gestrichelt orange: `nack`.
- Oben wählt man den Raum, der Browser merkt sich die Auswahl. Auf dem Smartphone ist das eine Zeile zum Wischen. Dort zeigt die Kopfzeile bei gewähltem Raum nur noch Probleme (z. B. Alarm oder fehlende Bestätigung).
- Ab 761 Pixel Breite (Tablet, Notebook) stehen die Lampen als Kacheln von links nach rechts, kleine Räume nebeneinander.
- Jeder aktive Datenpunkt mit der Fähigkeit `switch` erscheint von selbst in seinem Raum, ohne Raum unter „Ohne Raum“.
- Thermostate werden nur angezeigt. Erkannt werden sie an der Sensor-ID (`TRV_…_CURRENT`, `_TARGET`, `_BATTERY`), der Raum kommt aus `iot_sensor.room_id`.
- Rauchmelder werden an `…_smokealarm`, `_smokefault`, `_battery`, `_lifeend` und `_online` erkannt. „Kein Alarm“ steht nur da, wenn jeder Melder online ist und sich in den letzten 120 Minuten gemeldet hat (`smoke_max_age_min`). Die Anzeige ersetzt keinen Rauchmelder und verschickt keinen Alarm.

## Voraussetzungen

- Python 3.10 oder neuer
- API-Key des Benutzers `IoTSrv` (Gruppe 10000: Smarthome-Tabellen lesen, `iot_datapoint` ändern)
- MQTT-Benutzer am Broker des Profils `default`, der `restapi/<instance>/solution/iot/event/#` lesen darf

## Installation

```bash
cd /opt/IoTSensorNet/dashboard
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp config.example.json config.json    # url, apikey, mqtt, instance eintragen
chmod 640 config.json                 # Gruppe = Gruppe des Dienst-Benutzers
```

Zum Ausprobieren:

```bash
.venv/bin/gunicorn --workers 1 --threads 40 --bind 0.0.0.0:5080 "app:create_app()"
```

Als Dienst: `smarthome-dashboard.service.example` nach `/etc/systemd/system/smarthome-dashboard.service` kopieren, Benutzer und Pfade anpassen, dann `systemctl daemon-reload` und `systemctl enable --now smarthome-dashboard`. Es muss bei **einem** Worker bleiben, der Zustand liegt im Speicher.

`http://<server>:5080/healthz` antwortet mit 200, wenn restapi und MQTT verbunden sind, sonst mit 503.

### „MQTT ohne Rückmeldung“ in der Kopfzeile

Das Schalten klappt, aber die Meldung der restapi kam nicht über MQTT. Die Bestätigung kommt dann über REST, Taster und das Schalten von anderer Stelle erscheinen verspätet oder gar nicht. Prüfen:

- `instance` in `config.json` muss `instance.id` aus der `config.py` der restapi sein. Kommen Meldungen einer anderen Instanz an, nennt die Kopfzeile sie.
- `mqtt` muss auf den Broker des Profils `default` zeigen (`api_mqtt_broker`), nicht auf `smarthome`.
- Der MQTT-Benutzer braucht das Leserecht auf `restapi/<instance>/solution/iot/event/#`.

```bash
mosquitto_sub -h <broker> -u <user> -P <passwort> -v -t 'restapi/+/solution/iot/event/iot_datapoint/#'
```

## Konfiguration (`config.json`)

| Schlüssel | Bedeutung |
|---|---|
| `instance` | Instanz-ID der restapi (`instance.id` in deren `config.py`), Teil der Topics |
| `rooms` | je `iot_room.id` der Sensor für Temperatur und Feuchte. Ohne Eintrag kommt die Temperatur vom Thermostat |
| `header` | weitere Werte in der Kopfzeile |
| `allowed_networks` | Netze, die zugreifen dürfen, Vorgabe sind die privaten Netze |
| `allowed_hosts` | Hostnamen für den Aufruf, z. B. `smarthome.fritz.box`. IP-Adressen gehen immer |

## Sicherheit

Es gibt keine Anmeldung: Wer im Heimnetz ist, kann schalten. Den Port nicht nach außen freigeben. Hinter einem Reverse Proxy sieht die App nur dessen Adresse, `allowed_networks` schützt dann nicht, der Zugriff muss am Proxy eingeschränkt werden.

## Tests

```bash
.venv/bin/python -m unittest discover -s test
```
