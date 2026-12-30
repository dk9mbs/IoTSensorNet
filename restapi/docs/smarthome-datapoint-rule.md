# Spezifikation: Smarthome-Zentrale mit Datenpunkten und Regeln (`iot_datapoint`, `iot_rule`)

Stand: 20.12.2026 · Status: Stufen 1 bis 3 umgesetzt, Stufe 4 offen (11.1) · Lösung: IoTSensorNet (10000)

## 1. Ziel

Die Logik des Smarthomes liegt in der restapi. Shellys werden direkt über MQTT angesprochen. Govee und andere Geräte ohne eigenes MQTT bleiben an ioBroker, der nur noch als Medienwandler dient und keine Skripte mehr ausführt.

Diese erste Stufe schafft zwei Dinge:

- **Logische Datenpunkte** (`iot_datapoint`): Jedes Ding, mit dem Regeln arbeiten („Licht Flur“, „Taster Flur“, „Bewegung Flur“), hat einen **Sollwert** und einen **Istwert**, unabhängig vom Hersteller.
- **Einfache Regeln** (`iot_rule`): „Wenn Datenpunkt A zu Wert X wird, setze Datenpunkt B auf Wert Y“.

Damit funktionieren Taster → Licht, Bewegung → Licht und Licht → Licht, für Shelly und für Geräte hinter ioBroker.

## 2. Abgrenzung

Nicht Teil dieser Stufe (siehe 13, Folgethemen):

- Bedingungen an Regeln (Uhrzeit, Sonne, Zustand anderer Datenpunkte)
- mehrere Aktionen je Regel, mehrere verzögerte Aktionen (eine gibt es seit 28.12.2026, 6.8)
- Szenen
- Unterscheidung, wer geschaltet hat (restapi, Shelly-App, ioBroker), und Pausieren der Automatik
- Zeit-Auslöser (Regeln über `api_schedule`)
- Dashboard bzw. Raumübersicht im Portal
- Notbetrieb des Wandschalters ohne restapi (Shelly-Script)
- Shellys der ersten Generation (Topics `shellies/…`)

Unverändert bleiben `iot_device`, `iot_device_channel`, `iot_sensor`, `iot_sensor_data`, das Routing (`iot_device_routing`, `iot_sensor_routing`) und die Stammdaten (auch zu Tuya). Bestehende Dashboards und Auswertungen laufen weiter.

**Alte Plugins zum Schalten (Shelly, dk9mbs, Tuya):** Sie werden abgeschaltet, das Smarthome ersetzt sie (Handler-IDs aus dem `install.sql` der Lösung):

| id | Plugin | bisher |
|---|---|---|
| 10000008 | `iot_action_shelly_mqtt` | Shelly schalten |
| 10000009 | `iot_plugin_shelly_sub_switsh_set` | `Switch.Set` mitlesen, Status über `iot_lib_device_status` melden |
| 10000021 | `iot_action_dk9mbs_mqtt` | dk9mbs-Gerät schalten |
| 10000013 | `iot_plugin_dk9mbs_sub_switsh_set` | Status von dk9mbs-Geräten melden |
| 10000007 | `iot_action_gw` | Tuya-Gerät schalten, wird nicht mehr gebraucht |
| 10000010 | `iot_action_device_switch` | verteilt nach Hersteller an die drei Aktionen oben |

Das `install.sql` der Lösung legt sie für neue Instanzen nicht mehr an (die `INSERT` sind auskommentiert) und schaltet sie auf bestehenden Instanzen ab: `UPDATE api_event_handler SET is_enabled=0 WHERE id IN (10000007,10000008,10000009,10000010,10000013,10000021);`. Die Endpunkte `/iot/v1.0/device/…` meldet `iot_app_start` nicht mehr an. Weiter laufen `iot_plugin_shelly_notify_status` (Shelly-Status in `iot_device` und `iot_device_channel`), `iot_setlast_value` (Messwerte) und `iot_plugin_shelly_ble_sensor` (Messwerte der Shelly-BLE-Sensoren). `iot_device` füllen die Agenten `nmap` und `shelly` aus dem Projekt IoT-Dashboard. Bei Shellys ist die ID der Hostname, z. B. `shelly1pmminig3-34b7dac7ebd4`, das ist zugleich ihre MQTT-Kennung.

## 3. Architektur

**Heim-Instanz und eigener Broker** (entschieden 19.12.2026): Die Zentrale läuft auf der Heim-Instanz der restapi. Von unterwegs bzw. von der Prod-Instanz geht der Zugriff über das MQTT-Relay (Remote-Aktionen). Broker ist ein eigener Mosquitto, nicht der MQTT-Server von ioBroker, damit die Shellys nicht vom Neustart von ioBroker abhängen.

| Teil | Aufgabe | Logik |
|---|---|---|
| restapi (Heim-Instanz) | Datenpunkte, Soll/Ist, Regeln, UI | ja, die gesamte Logik |
| Mosquitto (eigener Broker) | Nachrichten zwischen Shellys, ioBroker, X-Sense-Basis und restapi | nein |
| Shellys (Gen2) | direkt am Broker, RPC über MQTT | nein |
| ioBroker | Medienwandler für Govee und andere | nein |
| X-Sense-Basis SBS50 | Rauchmelder, meldet im Home-Assistant-MQTT-Format, nur lesen | nein |

### 3.1 Broker-Profile (`api_mqtt_broker`)

Die Heim-Instanz bindet zwei Broker an, jeder als eigenes Profil. `msgservice` hält je Profil eine eigene Verbindung, die Verbindungen sind voneinander unabhängig.

| Profil | Broker | wofür |
|---|---|---|
| `smarthome` | interner Mosquitto | Shellys, ioBroker (`iob/…`), X-Sense (`homeassistant/…`), Senden über `iot_lib_datapoint.send` |
| `relay` | öffentlicher Broker | Remote-Aktionen zwischen den Instanzen (`docs/mqtt-relay.md` der restapi) |
| `default` | wie bisher | vom Smarthome nicht genutzt |

- **Empfangen:** Welcher Broker eine Meldung liefert, bestimmt die `broker_id` des Eintrags in `api_mqtt_message_bus`. Die Plugins selbst kennen den Broker nicht.
- **Senden:** `iot_lib_datapoint.send` ruft `api.mqtt.publish(..., broker="smarthome")` auf. Der Name steht fest im Code, eine eigene Einstellung gibt es nicht, solange es nur einen internen Broker gibt.
- **Ausfall:** Ist der öffentliche Broker nicht erreichbar, schaltet das Smarthome weiter. Shellys und Regeln hängen nur am internen Broker.

### 3.2 Wandschalter und Taster

Die Eingänge der Shellys laufen im Modus **„detached“**: Ein Tastendruck schaltet am Shelly nichts, er meldet nur ein Ereignis (`single_push`, `double_push`, `long_push`) über MQTT. Geschaltet wird ausschließlich über eine Regel der restapi.

Über die Shelly-App, die Govee-App oder ioBroker kann weiterhin direkt geschaltet werden. Die restapi erfährt das über die Statusmeldung des Geräts (Istwert) und gleicht den Sollwert an (5.2).

### 3.3 Topics

**Shelly (Gen2, unverändert):** `<shelly-id>/rpc` ist der Eingang für Befehle an den Shelly, Ereignisse und Status meldet er auf `<shelly-id>/events/rpc`. Das MQTT-Präfix am Shelly bleibt auf der Vorgabe (Geräte-ID).

Einträge in `api_mqtt_message_bus`:

| id | Topic | Alias | Änderung |
|---|---|---|---|
| 100000001 | `+/rpc` | `iot_shelly/` | auf der Heim-Instanz von Hand abschalten, gehört nur zum alten `iot_plugin_shelly_sub_switsh_set` |
| 100000004 | `+/events/rpc` | `iot_shelly_events/` | `install.sql`: `broker_id=smarthome` |
| 100000005 | `shelly/ble/gateway/+` | `iot_shelly_ble_events/` | `install.sql`: `broker_id=smarthome_sensor`, wenn dieses Profil ausgefüllt und aktiv ist, sonst `smarthome` (3.4) |

Das `install.sql` der Lösung setzt das Profil bei jedem Lauf:

```sql
UPDATE api_mqtt_message_bus SET broker_id='smarthome' WHERE id=100000004 AND solution_id=10000;
UPDATE api_mqtt_message_bus SET broker_id=IF(EXISTS(SELECT 1 FROM api_mqtt_broker WHERE id='smarthome_sensor' AND is_enabled=-1 AND host<>''), 'smarthome_sensor', 'smarthome')
    WHERE id=100000005 AND solution_id=10000;
```

Das gilt für jede Instanz, auf der die Lösung installiert ist. Dort empfängt `msgservice` die Shelly-Meldungen erst, wenn das Profil `smarthome` ausgefüllt und aktiv ist. Die Einträge für dk9mbs-Geräte werden auf der Heim-Instanz von Hand abgeschaltet.

**ioBroker (neu, Adapter `mqtt-client`):**

| Richtung | Topic | Inhalt |
|---|---|---|
| ioBroker → restapi | `iob/<state-pfad>` | State als Objekt (JSON), retained |
| restapi → ioBroker | `iob/<state-pfad>/set` | nur der Wert, z. B. `true`; ioBroker setzt ihn mit `ack=false` |

**Format „als Objekt“** (entschieden 19.12.2026): Im Adapter `mqtt-client` ist beim Veröffentlichen je State „als Objekt“ eingeschaltet. Die Payload ist dann der ganze State, nicht nur der Wert:

```json
{"val": true, "ack": true, "ts": 1766170000000, "q": 0, "from": "system.adapter.govee.0", "lc": 1766170000000}
```

- **Warum:** Ein Befehl der restapi ändert den State in ioBroker sofort, aber mit `ack=false`. Erst wenn das Gerät den Zustand bestätigt, steht er auf `ack=true`. Nur mit dem Objekt sieht die restapi den Unterschied. Mit dem reinen Wert hielte sie ihren eigenen Befehl für die Rückmeldung des Geräts, der Istwert stünde zu früh auf dem neuen Wert.
- **Auswertung:** `iot_datapoint_iob` nimmt nur Meldungen mit `ack=true` als Istwert, `ack=false` wird übergangen. Gültig ist `val`, die übrigen Felder werden nicht gebraucht.
- **Ein Topic je State:** Lässt der Adapter je State nur ein Topic für Senden und Empfangen zu, laufen Istwert und Befehl über dasselbe Topic. Das funktioniert trotzdem, weil die eigenen Befehle mit `ack=false` übergangen werden. Wie die Topics im Adapter tatsächlich aussehen, wird bei der Einrichtung an einem Govee-State geprüft (`mosquitto_sub -v -t 'iob/#'`), danach wird diese Tabelle angepasst.

`<state-pfad>` ist die ID des States mit `/` statt `.`, z. B. State `govee.0.H6159_A1B2.power` → Topic `iob/govee/0/H6159_A1B2/power`. In ioBroker werden nur die States zum Veröffentlichen freigegeben, die die restapi braucht.


**X-Sense-Rauchmelder (neu, Home-Assistant-MQTT der Basis SBS50):**

Die Basis meldet jeden Rauchmelder (Modell XS01-M, im Haus 12 Stück) mit fünf Sensoren, alle als `binary_sensor`, retained, QoS 1. Die Kennung eines Melders ist `<basis>_<nr>`, z. B. `SBS5015A9F441_00000008`. Es gibt keine Befehls-Topics, die Melder haben keinen Sollwert.

| Topic | Inhalt |
|---|---|
| `homeassistant/binary_sensor/<melder>/<melder>_<sensor>/config` | Beschreibung des Sensors: `name`, `state_topic`, `device_class`, `payload_on`, `payload_off`, `device.name` |
| `homeassistant/binary_sensor/<melder>/<melder>_<sensor>/state` | Zustand: `{"status": "Cleared"}` |

| Sensor | Bedeutung | `payload_on` / `payload_off` |
|---|---|---|
| `smokealarm` | Rauch | `Detected` / `Cleared` |
| `smokefault` | Störung | `Fault` / `Normal` |
| `battery` | Batterie schwach | `Low` / `Normal` |
| `lifeend` | Lebensende erreicht | `EOL` / `Normal` |
| `online` | Funkverbindung zur Basis | `Online` / `Offline` |

### 3.4 Spuren: Schalten vor Messwerten

`msgservice` arbeitet die Meldungen eines Broker-Profils nacheinander ab. Alle Shellys melden zur vollen Minute gleichzeitig ihre Zählerstände, X-Sense etwa alle 5 Minuten alle Melder auf einmal. Ein Tastendruck wartet dann mehrere Sekunden. Deshalb laufen die Meldungen in getrennten Spuren, jede ein eigenes Profil in `api_mqtt_broker` auf denselben Mosquitto (`docs/mqtt-relay.md` der restapi, 6.4):

| Profil | Einträge im Message-Bus |
|---|---|
| `smarthome` | 100000004 mit `payload_regex` (Schalten, Tastendrücke), 100000009 mit `payload_regex` (BTHome: Bewegungsmelder, Tür-/Fensterkontakte, Taster) |
| `smarthome_ble` | 100000007 mit `payload_regex` (BTHome: alles andere außer Heizkörperthermostaten, z. B. Thermometer) |
| `smarthome_sensor` | 100000005 (Thermometer über das BLE-Gateway), 100000006 (X-Sense), 100000008 mit `payload_regex` (Shelly: Zählerstände und Antworten, ohne reine Schaltzähler) |

Voraussetzung ist eine restapi mit dem Feld `payload_regex`. Das `install.sql` legt die Profile `smarthome_ble` und `smarthome_sensor` sowie den Eintrag 100000008 inaktiv an; 100000007 bleibt zunächst auf `smarthome`. Solange sie nicht eingeschaltet sind, bleibt alles wie bisher. **Einschalten:**

1. Profil `smarthome_sensor` wie `smarthome` ausfüllen, aber mit eigener `client_id` (oder leer), und aktivieren.
2. Den Filter setzen und den zweiten Eintrag aktivieren, immer beides zusammen. Ohne den Filter liefen Zählerstände doppelt, ohne den zweiten Eintrag gingen sie verloren:

```sql
UPDATE api_mqtt_message_bus SET payload_regex='"method":\\s*"Notify\\w*".*"(output|events)":' WHERE id=100000004;
UPDATE api_mqtt_message_bus SET is_enabled=-1 WHERE id=100000008;
```

3. `msgservice` neu starten.

**BTHome in die eigene Spur legen:** Die Zugangsdaten aus `smarthome` übernehmen (die `client_id` bleibt leer, sonst trennen sich beide Verbindungen gegenseitig), dann den Eintrag umhängen und `msgservice` neu starten:

```sql
INSERT INTO api_mqtt_broker (id, name, host, port, use_tls, ca_file, username, password, keepalive, qos, run_as_user_id, is_enabled, solution_id)
    SELECT 'smarthome_ble', 'Smarthome Bluetooth (interner Mosquitto)', host, port, use_tls, ca_file, username, password, keepalive, qos, run_as_user_id, -1, 10000
    FROM api_mqtt_broker s WHERE s.id='smarthome' AND s.host<>''
    ON DUPLICATE KEY UPDATE host=s.host, port=s.port, use_tls=s.use_tls, ca_file=s.ca_file, username=s.username, password=s.password,
        keepalive=s.keepalive, qos=s.qos, run_as_user_id=s.run_as_user_id, is_enabled=-1;
UPDATE api_mqtt_message_bus SET broker_id='smarthome_ble' WHERE id=100000007
    AND EXISTS (SELECT 1 FROM api_mqtt_broker WHERE id='smarthome_ble' AND is_enabled=-1 AND host<>'');
```

**Bewegungsmelder und Tür-/Fensterkontakte in der schnellen Spur (30.12.2026):** `+/events/ble` hat zwei Einträge mit gegensätzlichen Filtern, jede Meldung läuft genau einmal. 100000009 nimmt nur Meldungen, deren Payload auf `2100` oder `2101` endet (BTHome-Kennung `21` = Bewegung) oder auf `2d00` oder `2d01` und danach `3f` mit vier Zeichen (`2d` = Fenster, `3f` = Drehwinkel), 100000007 alle übrigen (außer Heizkörperthermostaten, siehe unten). So wartet das Licht nicht auf Messwerte, auch wenn 100000007 auf `smarthome_ble` oder `smarthome_sensor` liegt. Das `install.sql` legt beides an. **Zurücknehmen:** bei 100000009 die `broker_id` auf das Profil von 100000007 setzen, nicht den Eintrag abschalten, sonst gehen diese Meldungen verloren. Danach `msgservice` neu starten.

**Bluetooth-Taster in der schnellen Spur (30.12.2026):** 100000009 nimmt auch Taster wie den BLU Wall Switch 4. Erkannt werden sie am ganzen Aufbau der Payload: `44` oder `40`, `00` mit der laufenden Nummer, optional `01` mit der Batterie, danach nur noch Tasten (`3a` mit dem Ereignis), z. B. `4400aa01643a013a003a003a00`. Nur nach `3a` zu suchen reicht nicht, die Zeichen können auch in einer Temperatur stehen (5,8 °C = `453a00`). 100000007 schließt dieselben Meldungen aus, `test/test_message_bus_filter.py` prüft beide Filter gegeneinander.

**Thermometer in der langsamen Spur (30.12.2026):** 100000005 lief vorher auf `smarthome`. Zu jedem Messwert werden auch Taupunkt und absolute Feuchte gespeichert, das belegte die Spur meist 2 bis 3, in einem Fall 13 Sekunden. Ein Tastendruck, der in dieser Zeit kam, musste warten. Geschaltet wird über 100000005 nichts. Das `install.sql` legt den Eintrag deshalb auf `smarthome_sensor`, sobald dieses Profil ausgefüllt und aktiv ist. Danach `msgservice` neu starten.

**Meldungen, die niemand auswertet (30.12.2026):** Sie werden vor dem ersten Datenbankzugriff verworfen und laufen über keinen anderen Eintrag:

| Eintrag | Verworfen | Erkennung | Grund |
|---|---|---|---|
| 100000005 | Heizkörperthermostate (Shelly BLU TRV) | `temperature` ist eine Liste, z. B. `[20, 21.5]` | kein Sensor zugeordnet, die Werte kommen über einen anderen Weg (Namespace `shelly.blutrv`) |
| 100000007 | Heizkörperthermostate (Shelly BLU TRV) | Payload mit `45…45…54` (zwei Temperaturen, dann `54`) | wie oben |
| 100000008 | reine Schaltzähler | `NotifyStatus` mit `counts` (`on_time`, `switch_on`), ohne `aenergy`, `total_act_energy`, `wifi`, `eth`, `sys`, `ver` | kein Plugin wertet sie aus |

Zählerstände (kWh) laufen alle weiter durch. **Zurücknehmen:** den Teil im `install.sql` aus dem Filter entfernen, danach `msgservice` neu starten. Einzelheiten stehen in der „Beschreibung KI“ der Einträge.

**Pflege der Einträge:** Geändert wird grundsätzlich im `install.sql`. Jedes Einspielen setzt bei den Einträgen der Lösung IoTSensorNet (`solution_id=10000`) die „Beschreibung KI“, die Filter von 100000005 und 100000007 bis 100000009 sowie bei 100000004 und 100000005 die `broker_id` neu. Ein Eintrag mit der Lösung `customizing` bleibt unverändert, bekommt dann aber auch keine Verbesserungen mehr. Die Paare 100000004/100000008 und 100000007/100000009 deshalb immer zusammen umstellen.

Im UI eingetragen steht in den Ausdrücken nur ein Backslash (`\s`, `\w`), der doppelte gehört zur SQL-Schreibweise.

## 4. Datenmodell

### 4.1 Neue Tabelle `iot_datapoint` (logische Datenpunkte)

| Feld | Typ | Pflicht | Beschreibung |
|---|---|---|---|
| `id` | int, auto | ja | Primärschlüssel |
| `name` | varchar(100) | ja | z. B. „Licht Flur“, eindeutig |
| `room_id` | int | nein | → `iot_room` |
| `capability` | varchar(20) | ja | → `iot_datapoint_capability` (4.3), z. B. `switch`, `sensor`, `contact`, `button` |
| `device_id` | varchar(250) | nein | Herkunft Shelly: → `iot_device.id` |
| `channel` | varchar(50) | nein | Herkunft Shelly: Kanal bzw. Eingang, z. B. `0` |
| `device_channel_id` | int | nein | Herkunft Shelly: → `iot_device_channel.id`. Setzt `device_id` und `channel` (siehe unten) |
| `sensor_id` | varchar(250) | nein | Herkunft Messwert: → `iot_sensor.id` |
| `iob_state` | varchar(250) | nein | Herkunft ioBroker: State-ID, z. B. `govee.0.H6159_A1B2.power` |
| `action` | varchar(100) | nein | Herkunft eigenes Plugin: Aktion, die `send` aufruft, Name mit Präfix `iot_send_` (6.2) |
| `target_value` | varchar(50) | nein | Sollwert, schreibt nur die restapi |
| `target_on` | datetime | nein | Zeitpunkt des Sollwerts |
| `actual_value` | varchar(50) | nein | Istwert, schreibt nur das Gerät (über Plugins, 6) |
| `actual_on` | datetime | nein | Zeitpunkt des Istwerts |
| `last_event` | varchar(50) | nein | nur `button`: letztes Ereignis, z. B. `single_push` |
| `last_packet_id` | smallint | nein | nur BTHome-Taster: Paket-ID des letzten Ereignisses, erkennt Wiederholungen (6.1.2) |
| `ack_state` | varchar(10) | nein | Bestätigung des Sollwerts: `ack`, `pending`, `nack`, leer ohne Sollwert (4.4) |
| `ack_on` | datetime | nein | seit wann `ack_state` gilt |
| `delayed_target_value` | varchar(50) | nein | geplanter Sollwert, schreibt nur die restapi (6.8) |
| `delayed_target_on` | datetime | nein | Zeitpunkt, zu dem der geplante Sollwert gesetzt wird |
| `is_enabled` | smallint | ja, Default -1 | `0`: Datenpunkt wird nicht aktualisiert und löst nichts aus |

**Herkunft:** Höchstens eine Herkunft ist gefüllt: `device_id` + `channel`, `sensor_id`, `iob_state` oder `action`. Ein Datenpunkt ohne Herkunft lässt sich speichern: Sein Sollwert wird nicht gesendet (`nack`), bestätigt wird er nur über `iot_datapoint_set` mit `ack=true` (6.6), z. B. als Variable. Ein Gerätetausch ändert nur die Herkunft, Regeln und UI bleiben gleich. Eine Herkunft darf nur einem Datenpunkt zugeordnet sein (eindeutiger Schlüssel je Herkunft). Ausnahme Shelly: Ein Kanal kann einen Taster (Eingang `<n>`) und einen Schalter (`switch:<n>`) mit derselben Nummer tragen, z. B. ein Plus 1PM mit Wandschalter im Modus „detached“. Der Schlüssel ist deshalb `device_id` + `channel` + `capability`: Ereignisse gehen an den Datenpunkt mit Fähigkeit `button`, Statuswerte an den anderen.

**Gerätekanal statt Eingabe** (21.12.2026): Im Formular wählt man den Shelly-Kanal aus `iot_device_channel` (`device_channel_id`), statt Gerät und Kanalnummer einzutippen. Die Liste zeigt die Kanäle nach Gerät gruppiert, z. B. „Flur EG II“ → „Kanal 2 · Stufenbeleuchtung Treppenhaus (unten)“ (Auswahl-Ansicht 10045, restapi ab der `SELECTVIEW`-Auswahlliste). Das Plugin `iot_datapoint_channel` (vor `insert`/`update`) kopiert `device_id` und `channel` des Kanals in den Datenpunkt. Die Herkunft bleibt damit `device_id` + `channel` + `capability`: Shelly-Plugin, Senden und eindeutiger Schlüssel ändern sich nicht. `device_id` und `channel` sind im Formular nur noch lesbar.

**Dropdown mit Suche** (23.12.2026): Alle Auswahlfelder mit Verweis auf eine andere Tabelle verwenden in der ganzen Lösung Steuerelement 21 der restapi (`SELECTSEARCH`). Kennt die restapi es noch nicht, legt `install.sql` das normale Dropdown (2) an. Nach dem Update der restapi die Lösung dann noch einmal installieren.

- Ein Kanal kann einen Taster und einen Schalter tragen (Ausnahme oben): beide Datenpunkte zeigen auf dieselbe Zeile, die Fähigkeit unterscheidet sie.
- Ändern sich `device_id` oder `channel` eines Kanals (Gerätetausch), zieht `iot_device_channel_after_update` alle verknüpften Datenpunkte nach. Ein neuer Name des Kanals ändert nichts.
- Ein unbekannter Kanal wird abgelehnt, ein leeres `device_channel_id` ändert nichts. Löschen eines verknüpften Kanals verhindert der Fremdschlüssel.
- `iot_device_channel` bleibt unverändert (2). Schaltkanäle legt `iot_plugin_shelly_notify_status` an, Eingänge (z. B. der Plus i4) legt man von Hand an.

**Werte:** Text in einer festen Schreibweise je Fähigkeit:

| `capability` | Werte |
|---|---|
| `switch` | `on`, `off` |
| `sensor` | Zahl mit Punkt als Dezimaltrennzeichen, ohne überflüssige Nachkommastellen, z. B. `58.4`, `1` (nicht `1.0000`); Ja/Nein-Sensoren wie Bewegung und Rauch als `1`/`0` |
| `contact` | `open`, `closed` |
| `button` | kein Dauerwert, `actual_value` bleibt leer; Ereignis in `last_event` |

**Bewegungsmelder** (vorläufig, 19.12.2026): als `sensor` über `iot_sensor` mit den Werten `1`/`0`, Regeln lösen auf `trigger_value` `1` aus. Eine eigene Fähigkeit `motion` (`on`/`off`) kommt erst, wenn die Anzeige im Portal es braucht.

**Vorgesehen, nicht umgesetzt** (entschieden 19.12.2026): weitere Fähigkeiten für Govee und Rollläden. Das Datenmodell trägt sie schon, `target_value` und `actual_value` sind Text:

| `capability` | Werte | später nötig |
|---|---|---|
| `dimmer` | `0` bis `100` (Helligkeit in Prozent), `0` = aus | `send` je Hersteller, `action_value` mit Zahl |
| `color` | `#RRGGBB`, dazu Helligkeit wie `dimmer` | ein Datenpunkt je Eigenschaft oder ein zusammengesetzter Wert, Entscheidung bei der Umsetzung |
| `cover` | `0` bis `100` (Position, `0` = zu), dazu `stop` als Befehl | `send` mit `Cover.GoToPosition`/`Cover.Stop`, Istwert aus `cover:<n>` |

Sie stehen in `iot_datapoint_capability` mit `is_enabled=0` (4.3). In dieser Stufe lehnt `iot_rule_validate` sie als `action_datapoint` ab, und `send` kennt nur `switch`.

**Schreibrechte:** `target_value` schreibt die restapi (Regeln, UI, MCP mit `update_record` oder `smarthome_set_datapoint`). `actual_value`, `actual_on` und `last_event` schreiben nur die Plugins aus 6.1 und `iot_datapoint_set` mit `ack=true` (6.6), `ack_state` und `ack_on` nur die Plugins aus 6.2 und 6.4. Im Formular sind sie `disabled`.

Beispiele:

| id | name | capability | Herkunft | target_value | actual_value | ack_state | last_event |
|---|---|---|---|---|---|---|---|
| 1 | Taster Flur | `button` | `shellyplusi4-…`, Eingang `0` | | | | `single_push` |
| 2 | Licht Flur | `switch` | `shellyplus1pm-…`, Kanal `0` | `on` | `on` | `ack` | |
| 3 | Bewegung Flur | `sensor` | `iot_sensor` `shellyblumotion-…` | | `1` | | |
| 4 | Licht Treppe | `switch` | `shellyplus2pm-…`, Kanal `1` | `on` | `off` | `pending` | |
| 5 | Licht Wohnzimmer Govee | `switch` | ioBroker `govee.0.H6159_A1B2.power` | `on` | `off` | `nack` | |

Datenpunkt 4: Befehl gesendet, der Shelly hat noch nicht bestätigt. Datenpunkt 5: Govee hat innerhalb der Wartezeit nicht bestätigt.

### 4.2 Neue Tabelle `iot_rule` (Regeln)

| Feld | Typ | Pflicht | Beschreibung |
|---|---|---|---|
| `id` | int, auto | ja | Primärschlüssel |
| `name` | varchar(100) | ja | z. B. „Taster Flur schaltet Licht“ |
| `is_enabled` | smallint | ja, Default -1 | Regel an/aus |
| `trigger_datapoint_id` | int | ja | → `iot_datapoint`, auf diesen Datenpunkt hört die Regel |
| `trigger_value` | varchar(50) | ja | Wert, zu dem der Istwert wird, bzw. Ereignis bei `button` |
| `action_datapoint_id` | int | ja | → `iot_datapoint`, dieser Datenpunkt wird gesetzt |
| `action_value` | varchar(50) | ohne Verzögerung | `on`, `off` oder `toggle`; darf leer sein, wenn `delayed_action_value` gesetzt ist |
| `delayed_action_value` | varchar(50) | nein | `on` oder `off`, wird nach `delay` Minuten gesetzt (6.8) |
| `delay` | int | mit `delayed_action_value` | Verzögerung in Minuten, 1 bis 525600 (ein Jahr) |
| `condition_datapoint_id` | int | nein | → `iot_datapoint`, Bedingung: die Regel läuft nur, wenn der Istwert dieses Datenpunkts passt |
| `condition_operator` | varchar(2) | nein | `=`, `!=`, `<` oder `>`, leer heißt `=` |
| `condition_value` | varchar(50) | mit Bedingung | Wert, mit dem der Istwert verglichen wird |
| `sorting` | int | ja, Default 100 | Reihenfolge, wenn mehrere Regeln passen |

Beispiele:

| id | name | trigger_datapoint | trigger_value | action_datapoint | action_value |
|---|---|---|---|---|---|
| 1 | Taster Flur schaltet Licht | Taster Flur | `single_push` | Licht Flur | `toggle` |
| 2 | Bewegung macht Licht an | Bewegung Flur | `1` | Licht Flur | `on` |
| 3 | Treppe folgt Flur | Licht Flur | `on` | Licht Treppe | `on` |

Beispiel mit Bedingung: „Bewegung macht Licht an“ mit `condition_datapoint_id` = Helligkeit Flur, `condition_operator` = `<`, `condition_value` = `50` schaltet nur bei Dunkelheit.

Die Bedingung wird nur geprüft, wenn der Auslöser kommt. Ändert sich der Istwert des Bedingungs-Datenpunkts, löst das die Regel nicht aus. Ist dieser Datenpunkt abgeschaltet oder hat er keinen Istwert, ist die Bedingung nicht erfüllt.

Beispiele mit Verzögerung (6.8):

| Zweck | trigger_datapoint | trigger_value | action_datapoint | action_value | delayed_action_value | delay |
|---|---|---|---|---|---|---|
| Treppenlicht: an, nach 5 Minuten aus | Taster Treppe | `single_push` | Licht Treppe | `on` | `off` | 5 |
| Einschaltverzögerung: erst nach 2 Minuten an | Tür Keller | `open` | Licht Keller | leer | `on` | 2 |
| Nach dem Einschalten (UI, App, Taster) nach 30 Minuten aus | Licht Bad | `on` | Licht Bad | leer | `off` | 30 |

Prüfung beim Speichern (`iot_rule_validate`): `action_datapoint` muss die Fähigkeit `switch` haben, `action_value` muss `on`, `off` oder `toggle` sein, `trigger_datapoint` und `action_datapoint` dürfen nicht gleich sein (Ausnahme: leeres `action_value`, also nur verzögert). `delayed_action_value` und `delay` nur zusammen. `trigger_value` muss zur Fähigkeit des `trigger_datapoint` passen (Werte in 4.1):

| Fähigkeit des Auslösers | erlaubtes `trigger_value` |
|---|---|
| `switch` | `on`, `off` |
| `contact` | `open`, `closed` |
| `button` | Ereignis des Shelly-Eingangs: `single_push`, `double_push`, `triple_push`, `long_push`, `btn_down`, `btn_up` |
| `sensor` | Zahl in der festen Schreibweise, also `1` statt `1.0`. Die Engine vergleicht Text, `1.0` würde nie auslösen. Die Fehlermeldung nennt die richtige Schreibweise. |

Bedingung: `condition_datapoint_id` und `condition_value` nur zusammen. Bei `=` und `!=` muss `condition_value` wie `trigger_value` zur Fähigkeit des Bedingungs-Datenpunkts passen (Tabelle oben), ein Taster ist als Bedingung nicht erlaubt, er hat keinen Istwert. `<` und `>` nur bei `sensor` und mit einer Zahl, verglichen wird als Zahl.

Andere Fähigkeiten (vorgesehen, nicht umgesetzt) prüft der Validator noch nicht. Bei einem Update werden fehlende Felder aus dem gespeicherten Datensatz ergänzt, ein neuer Auslöser wird also gegen den gespeicherten `trigger_value` geprüft.

### 4.3 Neue Tabelle `iot_datapoint_capability` (Fähigkeiten)

Stammdaten für `iot_datapoint.capability`, wie `iot_floor`. Damit wird das Feld im Formular eine Auswahlliste, und die Datenbank lehnt unbekannte Werte ab (Fremdschlüssel `iot_datapoint.capability` → `iot_datapoint_capability.id`).

| Feld | Typ | Pflicht | Beschreibung |
|---|---|---|---|
| `id` | varchar(20) | ja | Kürzel, Primärschlüssel, z. B. `switch` |
| `name` | varchar(50) | ja | Bezeichnung, z. B. „Schalter“ |
| `is_enabled` | smallint | ja, Default -1 | `0`: vorgesehen, aber in dieser Stufe ohne Wirkung |

Startwerte (`INSERT IGNORE`):

| `id` | `name` | `is_enabled` |
|---|---|---|
| `switch` | Schalter | -1 |
| `sensor` | Messwert | -1 |
| `contact` | Kontakt | -1 |
| `button` | Taster | -1 |
| `dimmer` | Dimmer | 0 |
| `color` | Farbe | 0 |
| `cover` | Rollladen | 0 |

- **Nicht freigeschaltete Fähigkeit (`is_enabled=0`):** Ein Datenpunkt damit lässt sich anlegen, ist aber ohne Wirkung wie ein Datenpunkt mit `iot_datapoint.is_enabled=0`: kein Istwert, kein Senden, keine Regeln.
- **Später freischalten:** `dimmer`, `color` und `cover` werden mit der Umsetzung (13) auf `is_enabled=-1` gesetzt. Das Datenmodell ändert sich dafür nicht.
- **Werte je Fähigkeit** stehen in 4.1, nicht in der Tabelle: Wie ein Wert aussieht, legt der Code für Senden und Istwert fest.


### 4.4 Bestätigung des Sollwerts (`ack_state`)

`ack_state` zeigt, ob das Gerät den Sollwert übernommen hat. Es gilt nur für Datenpunkte mit Sollwert (`switch`), bei `button` und `sensor` bleibt es leer.

| Wert | Bedeutung | gesetzt von |
|---|---|---|
| `ack` | Gerät hat bestätigt, Soll = Ist | `iot_datapoint_after_update`: Istwert gleich Sollwert, Sollwert an den Istwert angeglichen, oder neuer Sollwert gleich Istwert (nichts zu senden) |
| `pending` | Befehl gesendet, Bestätigung steht aus | `iot_datapoint_after_update` nach dem Senden |
| `nack` | keine Bestätigung | `iot_datapoint_after_update`, wenn das Senden fehlschlägt (z. B. Broker nicht erreichbar); `iot_datapoint_pending_timeout`, wenn `pending` länger als die Wartezeit steht (6.4) |

- **Wartezeit:** Einstellung `iot.datapoint.pending_timeout_sec` (`api_setting`, Vorgabe 30). Die Prüfung läuft einmal pro Minute, ein `nack` erscheint deshalb bis zu etwa eineinhalb Minuten nach dem Senden.
- **Späte Bestätigung:** Kommt der Istwert nach einem `nack` doch noch, wird `ack_state` wieder `ack`.
- **Nur Anzeige:** Bei `nack` wird nicht neu gesendet, kein Alarm ausgelöst und keine Regel gestartet (13).
- **`ack_on`** wird bei jedem Schreiben von `ack_state` auf die aktuelle Zeit gesetzt.
- **Schnelle Antwort:** `ack_state` wird immer geschrieben, auch wenn der gelesene Datensatz schon den Wert hat. Antwortet der Shelly in derselben Sekunde, wartet der `msgservice` auf die Sperre des UI-Requests und sieht danach noch den Stand vor `pending`. Ein übersprungenes Schreiben ließ den Datenpunkt sonst auf `pending` und dann `nack` stehen.

## 5. Mechanik: Soll und Ist

### 5.1 Grundsatz

| Feld | Wer schreibt | Folge |
|---|---|---|
| Sollwert | nur die restapi | das Plugin am Sollwert schickt den Befehl ans Gerät |
| Istwert | nur das Gerät (über Plugins), oder `iot_datapoint_set` mit `ack=true` als Rückmeldung, z. B. von einem eigenen Plugin (6.6) | Sollwert wird angeglichen, Regeln werden geprüft |

**Ein Schaltbefehl wird nur gesendet, wenn sich der Sollwert ändert und vom Istwert abweicht.** Nichts anderes sendet etwas.

### 5.2 Festlegungen

1. **Gesendet wird nur bei Soll ≠ Ist.** Das Plugin am Sollwert schickt den Befehl nur, wenn der neue Sollwert vom aktuellen Istwert abweicht.
2. **Angleichen nach jeder Rückmeldung.** Ändert sich der Istwert, setzt das Plugin am Istwert den Sollwert auf denselben Wert, falls er abweicht. Weil danach Soll = Ist gilt, wird dabei nichts gesendet. So gleicht sich auch ein Schalten aus der Shelly-App oder ioBroker aus.
3. **`toggle` rechnet vom Istwert aus.** Die Regel schreibt `Soll = on`, wenn der Istwert `off` ist, sonst `off`.
4. **Soll ≠ Ist über längere Zeit heißt: Befehl nicht angekommen.** Das Gerät ist z. B. offline. Sichtbar als `ack_state = nack` (4.4), ein Alarm ist ein Folgethema.
5. **Regeln prüfen nur bei echter Änderung.** Die Engine läuft, wenn sich der Istwert ändert, nicht bei jeder Statusmeldung mit gleichem Wert. Ausnahme `button`: Jedes Ereignis löst aus, auch zweimal dasselbe.

### 5.3 Ablauf: Taster → Licht

Beim Taster läuft die Regel-Engine **sofort**. Der Tastendruck ist selbst die Rückmeldung eines Geräts, also das Gegenstück zum Istwert. Einen Sollwert hat ein Taster nicht, man kann ihn nicht schalten.

Beispiel: „Taster Flur“ wird gedrückt, „Licht Flur“ ist aus.

1. Der Shelly des Tasters schaltet nichts (Modus „detached“, 3.2). Er meldet nur das Ereignis `single_push` über MQTT.
2. Das Taster-Plugin schreibt `last_event = single_push` und `actual_on` an Datenpunkt 1 („Taster Flur“).
3. Das Plugin am Istwert ruft die Regel-Engine: Datenpunkt 1, Ereignis `single_push`.
4. Die Engine findet Regel 1 (`toggle` auf Licht Flur). Istwert Licht Flur ist `off`, also schreibt sie Sollwert `on`.
5. Ab hier ist es derselbe Weg wie beim Schalten über die UI (5.4): Das Plugin am Sollwert sieht Soll `on` ≠ Ist `off` und schickt `Switch.Set` an den Licht-Shelly.
6. Der Licht-Shelly schaltet und meldet `on`. Istwert von Licht Flur wird `on`.
7. Angleichen: Sollwert ist schon `on`, es passiert nichts.
8. Die Engine läuft für Licht Flur (`off` → `on`) und findet Regel 3: Sollwert Licht Treppe `on`, weiter wie ab Schritt 5.

**Zweimal drücken:** Die Engine läuft auch zweimal, obwohl das Ereignis beide Male `single_push` heißt. Bei Tastern zählt jedes Ereignis, nicht nur eine Änderung (5.2, 5). Der zweite Druck schaltet das Licht über `toggle` wieder aus.

### 5.4 Ablauf: Schalten über die UI

Beispiel: In der UI wird der Sollwert von „Licht Flur“ auf `on` gesetzt, die Lampe ist aus.

1. Die UI schreibt den Sollwert `on`. Das Plugin am Sollwert sieht Soll `on` ≠ Ist `off` und schickt den Befehl an den Shelly. **Die Regel-Engine läuft nicht**, der Sollwert löst nie Regeln aus.
2. Der Shelly schaltet und meldet `on`. Istwert von Licht Flur wird `on`.
3. Angleichen: Sollwert ist schon `on`, es passiert nichts.
4. Jetzt läuft die Regel-Engine für Licht Flur (`off` → `on`) und prüft nur Regeln mit Auslöser „Licht Flur“, z. B. Regel 3.

Ist die Lampe schon an, wird nichts gesendet und keine Regel ausgelöst. Antwortet die Lampe nicht, laufen auch keine Regeln, und der Sollwert zeigt, dass der Befehl nicht angekommen ist (5.2, 4).

**Taster und UI im Vergleich:**

| | Was passiert zuerst | Regel-Engine |
|---|---|---|
| UI | Sollwert der Lampe wird geschrieben | erst nach der Rückmeldung der Lampe |
| Taster | Ereignis des Tasters kommt an | sofort für den Taster, danach noch einmal nach der Rückmeldung der Lampe |

### 5.5 Ablauf: Schalten in der Shelly-App

1. Der Shelly schaltet durch die App und meldet `on`. Istwert von Licht Flur wird `on`.
2. Angleichen: Sollwert wird `on`. Soll = Ist, also wird nichts gesendet.
3. Die Engine läuft für Licht Flur (`off` → `on`), genau wie in 5.4 Schritt 4.

### 5.6 Bekannte Grenzen

- **Alte Statusmeldung zwischen Befehl und Schalten:** Kommt eine ältere Meldung an, nachdem der Befehl gesendet, aber bevor das Gerät geschaltet hat, setzt das Angleichen den Sollwert kurz zurück. Der Befehl ist trotzdem unterwegs, die nächste Meldung stellt beides richtig.
- **Rollback nach dem Senden:** Wird die Transaktion nach dem Senden zurückgerollt, ist der Befehl schon beim Gerät. Die Rückmeldung gleicht den Sollwert wieder an.
- **Regeln im Kreis** („A an → B an“ und „B an → A an“) enden von selbst, weil der zweite Befehl keine Änderung mehr erzeugt. Regeln, die einen Datenpunkt hin und her schalten („A an → B aus“ und „B aus → A aus …“ mit `toggle`), können pendeln. In dieser Stufe gibt es dagegen keinen Schutz außer dem Log, siehe 13.
- **Mehrere Lampen mit `toggle`:** Mehrere Regeln mit demselben Auslöser sind erlaubt und laufen alle, in der Reihenfolge von `sorting` (6.3). `toggle` rechnet aber je Lampe von ihrem eigenen Istwert aus. Stehen die Lampen unterschiedlich, z. B. weil eine vorher in der App eingeschaltet wurde, schalten sie gegeneinander: die ausgeschalteten gehen an, die eingeschaltete geht aus. Zwei Auswege in dieser Stufe:
  - **Getrennte Ereignisse statt `toggle`:** `single_push` → alle `on`, `long_push` oder `double_push` → alle `off`. Das ist immer eindeutig.
  - **Eine Lampe führt, die anderen folgen:** Nur die erste Lampe bekommt `toggle`, die anderen hängen an Regeln wie „Licht Flur wird `on` → Licht Treppe `on`“ und „Licht Flur wird `off` → Licht Treppe `off`“.

  Beispiel für drei Lampen am selben Taster:

  | id | trigger_datapoint | trigger_value | action_datapoint | action_value | sorting |
  |---|---|---|---|---|---|
  | 1 | Taster Flur | `single_push` | Licht Flur | `toggle` | 10 |
  | 4 | Taster Flur | `single_push` | Licht Treppe | `toggle` | 20 |
  | 5 | Taster Flur | `single_push` | Licht Diele | `toggle` | 30 |

## 6. Plugins

Alle Plugins haben die Form mit vier Argumenten (`execute(context, plugin_context, params, api)`), greifen nur über `api.db` auf Daten zu und schreiben Datenpunkte über `api.db`, damit die Tabellen-Plugins an `iot_datapoint` laufen.

### 6.1 Istwert schreiben

Die Herkunft bestimmt, wer den Istwert schreibt. Alle nutzen dafür das neue Hilfsmodul `iot_lib_datapoint` (ohne `execute()`):

- `set_actual(api, herkunft, value)`: sucht den Datenpunkt zur Herkunft, schreibt `actual_value` und `actual_on`, nur wenn sich der Wert ändert. Kein Datenpunkt zur Herkunft: nichts tun. Zahlen schreibt es ohne überflüssige Nachkommastellen (`iot_sensor.last_value` ist `decimal(15,4)`, aus `1` würde sonst `1.0000`), damit `trigger_value` `1` passt.
- `set_event(api, herkunft, event)`: schreibt `last_event` und `actual_on`, immer. Mit `packet_id` (BTHome) nur, wenn das Paket keine Wiederholung ist.

| Herkunft | Wer ruft | Änderung |
|---|---|---|
| Shelly-Kanal und Shelly-Taster | neu: `iot_datapoint_shelly` (`iot_shelly_events` / `mqtt_message` / `after`), läuft neben `iot_plugin_shelly_notify_status`, das unverändert bleibt | `NotifyStatus` und `NotifyFullStatus`: für jedes `switch:<n>` mit `output` `set_actual(src, n, on/off)`. Fehlt `output` (Teilmeldung, z. B. nur Leistung), nichts tun. `NotifyEvent`: für jedes Ereignis mit `component` = `input:<n>` `set_event(src, n, event)` |
| Messwert | `iot_setlast_value` (`iot_sensor_data` / `insert` / `before`, bleibt) | ruft nach dem Setzen von `iot_sensor.last_value` zusätzlich `set_actual(sensor_id, wert)`. Hat der Datenpunkt die Fähigkeit `contact`, wird aus `1` `open` und aus `0` `closed` |
| X-Sense | neu: `iot_plugin_xsense_sensor` (`iot_xsense` / `mqtt_message` / `after`) | schreibt keinen Datenpunkt selbst: `…/state` wird ein Messwert in `iot_sensor_data`, der Weg in den Datenpunkt läuft über `iot_setlast_value` (Zeile Messwert). `…/config` legt Sensor und Datenpunkt an, falls sie fehlen (6.1.1) |
| BTHome (Shelly BLU) | neu: `iot_plugin_shelly_bthome` (`iot_shelly_bthome` / `mqtt_message` / `after`) | schreibt keinen Datenpunkt selbst: jeder Wert wird ein Messwert in `iot_sensor_data`, weiter wie Zeile Messwert (6.1.2) |
| ioBroker | neu: `iot_datapoint_iob` (`iot_iob` / `mqtt_message` / `after`) | leitet aus dem Topic die State-ID ab, liest die Payload als JSON (3.3), übergeht sie bei `ack` ≠ `true` oder ohne `val`, rechnet `val` um (`true`/`false` → `on`/`off`, Zahlen unverändert) und ruft `set_actual(iob_state, wert)` |

`src` ist die Kennung des Shellys in der Meldung und entspricht `iot_device.id`.

Neue Einträge in `api_mqtt_message_bus` (`install.sql`, `broker_id=smarthome`):

| id | Topic | Regex | Alias |
|---|---|---|---|
| offen | `iob/#` | `^iob/.+$` ohne `/set` am Ende | `iot_iob/` |
| 100000006 | `homeassistant/binary_sensor/#` | `^homeassistant/binary_sensor/SBS50[^/]*/[^/]+/(state\|config)$` | `iot_xsense/` |
| 100000007 | `+/events/ble` | `^[^/]+/events/ble$` | `iot_shelly_bthome/` |

Die Regex für X-Sense lässt nur Topics der Basis durch. Ein anderes Gerät mit Home-Assistant-MQTT am selben Broker landet nicht im X-Sense-Plugin.

#### 6.1.1 X-Sense: Messwerte und automatisches Anlegen

Die Werte der Rauchmelder laufen über den vorhandenen Weg für Messwerte:

```
…/state → iot_plugin_xsense_sensor → iot_sensor_data (insert)
        → iot_sensor_routing → iot_setlast_value (iot_sensor.last_value, set_actual)
        → iot_datapoint (Herkunft sensor_id) → Regeln
```

**Messwert** (`…/state`): `iot_plugin_xsense_sensor` liest `status` aus dem JSON und fügt in `iot_sensor_data` ein:

| Feld | Wert |
|---|---|
| `sensor_id` | `unique_id` des Sensors, z. B. `SBS5015A9F441_00000008_smokealarm` (aus dem Topic, letzter Teil vor `/state`) |
| `sensor_namespace` | `xsense` |
| `sensor_value` | `1` für `Detected`, `Fault`, `Low`, `EOL`, `Online`; `0` für `Cleared`, `Normal`, `Offline` |

Ein unbekannter Wert wird protokolliert und übergangen. Fehlt der Sensor in `iot_sensor`, legt das Plugin ihn vor dem Einfügen an (mit der ID als Beschreibung). Sonst würde `iot_sensor_routing` eine Routing-Zeile ohne internen Sensor anlegen und alle folgenden Werte abweisen, falls die `…/state`-Nachricht einmal vor der `…/config`-Nachricht ankommt.

**Automatisch anlegen** (`…/config`): Fehlen sie, legt das Plugin an:

| Tabelle | Felder |
|---|---|
| `iot_sensor` | `id` und `alias` = `unique_id`, `description` = `device.name` und `name`, z. B. „Smoke Alarm(SBS5015A9F441_00000008) Smoke Status“, `unit` = `status`, `store_max_interval_sec` = `3600`, `watchdog_warning_sec` = `7200`, `notify` = `-1` |
| `iot_datapoint` | `name` wie `description`, `capability` = `sensor`, `sensor_id` = `unique_id`, `is_enabled` = -1 |

- Weil der Sensor existiert, bevor der erste Messwert kommt, leitet `iot_sensor_routing` ihn direkt weiter. Es legt die Routing-Zeile selbst an, freischalten von Hand ist nicht nötig.
- Neue Rauchmelder und neue Sensoren eines Melders erscheinen so von selbst, sobald die Basis sie meldet.
- Das automatische Anlegen gilt nur für X-Sense. Alle anderen Quellen (z. B. BLE-Sensoren über `iot_plugin_shelly_ble_sensor`) bleiben wie bisher: Ein unbekannter Sensor bekommt eine Routing-Zeile ohne interne ID und sein Messwert wird nicht gespeichert (`iot_sensor_routing` verwirft das `insert`, ebenso bei Status `Disabled`), bis man `iot_sensor` und `internal_sensor_id` von Hand einträgt.
- Vorhandene Zeilen werden nie geändert. Name, Beschreibung und Raum pflegt man im UI, ein Umbenennen bleibt erhalten. Einzige Ausnahme: Hat eine `…/state`-Meldung den Sensor vor der Konfiguration angelegt (Beschreibung = ID), ersetzt die Konfiguration diese Platzhalter-Beschreibung.
- Der neue Datenpunkt übernimmt den letzten Wert des Sensors als Istwert, falls es schon einen gibt.
- **Historie gedrosselt** (entschieden 20.12.2026): Neue Sensoren speichern höchstens einen Wert pro Stunde in `iot_sensor_data` (`store_max_interval_sec` = 3600, `iot_sensor_throttle`). `last_value`, der Istwert des Datenpunkts und die Regeln folgen trotzdem jeder Meldung sofort, weil `iot_setlast_value` vor der Drosselung läuft. Das gilt auch für den Sensor, den eine `…/state`-Meldung vor der Konfiguration anlegt.
- **Watchdog** (entschieden 20.12.2026): Neue Sensoren bekommen `watchdog_warning_sec` = 7200 und `notify` = an. Der Agent `watchdog` aus dem IoT-Dashboard warnt, wenn ein Sensor 2 Stunden lang keine Meldung geschickt hat (`last_value_on`, das jede Meldung setzt, auch wenn die Historie gedrosselt ist). Das setzt voraus, dass die Basis ihre Zustände öfter als alle 2 Stunden erneut sendet.
- **Grenzwerte** (22.12.2026): `min_value` = `max_value` = Normalwert, also `1` bei `…_online` und `0` bei allen anderen. Der aktuelle Status im IoT-Dashboard warnt dann nur bei einer Abweichung: Melder offline, Rauch, Störung, Batterie oder Lebensende. Vorhandene Sensoren ändert das Plugin nicht.
- Ist der Name schon an einen anderen Datenpunkt vergeben, bekommt der neue Datenpunkt die ID des Sensors in eckigen Klammern angehängt.
- Die Konfiguration ist retained und kommt bei jedem Start von `msgservice` erneut. Weil nur Fehlendes angelegt wird, entstehen keine doppelten Zeilen.
- Einen Datenpunkt, den man nicht braucht, setzt man auf `is_enabled=0`, man löscht ihn nicht. Gelöscht würde er beim nächsten Start neu angelegt.
- Regeln lösen auf `trigger_value` `1` aus, z. B. „Rauch Flur = `1` → Licht Flur `on`“.

#### 6.1.2 BTHome: Shelly-BLU-Geräte (Thermometer, Fensterkontakt, Bewegungsmelder, Wall Switch)

BLU-Geräte senden per Bluetooth im Format [BTHome v2](https://bthome.io/format/). Ein Shelly in Reichweite empfängt sie mit dem BLE-Script des ioBroker-Shelly-Adapters und schickt die Rohdaten an den internen Mosquitto. ioBroker selbst ist dafür nicht nötig:

```
<Präfix des Shellys>/events/ble
{"scriptVersion": "1.2", "src": "<Präfix>", "srcBle": {"type": "SBDW-002C", "mac": "…", "rssi": -60}, "payload": "<Hex>"}

→ iot_plugin_shelly_bthome (dekodiert mit iot_lib_bthome) → iot_sensor_data (insert)
→ iot_sensor_routing → iot_setlast_value → iot_datapoint → Regeln
```

Jeder Wert bekommt die externe Sensor-ID `<mac>.<Endung>` (MAC klein geschrieben):

| Endung | Wert |
|---|---|
| `temp`, `hum` | Temperatur in °C, Feuchte in %, gleiche IDs wie bei `iot_plugin_shelly_ble_sensor`, vorhandene Routings gelten weiter |
| `battery` | Batterie in % |
| `lux`, `pressure` | Helligkeit in lx, Luftdruck in hPa |
| `window`, `door`, `opening` | `1` = offen, `0` = geschlossen |
| `motion` | `1` = Bewegung, `0` = keine |

**Neues Gerät mit Messwerten einrichten:**

1. Gerät einmal auslösen. In `iot_sensor_routing` erscheint je Wert eine Zeile mit Status `New`, die Beschreibung nennt Gerätetyp und Shelly.
2. `iot_sensor` anlegen und in der Routing-Zeile als `internal_sensor_id` eintragen, Status `Active`. Werte, die man nicht braucht, bleiben auf `New`.
3. Bei Bedarf einen Datenpunkt mit Herkunft `sensor_id` anlegen: Fensterkontakt mit Fähigkeit `contact` (`open`/`closed`), Bewegungsmelder und Messwerte mit `sensor` (Bewegung: `trigger_value` `1`).

**Taster (z. B. BLU Wall Switch 4) einrichten:** Ein Taster hat keinen Messwert. Sein Ereignis geht direkt an den Datenpunkt, wie bei einem verdrahteten Shelly-Eingang.

1. `iot_device` anlegen: `id` = MAC klein geschrieben mit Doppelpunkten. Sie steht nach dem ersten Druck in `iot_sensor_routing` (`<mac>.battery`). `notify` ausschalten, ein Taster meldet sich nur beim Drücken.
2. Je Taste einen `iot_device_channel` anlegen: `channel` = `0` bis `3`, in der Reihenfolge der Tasten im Paket.
3. Je Taste einen Datenpunkt mit Fähigkeit `button` und diesem Gerätekanal anlegen und in Regeln verwenden.

| BTHome | `last_event` |
|---|---|
| `0x01` | `single_push` |
| `0x02` | `double_push` |
| `0x03` | `triple_push` |
| `0x04` | `long_push` |
| `0x00`, Halten (`0x80`, ältere Firmware `0xFE`) | übergangen, nach dem Loslassen kommt `long_push` |

Wiederholungen eines Tastendrucks erkennt `set_event` an der Paket-ID: Dasselbe oder ein älteres Paket innerhalb von 60 Sekunden löst nicht noch einmal aus. Zweimal hintereinander drücken sind zwei Pakete und löst zweimal aus.

- Werte ohne zugeordneten Sensor übergeht das Plugin still. Anders als beim direkten Einfügen in `iot_sensor_data` entsteht nicht bei jeder Meldung ein Eintrag in `iot_log`.
- **Wiederholungen:** Ein BLU-Gerät sendet jedes Paket mehrfach, und mehrere Shellys können es empfangen. Derselbe Wert innerhalb von 20 Sekunden (`REPEAT_SEC`) wird verworfen, ein geänderter Wert läuft immer sofort durch.
- Verschlüsselte Geräte werden übergangen. Drehwinkel und weitere BTHome-Objekte werden überlesen, aber nicht ausgewertet.
- Während der Umstellung sollte ioBroker dieselben Sensoren nicht weiter an die restapi liefern, sonst kommt jeder Wert doppelt.

### 6.2 Plugins an `iot_datapoint`

Ein Plugin genügt: `iot_datapoint_after_update` (`iot_datapoint` / `update` / `after`). Den alten Wert liefert der Core in `params['data'][<feld>]['old_value']`, wenn das Update genau einen Datenpunkt ändert (restapi ab 378da0a, auch ohne Audit-Log).

| Feld im Update | macht |
|---|---|
| `actual_value` | Ist `old_value` ≠ `value`: Sollwert angleichen (5.2, 2) und `ack_state = ack`, dann Aktion `iot_rule_execute` mit `old` und `new` |
| `last_event` | immer Aktion `iot_rule_execute` mit `event` |
| `target_value` | Schreibt das Update keinen Plan mit (`delayed_target_value`, `delayed_target_on`), wird ein vorhandener Plan gelöscht (6.8). Datenpunkt lesen. Sollwert ≠ Istwert: `iot_lib_datapoint.send(api, datenpunkt, wert)`, danach `ack_state = pending`, bei einem Fehler beim Senden `nack`. Sollwert = Istwert: `ack_state = ack` |

- **Sollwert:** Verglichen wird mit dem gespeicherten Istwert, nicht mit dem alten Sollwert. Das braucht kein `old_value` und klappt deshalb auch, wenn ein Update mehrere Datenpunkte ändert (dann je Datenpunkt aus `affected_record_ids`).
- **`ack_state` schreiben:** Das Plugin schreibt `ack_state` und `ack_on` ohne `target_value`, `actual_value` und `last_event`. Dieses Update löst deshalb nichts weiter aus.
- **Istwert:** Den schreibt nur `set_actual`, immer für einen Datenpunkt. Ändert ein Update trotzdem mehrere Datenpunkte, ist `old_value` `None`, und das Plugin löst keine Regel aus.
- **`pending` vor dem Senden:** Das Plugin schreibt `pending` vor `send`, nicht danach. Bestätigt eine Aktion noch während `send` (`iot_datapoint_set` mit `ack=true`), bliebe sonst ein später geschriebenes `pending` stehen. Schlägt `send` fehl, folgt `nack`.

`iot_datapoint_after_update` hat `raise_exception: False`: Ein Fehler in einer Regel oder beim Senden wird protokolliert, der Istwert bleibt geschrieben.

`iot_lib_datapoint.send` je Herkunft:

| Herkunft | MQTT |
|---|---|
| Shelly-Kanal | `<device_id>/rpc`: `{"id": …, "src": "iot_restapi/shelly/status", "method": "Switch.Set", "params": {"id": <channel>, "on": true/false}}` (wie `iot_action_shelly_mqtt`) |
| ioBroker | `iob/<state-pfad>/set`: `true`/`false` |
| Messwert | nichts, ein Sensor wird nicht geschaltet |
| Aktion | kein MQTT: `api.action.call(<action>, {"datapoint_id": …, "value": "on"/"off"})`. Das eigene Plugin schaltet das Gerät und meldet die Rückmeldung mit `api.action.call('iot_datapoint_set', {"datapoint_id": …, "value": …, "ack": true})` (6.6). Sofort oder später, ohne Rückmeldung wird es nach der Wartezeit `nack` wie bei einem Shelly. Nur Aktionen mit Präfix `iot_send_`, geprüft beim Speichern und vor dem Aufruf. Fehler der Aktion oder nicht registrierte Aktion: `nack`, Fehler ins Log (entschieden 22.12.2026) |
| keine | nichts, `nack` wie heute. Bestätigt wird nur über `iot_datapoint_set` mit `ack=true` |

### 6.3 Aktion `iot_rule_execute` (Regel-Engine)

`api_event_handler`: `publisher=iot_rule_execute`, `event=execute`, `type=before`, synchron (`run_async=0`). Läuft damit im `msgservice` direkt nach der Meldung des Geräts.

`input`: `{"datapoint_id": 2, "old": "off", "new": "on"}` bzw. bei Tastern `{"datapoint_id": 1, "event": "single_push"}`.

1. Aktive Regeln mit `trigger_datapoint_id = datapoint_id` lesen, sortiert nach `sorting`.
2. Regel passt, wenn `trigger_value` = `new` bzw. = `event`.
3. Hat die Regel eine Bedingung, den Istwert des `condition_datapoint` prüfen (4.2), sonst die Regel überspringen.
4. Für jede passende Regel den Sollwert des `action_datapoint` schreiben (`toggle` vom Istwert aus, 5.2, 3), mit `delay` dazu den Plan im selben Update. Ist `action_value` leer, nur den Plan schreiben (6.8).
5. `output`: `{"rules": [<id>, …]}` der ausgeführten Regeln.

Die Engine schreibt nur Sollwerte. Gesendet wird über das Plugin am Sollwert (6.2).

### 6.4 Zeitprüfung `iot_datapoint_pending_timeout`

`api_event_handler`: `publisher=$timer_every_minute`, `event=execute`, `type=after`, synchron (wie `iot_plugin_sensor_watchdog`).

1. Datenpunkte mit `ack_state = pending` und `ack_on` älter als `iot.datapoint.pending_timeout_sec` lesen.
2. Für jeden `ack_state = nack` und `ack_on` setzen.

Nicht neu senden, keine Regel, kein Alarm (4.4).

### 6.5 Status an ein Dashboard `iot_datapoint_publish_state`

Ein externes Dashboard zeigt Sollwert, Istwert und `ack_state` jedes Datenpunkts sofort an und schaltet über die REST-API. Die Logik bleibt in IoTSensorNet, das Dashboard zeigt an und schickt Sollwerte.

**Zustand**, mit `retain`, ein Topic je Datenpunkt, aufgebaut wie die Pushes von `iot_sensor_data` (`api_mqtt_endpoint`, Handler 10000015):

```
restapi/<instance>/solution/iot/event/iot_datapoint/state/<id>
```

```json
{"id": 63, "name": "Strahler Hof", "capability": "switch", "room": "Garten",
 "target_value": "off", "actual_value": "off", "actual_on": "2026-12-21T22:22:20",
 "ack_state": "ack", "ack_on": "2026-12-21T22:23:00", "is_enabled": true,
 "delayed_target_value": null, "delayed_target_on": null}
```

- Immer der vollständige Zustand, nicht nur die geänderten Felder. Durch `retain` hat ein Dashboard beim Verbinden sofort alle Zustände (`…/iot_datapoint/state/+`), ein erneutes Senden aller Zustände ist nicht vorgesehen.
- Gesendet wird, wenn sich `name`, `room_id`, `target_value`, `actual_value`, `ack_state`, `is_enabled`, `delayed_target_value` oder `delayed_target_on` ändert, auch beim `nack` aus `iot_datapoint_pending_timeout` (6.4), das mehrere Datensätze auf einmal ändert.
- Gelöschter Datenpunkt: leere Nachricht mit `retain`, das Topic verschwindet.

**Ereignisse von Tastern**, ohne `retain`, damit ein Dashboard nach dem Verbinden kein altes Ereignis als neu sieht. `last_event` steht deshalb nicht im Zustand:

```
restapi/<instance>/solution/iot/event/iot_datapoint/event/<id>
{"id": 1, "name": "Taster 1 Büro", "event": "single_push", "on": "2026-12-21T22:30:01"}
```

**Umsetzung:**

- Eigenes Plugin statt `api_mqtt_endpoint`: dieses sendet nur die geänderten Felder, und bei einem Update mehrerer Datensätze fehlt die ID.
- `after` an `iot_datapoint` `insert`, `update` und `delete`, für jeden betroffenen Datensatz, liest ihn neu.
- `<instance>` aus `api.instance_id`. Broker: Profil `default`, wie die übrigen Pushes von IoTSensorNet, nicht `smarthome` (entschieden 22.12.2026).
- Fehler beim Senden nur im Log, Schalten und `ack_state` laufen weiter (`raise_exception: False`).

**Schalten:** `PUT /api/v1.0/data/iot_datapoint/<id>` mit `{"target_value": "on"}` bzw. `"off"`, oder die Aktion `iot_datapoint_set` (6.6), als Benutzer `IoTSrv`. Seine Gruppe (10000) darf die Smarthome-Tabellen lesen und `iot_datapoint` ändern (`install.sql`, auch für bestehende Installationen). Danach der bekannte Ablauf (5.4): senden, `pending`, `ack` oder `nack`, jeder Schritt kommt über das Zustands-Topic zurück. `toggle` entscheidet das Dashboard anhand des angezeigten Istwerts. Schaltbefehle über MQTT sind nicht vorgesehen, dort gibt es keine Benutzerrechte.

**Nicht Teil davon:** eigener WebSocket- oder SSE-Endpunkt in der restapi, Verläufe von Messwerten (dafür gibt es die REST-API von `iot_sensor_data`). Der Broker braucht für ein Dashboard im Browser einen WebSocket-Listener und einen Benutzer, der die Topics nur lesen darf. Das richtet der Betreiber ein.

### 6.6 MCP-Tool `smarthome_set_datapoint`

Mit `update_record` kann ein Modell `target_value` zwar ändern, erkennt aber nicht, dass damit ein Gerät geschaltet wird. Ein eigenes Tool beschreibt genau das und kann nur das.

**Eingabe** (`input_schema`):

| Parameter | Typ | Pflicht | Bedeutung |
|---|---|---|---|
| `datapoint_id` | integer | ja | Datenpunkt mit der Fähigkeit `switch` |
| `value` | `on`, `off`, `toggle` | ohne Plan | `toggle` wird aus dem Istwert berechnet wie bei Regeln (5.2, 3) |
| `ack` | boolean | nein, Vorgabe `false` | siehe unten |
| `delayed_target_value` | `on`, `off` | nein | wird nach `delay` Minuten gesetzt (6.8), nur zusammen mit `delay` |
| `delay` | integer | nein | Verzögerung in Minuten |

**Verzögert schalten:** `{"datapoint_id": 63, "value": "on", "delayed_target_value": "off", "delay": 10}` schaltet sofort ein und nach 10 Minuten aus. Ohne `value` wird nur der Plan geschrieben, gesendet wird erst zum Zeitpunkt. `ack=true` braucht ein `value`. Ein Aufruf mit `value` ohne `delay` löscht einen vorhandenen Plan.

**`ack=false`: schalten.** Setzt den Sollwert. Danach der bekannte Ablauf (5.4): Befehl an das Gerät, `pending`, `ack` oder `nack`, Regeln mit der Rückmeldung. Das Tool wartet nicht auf die Bestätigung (entschieden 22.12.2026) und antwortet meist mit `pending`.

**`ack=true`: Rückmeldung.** Sollwert und Istwert werden in einem Update auf `value` gesetzt, `ack_state` auf `ack`. Es wird nichts gesendet (Soll = Ist), es gibt kein `pending`. Sonst läuft alles wie bei einer echten Rückmeldung: Ändert sich der Istwert, startet `iot_rule_execute`, Bedingungen anderer Regeln sehen ihn sofort, der Status-Push (6.5) sendet ihn. Gleicher Istwert: keine Regel, ein offenes `pending` oder `nack` wird aber `ack`. `toggle` geht auch hier, berechnet aus dem Istwert. Wofür:

- **Eigenes Plugin** (Herkunft `action`, 6.2): meldet so die Rückmeldung seines Geräts, `pending` wird `ack`.
- **Variable:** ein Datenpunkt ohne Herkunft, gesetzt immer mit `ack=true`, z. B. „Automatik Garten“ als Bedingung von Regeln (`condition_datapoint_id`, Wert `on`). Ohne Herkunft ist ein Datenpunkt nicht von selbst eine Variable: `ack=false`, UI und Regeln ergeben `nack`.
- **Korrektur:** der Nutzer sagt, das Gerät steht schon so.

**Ausgabe** (`output_schema`):

```json
{"datapoint_id": 63, "name": "Strahler Hof", "target_value": "on",
 "actual_value": "off", "ack_state": "pending", "sent": true,
 "delayed_target_value": null, "delayed_target_on": null}
```

**Beschreibung für das Modell** (`api_mcp_tool.description`, höchstens 1000 Zeichen):

> Schaltet ein echtes Gerät im Haus (Lampe, Steckdose, Relais) über seinen Datenpunkt, value on, off oder toggle. Zum Schalten immer ack=false: ein Befehl geht an das Gerät, ack_state ist danach meist pending, die Bestätigung kommt nach wenigen Sekunden (get_record auf iot_datapoint, ack_state ack oder nack). Verzögert: delayed_target_value mit delay in Minuten, z. B. value=on, delayed_target_value=off, delay=10 für 10 Minuten an, ohne value nur später schalten. Die restapi führt das selbst aus, nicht warten. Ein Aufruf ohne delay löscht den Plan. ack=true schaltet NICHTS: setzt Soll- und Istwert nur in der Datenbank, Regeln laufen wie bei einer Rückmeldung. Nur für Datenpunkte ohne Gerät (device_id, sensor_id, iob_state und action leer) oder wenn der Nutzer ausdrücklich sagt, dass das Gerät schon so steht. Datenpunkte mit query_records auf iot_datapoint (capability = switch) suchen.

**Umsetzung:**

- Aktion `iot_datapoint_set` (Plugin in IoTSensorNet, synchron, `before`) und eine Zeile in `api_mcp_tool` (`name=smarthome_set_datapoint`, `action=iot_datapoint_set`, `is_read_only=0`). `mcpservice.py` ändert sich nicht.
- Prüfungen: Datenpunkt vorhanden und aktiv (`NotFound`), Fähigkeit `switch`, `value` zulässig (`BadRequest`). Die Meldungen gehen an das Modell zurück.
- `ack=false` über `set_target`, `ack=true` über ein Update von `target_value`, `actual_value`, `actual_on` in einem Schritt. Den Rest erledigt `iot_datapoint_after_update` (6.2) wie bisher: Istwert geändert → Sollwert gleich, `ack`, Regeln.
- Rechte: geschrieben wird mit den Rechten des Aufrufers, nicht als `system`. Die Gruppe des MCP-Benutzers braucht das Änderungsrecht auf `iot_datapoint`.
- Der MCP-Server zeigt Tools mit `is_read_only=0` nur mit `DK9MBS_READ_ONLY=0`.
- KI-Agenten: nicht `is_agent_default`, nur zugewiesen und mit `allow_write`.

### 6.7 Registrierung (`api_event_handler`)

Nächste freie ID am 19.12.2026: 10000052.

| id | plugin_module_name | publisher | event | type |
|---|---|---|---|---|
| 10000052 | `iot_datapoint_after_update` | `iot_datapoint` | `update` | `after` |
| 10000053 | `iot_rule_execute` | `iot_rule_execute` | `execute` | `before` |
| 10000054 | `iot_rule_validate` | `iot_rule` | `insert` | `before` |
| 10000055 | `iot_rule_validate` | `iot_rule` | `update` | `before` |
| 10000056 | `iot_datapoint_shelly` | `iot_shelly_events` | `mqtt_message` | `after` |
| 10000057 | `iot_datapoint_iob` | `iot_iob` | `mqtt_message` | `after` |
| 10000058 | `iot_datapoint_pending_timeout` | `$timer_every_minute` | `execute` | `after` |
| 10000059 | `iot_plugin_xsense_sensor` | `iot_xsense` | `mqtt_message` | `after` |
| 10000060 | `iot_datapoint_channel` | `iot_datapoint` | `insert` | `before` |
| 10000061 | `iot_datapoint_channel` | `iot_datapoint` | `update` | `before` |
| 10000062 | `iot_device_channel_after_update` | `iot_device_channel` | `update` | `after` |
| 10000063 | `iot_datapoint_publish_state` | `iot_datapoint` | `insert` | `after` (6.5, Sortierung 200) |
| 10000064 | `iot_datapoint_publish_state` | `iot_datapoint` | `update` | `after` (6.5, Sortierung 200) |
| 10000065 | `iot_datapoint_publish_state` | `iot_datapoint` | `delete` | `after` (6.5, Sortierung 200) |
| 10000066 | `iot_datapoint_set` | `iot_datapoint_set` | `execute` | `before` (6.6) |
| 10000067 | `iot_plugin_shelly_bthome` | `iot_shelly_bthome` | `mqtt_message` | `after` (6.1.2) |
| 10000068 | `iot_plugin_shelly_energy` | `iot_shelly_events` | `mqtt_message` | `after` (Sortierung 200, `docs/energy-counter.md`) |
| 10000069 | `iot_energy_counter_channel` | `iot_energy_counter` | `insert` | `before` (`docs/energy-counter.md`) |
| 10000070 | `iot_energy_counter_channel` | `iot_energy_counter` | `update` | `before` (`docs/energy-counter.md`) |
| 10000071 | `iot_datapoint_delayed_target` | `$timer_every_minute` | `execute` | `after` (6.8, Sortierung 90) |

### 6.8 Verzögerter Sollwert `iot_datapoint_delayed_target`

Ein Datenpunkt merkt sich höchstens einen **Plan**: `delayed_target_value` wird zum Zeitpunkt `delayed_target_on` zum Sollwert. Damit gehen Treppenlicht („an, nach 5 Minuten aus“) und Einschaltverzögerung. Geschrieben wird der Plan von Regeln (4.2) und `iot_datapoint_set` (6.6). Er steht in der Datenbank und übersteht damit einen Neustart: Ein verpasster Zeitpunkt wird beim nächsten Lauf nachgeholt. Auf den Geräten wird nichts eingestellt.

**Der letzte Schaltbefehl gewinnt:**

| Was passiert | Plan |
|---|---|
| Regel oder `iot_datapoint_set` mit `delay` | wird ersetzt, die Zeit beginnt von vorn |
| neuer Sollwert ohne `delay` (Regel, UI, Dashboard, `iot_datapoint_set`), auch mit demselben Wert | wird gelöscht |
| Gerät wird direkt umgeschaltet (Shelly-App), der Sollwert gleicht sich an | wird gelöscht |
| Gerät bestätigt den gerade gesetzten Sollwert | bleibt |

Schaltet eine zweite Regel dasselbe Licht ohne `delay` ein, bleibt es also an. Beim Treppenlicht braucht deshalb jede Regel mit `action_value` `on` auch ihr `delayed_action_value` `off`. Eine Regel „Licht wird `on` → `off` nach 30 Minuten“ fängt das nicht ab: Brennt das Licht schon, ändert sich der Istwert nicht, und die Regel löst nicht aus. Umgekehrt ersetzt sie beim Einschalten den Plan einer Taster-Regel, weil sie erst nach der Rückmeldung läuft. Das Formular des Datenpunkts speichert immer auch den Sollwert, Speichern löscht den Plan deshalb ebenfalls.

**Ablauf** (`$timer_every_minute`, `after`, synchron, vor `iot_datapoint_pending_timeout`), für jeden fälligen Plan:

1. Datenpunkt oder Fähigkeit abgeschaltet: Plan löschen, nicht schalten.
2. Sonst `delayed_target_value` als Sollwert schreiben, nur wenn der Plan noch derselbe ist. Gesendet wird wie immer über `iot_datapoint_after_update` (6.2).
3. Der Plan bleibt stehen, bis der Istwert dem geplanten Wert entspricht. Solange das Gerät nicht antwortet, wird der Befehl jede Minute noch einmal gesendet. `ack_state` bleibt dabei unberührt und wird nach der Wartezeit `nack` (4.4).
4. Ohne Herkunft, an die gesendet werden kann, würde nie etwas bestätigt: Der Plan wird einmal ausgeführt und gelöscht, `ack_state` wird `nack`.

**Genauigkeit:** Geschaltet wird bis zu etwa einer Minute nach dem Zeitpunkt. Für Zeiten unter einer Minute ist das nicht gedacht. Eine Bedingung der Regel wird nur beim Auslösen geprüft, nicht noch einmal zum Zeitpunkt.

## 7. Metadaten in der restapi

- `api_table`: `iot_datapoint` (10033, Beschreibungsfeld `name`), `iot_rule` (10034, Beschreibungsfeld `name`), `iot_datapoint_capability` (10035, ID-Typ `string`, Beschreibungsfeld `name`), alle mit Beschreibung für MCP und Agenten (`api_table.description`).
- Feldinstanzen mit Lookups: `capability` → `iot_datapoint_capability`, `room_id` → `iot_room`, `device_id` → `iot_device`, `device_channel_id` → `iot_device_channel`, `sensor_id` → `iot_sensor`, `trigger_datapoint_id` und `action_datapoint_id` → `iot_datapoint`. `actual_value`, `actual_on`, `last_event`, `target_on`, `ack_state`, `ack_on`, `delayed_target_value`, `delayed_target_on`, `device_id` und `channel` mit `{"disabled": true}`.
- `api_setting`: `iot.datapoint.pending_timeout_sec` = `30` (`INSERT IGNORE`, Lösung 10000).
- Feld `action` („Sende-Aktion (iot_send_...)“) in `iot_datapoint`. Die Prüfung von Präfix und Herkunft macht `iot_datapoint_channel` (vor `insert`/`update`).
- `api_mcp_tool`: `smarthome_set_datapoint` (Aktion `iot_datapoint_set`, `is_read_only=0`, `is_agent_default=0`, mit `output_schema`).
- Views `default` für alle drei Tabellen. Liste der Datenpunkte mit Raum, Name, Sollwert, Istwert und Zeitpunkt. Auswahl-Ansicht 10045 für `iot_device_channel` (Gruppe Gerät, Text „Kanal n · Name“).
- Navigation in App 10001 „IoT Smarthome“ (bis 23.12.2026 App 10000): „Datenpunkte“, „Regeln“ und „Fähigkeiten“, dazu „Räume“ und „Etagen“. Agenten-Einträge und „Benachrichtigungen“ stehen in App 10002 „IoT Agenten“, alles Übrige in App 10000 „IoT Einrichtung“.
- Rechte wie bei `iot_room`.

## 8. Voraussetzungen

- **restapi-Core:** ab Commit 378da0a (`old_value` bei `update` eines Datensatzes auch ohne Audit-Log, `docs/plugins.md`, „Alte Werte bei `update`“).
- **Mosquitto (intern):** Paket `mosquitto` auf einem Rechner im Heimnetz, nur im Heimnetz erreichbar, ohne anonymen Zugang. Je ein Benutzer für restapi, Shellys, ioBroker und die X-Sense-Basis, damit sich jeder Zugang einzeln sperren lässt.
- **Shellys:** auf den internen Mosquitto umstellen (MQTT-Server, Benutzer der Shellys), Eingänge der Taster auf „detached“ stellen, MQTT mit RPC-Status-Benachrichtigungen aktivieren (wie heute).
- **X-Sense-Basis:** in der X-Sense-App die Home-Assistant-Funktion (MQTT) auf den internen Mosquitto stellen, Benutzer `xsense`.
- **ioBroker:** Adapter `mqtt-client` auf den internen Mosquitto, Präfix `iob/`, die benötigten States mit „publish“ „als Objekt“ (3.3) und „subscribe“ auf `…/set` freigeben. Keine Skripte für Logik.

## 9. Abnahmekriterien

1. Ein Tastendruck auf „Taster Flur“ schaltet „Licht Flur“ um, Soll und Ist stehen danach auf demselben Wert.
2. Ein zweiter Tastendruck schaltet wieder zurück (`toggle`).
3. Schalten in der Shelly-App: Istwert und Sollwert von „Licht Flur“ folgen, es geht kein Befehl an den Shelly.
4. Regel 3 („Treppe folgt Flur“) schaltet die Treppe mit, egal ob „Licht Flur“ über Taster oder App eingeschaltet wurde.
5. Ein Statuswechsel einer Govee-Lampe in ioBroker erscheint als Istwert, ein Sollwert aus der restapi schaltet die Lampe.
6. Statusmeldungen ohne Änderung lösen keine Regel aus.
7. Ein Datenpunkt mit `is_enabled=0` wird nicht aktualisiert und löst nichts aus.
8. Messwerte (`iot_sensor_data`, auch Shelly-BLE) laufen wie bisher.
9. Nach dem Schalten über die UI steht `ack_state` auf `pending` und nach der Rückmeldung auf `ack`. Ist das Gerät vom Strom getrennt, steht er nach spätestens etwa eineinhalb Minuten auf `nack`.
10. Nach dem Start von `msgservice` gibt es für jeden Sensor jedes X-Sense-Melders einen `iot_sensor` und einen Datenpunkt mit Istwert. Ein Testalarm an einem Melder schreibt einen Messwert `1`, setzt den Datenpunkt `Smoke Status` auf `1` und löst eine Regel darauf aus. Ein umbenannter Sensor oder Datenpunkt behält seinen Namen nach einem Neustart.

## 10. Tests

`restapi/test/test_iot_datapoint_rule.py` (DB, ohne Broker: `api.mqtt.publish` wird ersetzt und zeichnet auf):

- `set_actual`: nur bei Änderung, Angleichen des Sollwerts, kein Senden beim Angleichen
- `iot_datapoint_after_update`: Regel nur, wenn `old_value` ≠ neuer Istwert
- Sollwert ≠ Istwert sendet genau einen Befehl, Sollwert = Istwert sendet nichts
- Regel-Engine: Auswahl über `trigger_datapoint_id`, `trigger_value`, `toggle` vom Istwert aus
- Taster: gleiches Ereignis zweimal löst zweimal aus
- `iot_plugin_xsense_sensor`: `config` legt fehlenden Sensor und Datenpunkt an und lässt vorhandene unverändert, `state` schreibt `1`/`0` nach `iot_sensor_data` und landet über `iot_setlast_value` im Datenpunkt, `state` vor `config` legt den Sensor an und wird nicht vom Routing abgewiesen, unbekannter Wert wird übergangen; `set_actual` schreibt `1` statt `1.0000`
- `ack_state`: `pending` nach dem Senden, `ack` nach passendem Istwert, `nack` bei Fehler beim Senden, `iot_datapoint_pending_timeout` setzt alte `pending` auf `nack` und lässt junge stehen, späte Bestätigung setzt wieder `ack`
- `iot_datapoint_iob`: Objekt mit `ack=true` setzt den Istwert, `ack=false` und Payload ohne JSON werden übergangen, `true`/`false` → `on`/`off`
- `iot_datapoint_shelly`: `NotifyStatus` nur mit `switch:0`, Teilmeldung ohne `output` (nichts tun), `NotifyEvent`
- Abläufe 5.3 bis 5.5 von Anfang bis Ende mit nachgespielten MQTT-Meldungen
- `iot_rule_validate`: ungültige Aktion, gleicher Datenpunkt, falsche Fähigkeit
- Bedingung: `=`, `!=`, `<`/`>` als Zahl, ohne Istwert oder abgeschaltet nicht erfüllt, Prüfung beim Speichern
- Status-Push (6.5): Sollwert und `ack` landen im Zustand mit `retain`, Anlegen und Löschen (leere Nachricht), `nack` mehrerer Datenpunkte, Taster-Ereignis ohne `retain`
- `iot_datapoint_set` (6.6): `ack=false` sendet, `ack=true` sendet nicht und startet Regeln, bestätigt ein `nack`, `toggle`, ohne Herkunft, Ablehnungen
- Herkunft `action`: Aufruf und spätere Bestätigung, Bestätigung während des Sendens bleibt `ack`, Fehler der Aktion `nack`, Präfix und höchstens eine Herkunft beim Speichern
- Verzögerter Sollwert (6.8): Treppenlicht von Anfang bis Ende, erneutes Auslösen, Einschaltverzögerung ohne `action_value`, Löschen durch einen Befehl ohne Plan, nicht erreichbares Gerät (neuer Versuch, `nack`), abgeschaltet und ohne Herkunft, ersetzter Plan, Prüfungen

Dazu der Architekturtest (`tools/architecture.py`) für die neuen Plugins.

## 11. Deployment

### 11.1 Umsetzung in Stufen

| Stufe | Inhalt | Stand |
|---|---|---|
| 1 | `iot_datapoint`, `iot_datapoint_capability` mit Metadaten, `iot_lib_datapoint` (`set_actual`, `send` für Shelly), `iot_datapoint_shelly` (nur `NotifyStatus`/`NotifyFullStatus`), `iot_datapoint_after_update` (Istwert und Sollwert), `iot_datapoint_pending_timeout`, Einstellung `iot.datapoint.pending_timeout_sec`, Message-Bus 100000004/100000005 auf `smarthome` | umgesetzt (20.12.2026) |
| 2 | `iot_rule`, `iot_rule_validate`, `iot_rule_execute`, Taster (`NotifyEvent`, `set_event`, `last_event`), eindeutiger Schlüssel `device_id` + `channel` + `capability` | umgesetzt (20.12.2026) |
| 3 | X-Sense: `iot_plugin_xsense_sensor`, Herkunft `sensor_id` in `iot_setlast_value` | umgesetzt (20.12.2026) |
| 4 | ioBroker: `iob/#`, `iot_datapoint_iob`, `send` nach `iob/…/set` | offen |
| – | Gerätekanal: `device_channel_id`, `iot_datapoint_channel`, `iot_device_channel_after_update`, Auswahl-Ansicht 10045 (4.1) | umgesetzt (21.12.2026) |
| – | Bedingung an Regeln: `condition_datapoint_id`, `condition_operator`, `condition_value` (4.2, 6.3) | umgesetzt (21.12.2026) |
| – | Status an ein Dashboard: `iot_datapoint_publish_state`, Topics `…/iot_datapoint/state/<id>` und `…/event/<id>` (6.5) | umgesetzt (22.12.2026) |
| – | MCP-Tool `smarthome_set_datapoint`, Aktion `iot_datapoint_set` (6.6), Herkunft `action` für eigene Plugins, `pending` vor dem Senden (4.1, 6.2) | umgesetzt (22.12.2026) |
| – | Verzögerter Sollwert: `delayed_action_value` und `delay` an Regeln, `delayed_target_value` und `delayed_target_on` am Datenpunkt, `iot_datapoint_delayed_target` (6.8) | umgesetzt (28.12.2026) |

- **Regeln:** `iot_datapoint_after_update` ruft `iot_rule_execute` mit `required=False` auf. Ist der Handler auf einer Instanz abgeschaltet, laufen keine Regeln, Schalten und `ack_state` funktionieren weiter.
- **IDs für spätere Stufen:** Handler 10000057 (`iot_datapoint_iob`).
- **Sollwert ohne Gerät:** `send` kennt Shelly-Kanäle und die Herkunft `action` (eigene Plugins, 6.2). Ein Sollwert an einem Datenpunkt mit anderer oder ohne Herkunft oder mit anderer Fähigkeit ergibt `nack`. Ohne Gerät bestätigt `iot_datapoint_set` mit `ack=true` (6.6).

### 11.2 Ablauf

1. Datenbanksicherung prüfen.
2. `install.sql` der Lösung einspielen (`tools/solution.py`).
3. Metadaten-Cache neu aufbauen (`tools/metadata.py`), danach die erste Zeile von `install/db/post_metacache.sql` des Core (wie bei `iot-room.md`, 9).
4. Profil `smarthome` in `api_mqtt_broker` ausfüllen (Host, Port, Benutzer und Passwort der restapi) und aktivieren. Im Message-Bus 100000001 und die dk9mbs-Einträge abschalten (3.3), 100000004 und 100000005 stehen schon über das `install.sql` auf `smarthome`. Die alten Shelly- und dk9mbs-Handler schaltet das `install.sql` ab (2).
5. restapi-Dienste neu starten, auch `msgservice` (liest `api_mqtt_broker` und `api_mqtt_message_bus` nur beim Start).
6. Mosquitto, Shellys und ioBroker wie in 8 einrichten, Datenpunkte und Regeln im UI anlegen.

**Rollback:** Regeln abschalten (`is_enabled=0`) bzw. Taster am Shelly wieder auf „gekoppelt“ stellen. Sollen die Shellys wieder wie bisher laufen, das `UPDATE` aus 3.3 aus dem `install.sql` nehmen, die Einträge im Message-Bus zurück auf `broker_id=default` stellen das `UPDATE` für die alten Handler aus dem `install.sql` nehmen und die Handler wieder einschalten. Die neuen Tabellen können stehen bleiben, bestehende Tabellen ändern sich nicht.

## 12. Entscheidungen

| Nr. | Frage | Stand |
|---|---|---|
| 1 | Instanz | **Entschieden (19.12.2026):** Heim-Instanz, Zugriff von außen über das MQTT-Relay (3) |
| 2 | Broker | **Entschieden (19.12.2026):** eigener Mosquitto als Profil `smarthome`, daneben `relay` für das MQTT-Relay; die alten Shelly- und dk9mbs-Plugins schaltet das `install.sql` ab (2) |
| 3 | Bewegungsmelder | **Vorläufig (19.12.2026):** Messwert `1`/`0` über `iot_sensor`, Fähigkeit `motion` erst bei Bedarf (4.1) |
| 4 | `dimmer`, `color`, `cover` | **Entschieden (19.12.2026):** im Datenmodell vorgesehen, nicht in dieser Stufe umgesetzt (4.1) |
| 5 | Datenpunkt ohne Herkunft, fremde Geräte | **Entschieden (22.12.2026):** Ein Datenpunkt ohne Herkunft ist nicht von selbst eine Variable (ersetzt die Entscheidung vom selben Tag): Ohne Herkunft wird nichts gesendet (`nack`), bestätigt wird über `iot_datapoint_set` mit `ack=true`. Fremde Geräte bindet ein eigenes Plugin an, das im Feld `action` steht (Präfix `iot_send_`) und seine Rückmeldung ebenfalls mit `ack=true` meldet (4.1, 6.2, 6.6) |

## 13. Folgethemen

- Weitere Bedingungen an Regeln (`iot_rule_condition`: Uhrzeit, Sonne, mehrere Datenpunkte). Eine Bedingung auf einen Datenpunkt gibt es schon (4.2)
- mehrere Aktionen je Regel (`iot_rule_action`). Eine Verzögerung gibt es schon (6.8)
- Szenen (`iot_scene`)
- Quelle einer Änderung (restapi, App, ioBroker) und Pausieren der Automatik nach Bedienung von Hand
- Zeit-Auslöser über `api_schedule`
- Gruppen von Datenpunkten: `toggle` entscheidet einmal für alle Lampen der Gruppe (z. B. „ist eine an → alle aus“), damit mehrere Lampen nicht gegeneinander schalten (5.6)
- Schutz gegen pendelnde Regeln (Höchstzahl Ausführungen je Regel und Minute)
- Alarm und erneutes Senden bei `ack_state = nack` (4.4)
- Raumübersicht und Schaltflächen im Portal
- Fähigkeiten `dimmer`, `color`, `cover` umsetzen (4.1), ggf. `motion`
- Notbetrieb des Wandschalters per Shelly-Script, wenn keine MQTT-Verbindung besteht
- Allgemeines Plugin `iot_plugin_homeassistant_sensor` für weitere Geräte mit Home-Assistant-MQTT (wertet `value_template`, `payload_on` und `payload_off` aus der Konfiguration aus), schreibt wie das X-Sense-Plugin nach `iot_sensor_data`
