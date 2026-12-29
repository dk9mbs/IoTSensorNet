# Govee2Mqtt

Govee2Mqtt schaltet Govee-Lampen im Heimnetz über MQTT ein und aus und meldet ihren tatsächlichen Zustand
zurück. Der Dienst spricht direkt mit den Lampen (LAN-API von Govee, UDP) und braucht weder die Govee-Cloud
noch einen API-Schlüssel.

```mermaid
flowchart LR
    R[restapi] <-->|MQTT, JSON| B[MQTT-Broker]
    B <-->|MQTT, JSON| G[Govee2Mqtt]
    G <-->|LAN-API, UDP| L[Govee-Lampen]
```

Govee2Mqtt muss im selben Netz laufen wie die Lampen. Broker und restapi können an einem anderen Ort stehen,
der Dienst baut die Verbindung zum Broker von innen nach außen auf.

**Funktionsumfang:** An/Aus, Rückmeldung, automatisches Finden der Lampen. Helligkeit, Farbe und Szenen
werden nicht unterstützt.

## Installation

Voraussetzungen:

- Debian 11 oder neuer (systemd ab Version 247), Internetzugang für `pip`
- „LAN Control“ ist in der Govee-App bei jeder Lampe eingeschaltet (Einstellungen des Geräts). Fehlt der
  Schalter, unterstützt das Modell die LAN-API nicht.
- UDP-Port 4002 ist frei und in der Firewall eingehend erlaubt

```bash
git clone https://github.com/dk9mbs/IoTSensorNet.git
cd IoTSensorNet/Govee2Mqtt
sudo ./install.sh
```

Das Skript fragt Host, TLS, Port, Benutzer und Passwort des Brokers ab, richtet alles ein und startet den
Dienst. **Update:** `git pull`, dann `sudo ./install.sh` erneut ausführen. Die Konfiguration bleibt erhalten.

| Pfad | Inhalt |
|---|---|
| `/opt/govee2mqtt/` | Programm und eigene Python-Umgebung (`.venv`) |
| `/etc/govee2mqtt.conf` | Konfiguration mit Broker-Passwort, nur für root lesbar |
| `/etc/systemd/system/govee2mqtt.service` | systemd-Dienst |

Der Dienst läuft unter einem dynamischen Benutzer ohne root-Rechte und ohne Zugriff auf `/home`. Die
Konfiguration reicht ihm systemd beim Start durch (`LoadCredential`).

## Zwei Namen je Lampe

| Platzhalter | Beispiel | Verwendung |
|---|---|---|
| `<id>` | `AA:BB:CC:DD:EE:FF:00:11` | Govee-Geräte-ID, 8 Byte, meldet die Lampe selbst. Sie ist die ID in `iot_device`, steht als `src` in jeder Meldung und bildet das Topic für Befehle. |
| `<name>` | `shellygoveeh7075-aabbccddeeff0011` | Modell und Geräte-ID in Kleinbuchstaben, bildet die Topics für Meldungen. |

Die Geräte-ID ist nicht die MAC-Adresse. Ein Netzwerkscan führt dieselbe Lampe deshalb unter einem anderen Eintrag.

## MQTT-Schnittstelle

Die Nachrichten haben das JSON-Format, das auch Shelly-Geräte ab der zweiten Generation verwenden. Die restapi
kann es bereits lesen und schreiben. Mit Shelly-Hardware hat der Dienst sonst nichts zu tun.

Das Format ist ein einfaches RPC über MQTT, angelehnt an JSON-RPC: Ein Aufruf nennt Methode und Parameter, die
Antwort geht an den Absender. Dazu kommen Meldungen, die ein Gerät von sich aus schickt.

| Topic | Richtung | Inhalt |
|---|---|---|
| `<id>/rpc` | an die Lampe | Befehl |
| `<src>/rpc` | an den Absender | Antwort auf den Befehl, `<src>` stammt aus dem Befehl |
| `<name>/events/rpc` | von der Lampe | Statusmeldung |
| `<name>/online` | von der Lampe | `true` oder `false`, retained |

Der Dienst sendet mit QoS 1. Nur `online` ist retained.

`<name>` beginnt mit `shelly`, weil die restapi Statusmeldungen nur von Topics der Form `shelly…/events/rpc`
annimmt (Tabelle `api_mqtt_message_bus`). Welche Lampe gemeint ist, liest sie aus `src`, nicht aus dem Topic.

### Befehl: Lampe schalten

Topic `<id>/rpc`:

```json
{
  "id": 4711,
  "src": "iot_restapi/shelly/status",
  "method": "Switch.Set",
  "params": {"id": 0, "on": true}
}
```

| Feld | Bedeutung |
|---|---|
| `id` | Nummer des Aufrufs, frei wählbar. Sie steht in der Antwort wieder drin. |
| `src` | Absender. Die Antwort geht an `<src>/rpc`. Ohne `src` gibt es keine Antwort. |
| `method` | aufgerufene Methode |
| `params.id` | Kanal des Geräts, bei Lampen immer `0` (nicht mit dem äußeren `id` verwechseln) |
| `params.on` | `true` = an, `false` = aus |

Weitere Methoden:

| Methode | `params` | Wirkung |
|---|---|---|
| `Switch.Toggle` | `{"id": 0}` | umschalten |
| `Switch.GetStatus` | `{"id": 0}` | Zustand des Kanals abfragen |
| `Shelly.GetStatus` | keine | gesamten Status abfragen |

### Antwort: Befehl angenommen

Topic `<src>/rpc`, hier `iot_restapi/shelly/status/rpc`:

```json
{
  "id": 4711,
  "src": "AA:BB:CC:DD:EE:FF:00:11",
  "dst": "iot_restapi/shelly/status",
  "result": {"was_on": false}
}
```

`was_on` ist der letzte bekannte Zustand vor dem Befehl. **Die Antwort bestätigt nur den Empfang**, nicht das
Schalten. Ist der Befehl ungültig, steht statt `result` ein Fehler darin:

```json
"error": {"code": -103, "message": "Switch.Set: 'on' muss true oder false sein"}
```

### Statusmeldung: Lampe hat geschaltet

Topic `<name>/events/rpc`:

```json
{
  "src": "AA:BB:CC:DD:EE:FF:00:11",
  "dst": "shellygoveeh7075-aabbccddeeff0011/events",
  "method": "NotifyStatus",
  "params": {
    "ts": 1798570935.09,
    "switch:0": {"id": 0, "output": true, "source": "MQTT"}
  }
}
```

**Das ist die eigentliche Rückmeldung.** `switch:0` ist der Schaltkanal 0, `output` der Zustand, den die Lampe
selbst gemeldet hat, `ts` die Unix-Zeit. `source` ist fest und sagt nichts darüber, wer geschaltet hat.

`NotifyStatus` kommt nach einem bestätigten Befehl und immer dann, wenn sich der Zustand auf anderem Weg
geändert hat, zum Beispiel über die Govee-App.

### Voller Status

Alle 5 Minuten, nach dem Verbinden mit dem Broker und wenn eine Lampe wieder erreichbar ist, kommt auf demselben
Topic `NotifyFullStatus`. Er enthält zusätzlich die Netzwerkdaten, daraus aktualisiert die restapi `iot_device`:

```json
"params": {
  "ts": 1798570929.76,
  "switch:0": {"id": 0, "output": true, "source": "MQTT"},
  "wifi": {"sta_ip": "192.0.2.10", "status": "got ip", "ssid": "", "rssi": 0}
}
```

Die LAN-API liefert keine Signalstärke, `rssi` ist deshalb immer `0`. `ssid` stammt aus der Konfiguration.

### Erreichbarkeit

`<name>/online` wird `false`, wenn eine Lampe drei Statusabfragen nacheinander nicht beantwortet, und beim
Beenden des Dienstes. Ein Last Will ist nicht eingerichtet: Stürzt der Dienst ab, bleibt der letzte Wert stehen.

## Govee-LAN-API

Die Lampen sprechen JSON über UDP, unverschlüsselt und ohne Anmeldung.

| Port | Ziel | Zweck |
|---|---|---|
| 4001 | Lampe, Multicast `239.255.255.250` oder direkt | Suche |
| 4002 | Govee2Mqtt | alle Antworten der Lampen, fest vorgegeben |
| 4003 | Lampe, direkt | Befehle und Statusabfrage |

```json
{"msg": {"cmd": "scan", "data": {"account_topic": "reserve"}}}
{"msg": {"cmd": "turn", "data": {"value": 1}}}
{"msg": {"cmd": "devStatus", "data": {}}}
```

Auf `scan` antwortet die Lampe mit Geräte-ID (`device`) und Modell (`sku`), auf `devStatus` mit `onOff` 0 oder 1.
**Auf `turn` antwortet sie nicht.** Deshalb fragt der Dienst nach jedem Befehl den Status ab.

Weil Port 4002 fest ist, kann je Rechner nur ein Programm die LAN-API nutzen.

## Ablauf

```mermaid
sequenceDiagram
    participant R as restapi
    participant G as Govee2Mqtt
    participant L as Lampe
    R->>G: Switch.Set on=true
    G-->>R: Antwort was_on=false
    G->>L: turn 1
    loop alle 0,5 s, höchstens 10 s
        G->>L: devStatus
        L-->>G: onOff
    end
    G->>R: NotifyStatus output=true
```

- **Start:** Der Dienst sucht sofort nach Lampen, danach alle 60 Sekunden. Neue Lampen und geänderte
  IP-Adressen erkennt er dabei von selbst. Gefundene Lampen werden nicht gespeichert.
- **Schalten:** UDP-Pakete können verloren gehen, `turn` wird deshalb alle 2 Sekunden wiederholt, bis die Lampe
  den neuen Zustand meldet.
- **Keine Bestätigung nach 10 Sekunden:** Der Fehler steht im Log. Antwortet die Lampe gar nicht, wird kein
  Status gesendet. Die restapi setzt den Datenpunkt dann nach ihrer eigenen Wartezeit auf `nack`.
- **Schalten über die Govee-App:** Jede Lampe wird alle 10 Sekunden abgefragt, so lange kann es dauern.
- **Verbindung zum Broker weg:** Der Dienst verbindet sich neu und sendet dann den vollen Status. Befehle aus der
  Zwischenzeit werden nicht nachgeholt, gespeicherte (retained) Befehle übergangen. So schaltet nichts verspätet.

## Konfiguration

`/etc/govee2mqtt.conf`, danach `sudo systemctl restart govee2mqtt`. Vorlage: `govee2mqtt.conf.example`.

| Abschnitt | Schlüssel | Bedeutung |
|---|---|---|
| `[mqtt]` | `host`, `port`, `username`, `password` | Zugang zum Broker |
| | `tls`, `ca_file` | TLS, bei Verbindungen über das Internet unbedingt einschalten. `ca_file` nur bei eigener CA |
| | `client_id` | Vorgabe `govee2mqtt`, muss am Broker eindeutig sein |
| `[govee]` | `scan_ips` | Lampen zusätzlich direkt anfragen, falls Multicast sie nicht erreicht |
| | `ignore` | Geräte-IDs oder Modelle, die nicht gemeldet werden |
| | `ssid` | WLAN-Name für `iot_device` |
| | `poll_sec` (10), `scan_sec` (60), `full_status_sec` (300) | Abstände in Sekunden |
| | `bind_ip` | eigene IP, nur bei mehreren Netzwerkkarten |

Schränkt der Broker die Topics je Benutzer ein, braucht Govee2Mqtt bei Mosquitto:

```
user govee
topic read +/rpc
topic write +/events/rpc
topic write +/online
topic write iot_restapi/shelly/status/rpc
```

## Lampe in der restapi einrichten

1. Gerät (`iot_device`, ID `<id>`) und Kanal `0` (`iot_device_channel`) legt die restapi mit dem ersten vollen
   Status an. Name ist dann die ID, Hersteller `shelly`, Status `new`: bitte anpassen.
2. Einen Datenpunkt (`iot_datapoint`) mit Fähigkeit `switch` und diesem Kanal anlegen.
3. Der Istwert erscheint mit der nächsten Statusmeldung, spätestens nach 5 Minuten.

## Testen und Fehler suchen

```bash
sudo journalctl -u govee2mqtt -f
mosquitto_sub -h BROKER -u govee -P PASSWORT -v -t '+/events/rpc'
mosquitto_pub -h BROKER -u BENUTZER -P PASSWORT -t 'AA:BB:CC:DD:EE:FF:00:11/rpc' \
  -m '{"id": 1, "src": "test", "method": "Switch.Set", "params": {"id": 0, "on": true}}'
```

Alle Pakete anzeigen, dazu den Dienst vorher anhalten:

```bash
sudo systemctl stop govee2mqtt
sudo /opt/govee2mqtt/.venv/bin/python /opt/govee2mqtt/govee2mqtt.py --debug
```

| Meldung oder Symptom | Ursache |
|---|---|
| Lampe fehlt im Log | „LAN Control“ aus, anderes Netz, Client-Isolation im WLAN, Firewall auf UDP 4002 oder Multicast blockiert (`scan_ips` setzen) |
| `Address already in use` | Ein anderes Programm belegt UDP 4002, zum Beispiel ein ioBroker-Adapter |
| `MQTT-Anmeldung abgelehnt` | Benutzer oder Passwort falsch |
| Kein `Befehl` im Log | Der Dienst darf `<id>/rpc` nicht lesen, oder der Absender nutzt eine andere ID |
| `nicht bestaetigt` | Die Lampe hat nicht reagiert, meist stromlos oder schlechter Empfang |

## Deinstallation

```bash
sudo systemctl disable --now govee2mqtt
sudo rm -r /opt/govee2mqtt /etc/govee2mqtt.conf /etc/systemd/system/govee2mqtt.service
sudo systemctl daemon-reload
```
