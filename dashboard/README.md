# Smarthome-Dashboard

Eigene Flask-App für die Datenpunkte der restapi (`iot_datapoint`). Sie zeigt Räume, Lampen, Fenster- und Türkontakte, Thermostate, Rauchmelder und die Rückmeldungen der Geräte. Grundlage ist [smarthome-datapoint-rule.md](../restapi/docs/smarthome-datapoint-rule.md), Abschnitt 6.5.

| Weg | Technik |
|---|---|
| Schalten | Browser → App → `PUT /api/v1.0/data/iot_datapoint/<id>` mit `target_value` |
| Rückmeldungen und Taster | `restapi/<instance>/solution/iot/event/iot_datapoint/state/+` und `…/event/+` (MQTT) → App → Browser (SSE) |
| Rückmeldung ohne MQTT | Nach jedem Befehl liest die App den Datenpunkt per REST, bis das Gerät geantwortet hat (höchstens 2 Minuten) |
| Messwerte | `…/iot_sensor_data/insert/+` (MQTT), dazu alle 60 Sekunden `iot_sensor.last_value` per REST |

Der API-Key und der MQTT-Benutzer bleiben auf dem Server. Der Broker braucht deshalb **keinen** WebSocket-Listener.

## Anzeige

- Der Schalter zeigt den Sollwert, die Lampe den Istwert. Gestrichelt blau: `pending`, gestrichelt orange: `nack`.
- Oben wählt man einen Raum oder mit EG, OG … eine ganze Etage, der Browser merkt sich die Auswahl. „Protokoll“ am Ende zeigt die letzten 100 Schaltbefehle, Rückmeldungen und Tastendrücke seit dem Start der App. Auf dem Smartphone ist das eine Zeile zum Wischen. Dort zeigt die Kopfzeile bei einer Auswahl nur noch Probleme (z. B. Alarm oder fehlende Bestätigung).
- Ab 761 Pixel Breite (Tablet, Notebook) stehen die Lampen als Kacheln von links nach rechts, kleine Räume nebeneinander.
- Jeder aktive Datenpunkt mit der Fähigkeit `switch` erscheint von selbst in seinem Raum, ohne Raum unter „Ohne Raum“.
- Fenster- und Türkontakte sind die Datenpunkte mit Fähigkeit `contact`. Sie werden nur angezeigt, `open` ist farbig hervorgehoben. Steht „Tür“ oder „Tor“ im Namen, erscheint das Symbol einer Tür, sonst das eines Fensters. Der Hausstatus nennt, wie viele offen sind und wie viele noch nichts gemeldet haben.
- Thermostate werden nur angezeigt. Erkannt werden sie an der Sensor-ID (`TRV_…_CURRENT`, `_TARGET`, `_BATTERY`), der Raum kommt aus `iot_sensor.room_id`.
- Rauchmelder werden an `…_smokealarm`, `_smokefault`, `_battery`, `_lifeend` und `_online` erkannt. „Kein Alarm“ steht nur da, wenn jeder Melder online ist und sich in den letzten 120 Minuten gemeldet hat (`smoke_max_age_min`). Die Anzeige ersetzt keinen Rauchmelder und verschickt keinen Alarm.

## Kacheln anderer Lösungen

Andere Lösungen der restapi können eigene Kacheln anzeigen, z. B. der Müllkalender. Das Dashboard kennt diese Lösungen nicht: Es ruft alle 15 Minuten (`widgets_refresh_sec`) die Aktion `iot_dashboard_get_widgets` auf und zeigt, was sie liefert. Ist die Lösung nicht installiert, fehlt nur ihre Kachel. Die Kacheln stehen in der Ansicht „Alle“ über den Räumen.

Eine Lösung trägt dafür ein Plugin in `api_event_handler` ein (`publisher=iot_dashboard_get_widgets`, `event=execute`, `type=before`, `run_async=0`). Es **hängt** seine Kachel an, damit die der anderen Lösungen bleiben:

```python
def config():
    return {"raise_exception": False}     # ein Fehler darf die anderen Kacheln nicht verhindern

def execute(context, plugin_context, params, api):
    params['output'].setdefault('widgets', []).append({
        "type": "list", "title": "Müllabfuhr", "sorting": 100,
        "summary": "Morgen: Restabfall",
        "items": [{"text": "Restabfall", "note": "bis 240l", "date": "2026-12-30", "color": "#2F4F4F"}]})
```

| Feld der Kachel | Bedeutung |
|---|---|
| `title` | Überschrift, Pflicht |
| `type` | Darstellung, bisher nur `list` (Vorgabe). Kacheln mit unbekanntem Typ werden weggelassen |
| `sorting` | Reihenfolge, Vorgabe 100 |
| `summary` | kurzer Text für den Hausstatus. Ob und wann er da steht, entscheidet das Plugin |
| `items` | Zeilen, höchstens 50 |

| Feld der Zeile | Bedeutung |
|---|---|
| `text` | Hauptzeile, Pflicht |
| `note` | kleine Zeile darunter |
| `value` | fertig formatierter Wert rechts, z. B. `1.234,50 €` |
| `date` | Datum `JJJJ-MM-TT`, wird als „Morgen“ oder „in 3 Tagen“ mit Wochentag angezeigt |
| `color` | Farbpunkt, `#RRGGBB` |
| `state` | `ok`, `warn` oder `alarm`, hebt die Zeile hervor |

- Es sind nur Daten erlaubt, HTML wird als Text angezeigt. Texte werden nach 200 Zeichen abgeschnitten.
- Das Plugin liest mit den Rechten des Dashboard-Benutzers `IoTSrv`. Die Lösung muss dessen Gruppe 10000 das Leserecht auf ihre Tabellen geben.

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
| `restapi.widgets_refresh_sec` | Abstand in Sekunden für die Kacheln anderer Lösungen, Vorgabe 900 |
| `instance` | Instanz-ID der restapi (`instance.id` in deren `config.py`), Teil der Topics |
| `rooms` | je `iot_room.id` der Sensor für Temperatur und Feuchte. Ohne Eintrag kommt die Temperatur vom Thermostat |
| `header` | weitere Werte in der Kopfzeile |
| `allowed_networks` | Netze, die zugreifen dürfen, Vorgabe sind die privaten Netze |
| `allowed_hosts` | Hostnamen für den Aufruf, z. B. `smarthome.fritz.box`. IP-Adressen gehen immer |

## Apache als Reverse Proxy

`apache-smarthome.conf.example` stellt das Dashboard per HTTPS bereit und lässt nur Geräte mit eigenem Schlüssel zu. Ohne gültigen Schlüssel antwortet Apache mit 403, die App bekommt davon nichts mit.

1. Das Gerät öffnet **einmal** `https://<host>/?key=<schlüssel>`.
2. Apache prüft den Schlüssel, legt ihn als Cookie ab (`HttpOnly`, `Secure`, 1 Jahr) und leitet auf die Adresse ohne Schlüssel um.
3. Danach genügt das Cookie. Der Schlüssel steht weder im Log noch in der Adresszeile.

**Nicht den API-Key der restapi nehmen:** Er gilt für viel mehr als das Dashboard, und ein Link landet leicht in Chats oder im Browserverlauf.

Einrichten:

```bash
sudo a2enmod ssl proxy_http rewrite headers http2
sudo cp apache-smarthome.conf.example /etc/apache2/sites-available/smarthome.conf   # SMARTHOME_HOST und Zertifikat anpassen

# je Gerät ein Schlüssel: "<schlüssel> <name>", Name ohne Leerzeichen
sudo install -m 640 -o root -g www-data /dev/null /etc/apache2/smarthome-devices.txt
echo "$(openssl rand -hex 32) handy-markus" | sudo tee -a /etc/apache2/smarthome-devices.txt

sudo a2ensite smarthome && sudo apache2ctl configtest && sudo systemctl reload apache2
```

- Läuft Apache auf demselben Rechner, die App nur noch lokal starten (`--bind 127.0.0.1:5080`). Sonst kommt man über Port 5080 am Schlüssel vorbei.
- Läuft er auf einem anderen Rechner, in `ProxyPass` dessen Ziel anpassen und Port 5080 per Firewall nur für den Proxy öffnen.
- Gerät sperren: Zeile löschen, das wirkt ab der nächsten Anfrage. Eine offene Seite zeigt noch Werte, bis ihre Verbindung endet (`systemctl restart apache2` trennt sie sofort).
- Das Log nennt den Namen des Geräts, von dem geschaltet wurde.

## Sicherheit

Es gibt keine Anmeldung: Wer im Heimnetz ist, kann schalten. Den Port 5080 nicht nach außen freigeben. Hinter einem Reverse Proxy sieht die App nur dessen Adresse, `allowed_networks` schützt dann nicht, der Zugriff muss am Proxy eingeschränkt werden (siehe oben).

## Tests

```bash
.venv/bin/python -m unittest discover -s test
```
