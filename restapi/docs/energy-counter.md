# Energiezähler der Shellys (`iot_energy_counter`)

Das Plugin `iot_plugin_shelly_energy` rechnet aus den Zählerständen der Shellys den Verbrauch je Stunde in kWh und schreibt ihn in `iot_sensor_data`. Es läuft an `iot_shelly_events` / `mqtt_message` / `after` (10000068, Sortierung 200, also nach dem Schalten).

## Einrichten

In der App „IoT Smarthome“ unter „Energiezähler“ eine Zeile je Zähler anlegen. Zähler ohne Zeile werden nicht ausgewertet, es wird nichts automatisch angelegt.

| Feld | Bedeutung |
|---|---|
| `device_channel_id` | Kanal des Shellys (`iot_device_channel`), Pflicht |
| `sensor_id` | Sensor für die Stundenwerte in kWh, muss vorhanden sein |
| `is_enabled` | Aktiv |

Gemessen wird nur über einen Kanal. Das Plugin `iot_energy_counter_channel` (vor `insert`/`update`, 10000069 und 10000070) übernimmt `device_id` und `channel` aus dem gewählten Kanal, im Formular sind beide nur lesbar:

- Ein leerer oder unbekannter Kanal wird abgelehnt. Zeilen ohne Kanal aus einer älteren Version werden nicht ausgewertet; `install.sql` verknüpft sie, wenn es den passenden Kanal gibt.
- Ändern sich Gerät oder Kanal, gehört der letzte Stand zu einem anderen Zähler. Er wird geleert, die nächste Meldung wird nur gemerkt, und die angefangene Stunde entfällt.
- Bei einem Gerätetausch in `iot_device_channel` zieht `iot_device_channel_after_update` die Zeile nach.
- Die Kanalnummer entspricht der Nummer der Komponente in der Meldung, `0` bei `switch:0`, `pm1:0` oder `em1data:0`. Schaltkanäle legt `iot_plugin_shelly_notify_status` an, Kanäle reiner Messgeräte (PM, EM) legt man von Hand an.

Der Shelly muss am Broker `smarthome` hängen und seinen Status per MQTT melden (`<Präfix>/events/rpc`).

Die übrigen Felder schreibt nur das Plugin. Die Zeile wird bei jeder Meldung überschrieben:

| Feld | Inhalt |
|---|---|
| `last_total` | letzter Zählerstand in Wh |
| `last_ts`, `last_on` | Zeitstempel des Shellys dazu (Unixzeit und Ortszeit) |
| `hour_wh` | Verbrauch der laufenden Stunde in Wh |

## Berechnung

Gelesen werden `aenergy.total` (Schalter und PM-Geräte) und `total_act_energy` (`em1data`, EM-Geräte), beide in Wh, aus `NotifyStatus` und `NotifyFullStatus`.

1. Zuwachs = neuer Stand − letzter Stand. Ist der neue Stand kleiner, wurde der Zähler zurückgesetzt (Stromausfall), und der neue Stand ist der Zuwachs.
2. Der Zuwachs kommt zu `hour_wh`.
3. Die erste Meldung einer neuen Stunde schließt die alte ab: Ihr Zuwachs zählt noch ganz zur alten Stunde, dann wird der Wert gespeichert und `hour_wh` beginnt bei 0. `created_on` ist der Beginn der Stunde in Ortszeit, `sensor_namespace` ist `shelly.energy.hourly`.

| Meldung | Stand | Zuwachs | `hour_wh` |
|---|---|---|---|
| 14:00 | 5.000 | erster Wert, nur merken | 0 |
| 14:01 | 5.020 | 20 | 20 |
| 14:20 (nach Stromausfall) | 8 | 8 | 28 |
| 15:00 | 30 | 22 | 50, gespeichert als 0,050 kWh für 14:00 |

Eine Meldung, die älter ist als die letzte, wird übergangen. Hat ein Shelly keine gültige Uhrzeit (nach einem Neustart, bis die Zeit abgeglichen ist), gilt die Empfangszeit. Man erkennt das an einem fehlenden oder unsinnigen `ts` oder an `sys.unixtime` = `null` in `NotifyFullStatus`; `ts` stammt dann noch aus der Zeit vor dem Neustart.

## Grenzen

- Es wird nichts aufgeteilt. Fehlen Meldungen über mehrere Stunden, zählt der ganze Verbrauch zur letzten Stunde vor der Lücke, die Stunden dazwischen haben keinen Wert. Die Summe stimmt.
- Verbrauch zwischen der letzten Meldung und einem Stromausfall geht verloren.
- Die erste Stunde nach dem Anlegen ist unvollständig.
