# Spezifikation: Räume und Etagen für Sensoren und Aktoren (`iot_room`, `iot_floor`)

Stand: 28.11.2026 · Status: umgesetzt (Branch `features/iot-room`) · Lösung: IoTSensorNet (10000)

## 1. Ziel

Sensoren (`iot_sensor`) und Aktoren (`iot_device`) bekommen einen Raum. Damit lassen sie sich nach Raum filtern, gruppieren und später im Dashboard anzeigen. Die Räume kommen aus der neuen Stammdatentabelle `iot_room`. Jeder Raum gehört zu einem Standort (`iot_location`) und optional zu einer Etage aus der neuen Tabelle `iot_floor`.

## 2. Abgrenzung

- `iot_location` (Standort mit Gateway-URL, Topic und Protokoll) bleibt unverändert. Ein Raum ist eine feinere Einheit unterhalb eines Standorts.
- `iot_device.location_id` ist veraltet, bleibt aber aus Kompatibilitätsgründen unverändert erhalten. Raum und Standort eines Aktors sind unabhängig voneinander. Es gibt keine Prüfung, dass `iot_room.location_id` und `iot_device.location_id` übereinstimmen.
- Auswertungen und Dashboards nach Raum oder Etage gehören nicht zu dieser Spezifikation. Sie schafft nur die Datengrundlage.
- Sensor-Clients, `iot_sensor_data`, das Routing (`iot_sensor_routing`) und die Drosselung (`iot_sensor_throttle`) bleiben unverändert. Der Raum ist eine reine Stammdateneigenschaft.
- **Die Zuordnung der bestehenden Sensoren und Aktoren zu Räumen** ist ein eigenes Folgethema und gehört nicht zu dieser Spezifikation. Nach der Umsetzung haben alle vorhandenen Datensätze `room_id = NULL`.

## 3. Datenmodell

### 3.1 Neue Tabelle `iot_floor` (Etagen)

| Feld | Typ | Pflicht | Beschreibung |
|---|---|---|---|
| `id` | varchar(20) | ja | Kürzel, Primärschlüssel, z. B. `EG` |
| `name` | varchar(50) | ja | Bezeichnung, z. B. „Erdgeschoss“ |
| `level` | int | ja, Default 0 | Reihenfolge der Etagen von unten nach oben |

Startwerte (`INSERT IGNORE`):

| `id` | `name` | `level` |
|---|---|---|
| `KG` | Keller | -1 |
| `EG` | Erdgeschoss | 0 |
| `OG` | Obergeschoss | 1 |
| `DG` | Dachgeschoss | 2 |
| `AUSSEN` | Außen | 99 |

Weitere Etagen wie „1. OG“ und „2. OG“ werden bei Bedarf in der UI angelegt. Dafür ist keine Codeänderung nötig.

### 3.2 Neue Tabelle `iot_room` (Räume)

| Feld | Typ | Pflicht | Beschreibung |
|---|---|---|---|
| `id` | int AUTO_INCREMENT | ja | Primärschlüssel |
| `name` | varchar(50) | ja | Bezeichnung, z. B. „Wohnzimmer“ |
| `location_id` | int, FK → `iot_location(id)` | ja, Default 1 | Standort, zu dem der Raum gehört |
| `floor_id` | varchar(20) NULL, FK → `iot_floor(id)` | nein | Etage |
| `created_on` | timestamp | ja | Default CURRENT_TIMESTAMP |

- UNIQUE (`location_id`, `name`): Ein Raumname kommt je Standort nur einmal vor.
- Es gibt keine Startdatensätze. Weil `room_id` NULL-fähig ist, braucht es keinen Raum „Unbekannt“.

### 3.3 Erweiterung von `iot_sensor` und `iot_device`

Beide Tabellen bekommen:

- `room_id int NULL`, FK → `iot_room(id)`

Hinweise:
- Das Feld ist bei beiden Tabellen optional.
- `iot_sensor` hat kein `location_id`. Der Standort eines Sensors ergibt sich nur aus seinem Raum.
- `iot_device.location_id` ist veraltet und bleibt nur aus Kompatibilitätsgründen bestehen. Es wird weder geprüft noch aus dem Raum abgeleitet. Maßgeblich für den Standort eines Aktors ist künftig sein Raum (`iot_room.location_id`).

### 3.4 Löschverhalten

Alle neuen Fremdschlüssel verwenden RESTRICT (keine Kaskade, kein SET NULL):

| Fremdschlüssel | Folge |
|---|---|
| `iot_sensor.room_id` → `iot_room` | Ein Raum mit zugeordneten Sensoren lässt sich nicht löschen. |
| `iot_device.room_id` → `iot_room` | Ein Raum mit zugeordneten Aktoren lässt sich nicht löschen. |
| `iot_room.floor_id` → `iot_floor` | Eine Etage, die einem Raum zugeordnet ist, lässt sich nicht löschen. |
| `iot_room.location_id` → `iot_location` | Ein Standort mit Räumen lässt sich nicht löschen. |

Beim Löschen eines belegten Raums oder einer belegten Etage erscheint die Fehlermeldung der Datenbank (Fremdschlüsselverletzung). Ein Plugin für eine verständlichere Meldung ist vorerst nicht vorgesehen (siehe Folgethemen).

### 3.5 Schreibweise in `install.sql`

Damit `install.sql` idempotent bleibt, folgen die Änderungen dem Muster der bestehenden Datei:

- `CREATE TABLE IF NOT EXISTS iot_floor (...)` und `CREATE TABLE IF NOT EXISTS iot_room (...)`. `iot_floor` muss vor `iot_room` stehen, und `iot_room` hinter `iot_location`.
- `ALTER TABLE iot_sensor ADD COLUMN IF NOT EXISTS room_id int NULL COMMENT 'Room references iot_room';`
- `ALTER TABLE iot_sensor ADD CONSTRAINT fk_iot_sensor_room_id FOREIGN KEY IF NOT EXISTS (room_id) REFERENCES iot_room (id);`
- dasselbe für `iot_device` (`fk_iot_device_room_id`)
- **Fremdschlüssel mit festem Namen:** Ohne Namen vergibt MariaDB bei jedem Lauf einen neuen Namen (`..._ibfk_<n>`), und `IF NOT EXISTS` greift nicht. Jeder Import legt dann einen weiteren, doppelten Fremdschlüssel an. Das betrifft bestehende Zeilen der Datei, z. B. `iot_sensor.type_id` und `iot_node.location_id` (in staging jeweils über 90 Stück). Das ist ein eigenes Folgethema.
- **Systemfeld `sys_row_id`:** Der Core legt es nur in `api_proc_prepare_api_tables()` an, und die läuft nur beim Core-`install.sql`. `install.sql` der Lösung ergänzt es deshalb für `iot_room` und `iot_floor` selbst, mit den Namen der Prozedur (Spalte und `unique_key_<tabelle>_sys_row_id`).
- Die beiden `ALTER TABLE`-Anweisungen stehen hinter `CREATE TABLE iot_room`. Wenn nötig, werden sie dafür hinter die Blöcke von `iot_sensor` und `iot_device` verschoben.

## 4. Metadaten in der restapi

Alle IDs in diesem Abschnitt wurden am 28.11.2026 geprüft und sind frei, sowohl in `install.sql` als auch in der Live-Datenbank (über den restapi-Konnektor, über alle Lösungen hinweg):

| Bereich | höchste belegte ID | geplant |
|---|---|---|
| `api_table` | 10030 (`iot_notification`) | 10031, 10032 |
| `api_table_view` | 10034 (LISTVIEW `iot_notification`) | 10035–10038 |
| `api_ui_app_nav_item` | 10018 („Benachrichtigungen“) | 10019, 10020 |
| `api_event_handler` | 10000051 (`iot_sensor_throttle`, after) | keine (siehe Abschnitt 5) |

Die Tabellen `iot_room` und `iot_floor` gibt es noch nicht. Sollte zwischen Prüfung und Umsetzung etwas anderes in der Lösung 10000 dazukommen, sind die IDs erneut zu prüfen.

### 4.1 `api_table`

| ID | alias / table_name | id_field | id_field_type | desc_field |
|---|---|---|---|---|
| 10031 | `iot_room` | `id` | `int` | `name` |
| 10032 | `iot_floor` | `id` | `string` | `name` |

### 4.2 Feldinstanzen (`api_proc_create_table_field_instance`)

**`iot_room` (10031)**

| Pos. | Feld | Label | Typ | Control | config |
|---|---|---|---|---|---|
| 100 | `id` | ID | int | 14 | `{"disabled": true}` |
| 200 | `name` | Bezeichnung | string | 1 | `{"disabled": false}` |
| 300 | `location_id` | Standort | int | 2 (Lookup) | `{"disabled": false}` |
| 400 | `floor_id` | Etage | string | 2 (Lookup) | `{"disabled": false}` |
| 500 | `created_on` | Erstellt am | datetime | 9 | `{"disabled": true}` |

**`iot_floor` (10032)**

| Pos. | Feld | Label | Typ | Control | config |
|---|---|---|---|---|---|
| 100 | `id` | Kürzel | string | 1 | `{"disabled": false}` |
| 200 | `name` | Bezeichnung | string | 1 | `{"disabled": false}` |
| 300 | `level` | Reihenfolge | int | 14 | `{"disabled": false}` |

**Neue Felder in bestehenden Tabellen**

| Tabelle | Pos. | Feld | Label | Typ | Control |
|---|---|---|---|---|---|
| `iot_sensor` (10001) | 1250 | `room_id` | Raum | int | 2 (Lookup) |
| `iot_device` (10012) | 1250 | `room_id` | Raum | int | 2 (Lookup) |

Bei `iot_sensor` steht das Feld hinter „Typ“ (1200), bei `iot_device` hinter „Standort“ (1200).

### 4.3 Views (`api_table_view`)

| ID | Typ | Tabelle | Inhalt |
|---|---|---|---|
| 10035 | LISTVIEW `default` | `iot_room` | Spalten: ID, Raum, Etage (`iot_floor.name`), Standort (`iot_location.name`). Left Join auf `iot_floor` und `iot_location`. Filter `$$query$$` auf den Namen. Sortierung: Standort, `iot_floor.level`, Name |
| 10036 | SELECTVIEW `default` | `iot_room` | `id`, `name` (für die Lookup-Auswahl), sortiert nach Name |
| 10037 | LISTVIEW `default` | `iot_floor` | Spalten: Kürzel, Bezeichnung, Reihenfolge. Sortierung: `level` |
| 10038 | SELECTVIEW `default` | `iot_floor` | `id`, `name`, sortiert nach `level` |

Anpassung bestehender Views:
- **LISTVIEW `default` von `iot_sensor` (10001):** Left Join auf `iot_room`, neue Spalte „Raum“
- **LISTVIEW `default` von `iot_device` (10021):** Left Join auf `iot_room`, neue Spalte „Raum“

### 4.4 Navigation (`api_ui_app_nav_item`, App 10001 „IoT Smarthome“, bis 23.12.2026 App 10000)

| ID | Name | URL |
|---|---|---|
| 10019 | Räume | `/ui/v1.0/data/view/iot_room/default` |
| 10020 | Etagen | `/ui/v1.0/data/view/iot_floor/default` |

### 4.5 Rechte (`api_group_permission`)

| Gruppe | Tabelle | create | read | update |
|---|---|---|---|---|
| `IoTSensorNetworkSrv` (10000) | `iot_room` (10031) | 0 | -1 | 0 |
| `IoTSensorNetworkSrv` (10000) | `iot_floor` (10032) | 0 | -1 | 0 |

Damit ist der Zugriff so geregelt wie bei `iot_location` (10008). Die Pflege erfolgt über Administratoren.

## 5. Plugins

Für diese Änderung sind keine Plugins nötig. Alle Regeln (Pflichtfelder, Eindeutigkeit, Löschschutz) setzt die Datenbank über Constraints durch.

## 6. API-Verhalten

- Für das neue Lookup-Feld `room_id` liefert die API wie bei anderen `_id`-Feldern zusätzlich `__room_id@name` (Raumname) und `__room_id@url`. Analog gibt es `__floor_id@name` in `iot_room`.
- Über den MCP-Konnektor zeigt `describe_table` für `room_id` den Verweis `references: iot_room` und für `floor_id` den Verweis `references: iot_floor`.
- Bestehende Inserts und Updates auf `iot_sensor` und `iot_device` ohne `room_id` funktionieren unverändert weiter.
- Die Messwertaufnahme (`insert` in `iot_sensor_data`) ist nicht betroffen.

## 7. Abnahmekriterien

1. `install.sql` läuft auf der bestehenden Datenbank zweimal hintereinander ohne Fehler durch.
2. Nach der Installation gibt es die Etagen KG, EG, OG, DG und AUSSEN. Die Etagenliste ist nach `level` sortiert.
3. Räume lassen sich in der UI anlegen und ändern, mit Standort und Etage. Innerhalb eines Standorts ist ein Raumname eindeutig.
4. In den Formularen für Sensor und Aktor gibt es ein Auswahlfeld „Raum“. Es kann leer bleiben. Die Listen beider Tabellen zeigen die Spalte „Raum“.
5. Ein Raum mit zugeordneten Sensoren oder Aktoren lässt sich nicht löschen. Es erscheint die Fehlermeldung der Datenbank.
6. Eine Etage, die einem Raum zugeordnet ist, lässt sich nicht löschen.
7. `iot_device.location_id` bleibt unverändert erhalten. Einem Aktor kann ein Raum eines beliebigen Standorts zugeordnet werden.
8. `query_records` auf `iot_sensor` und `iot_device` liefert `__room_id@name`.
9. Die Messwertaufnahme einschließlich `iot_sensor_throttle` läuft unverändert. Der Test: Ein Sensor sendet weiter, und die Werte kommen gedrosselt wie bisher in `iot_sensor_data` an.

## 8. Tests

- **`install.sql`:** auf einer Kopie der Datenbank zweimal einspielen, dann die Abnahmekriterien 1–8 in der UI und per `query_records` prüfen
- **Bestehende Clients:** Inserts und Updates auf `iot_sensor` und `iot_device` ohne `room_id` laufen weiter (z. B. Geräte-Scan, Shelly- und Tuya-Plugins)

## 9. Deployment

1. Datenbanksicherung prüfen. Der nächtliche mysqldump reicht, oder vorher von Hand einen Dump anlegen.
2. `install.sql` der Lösung einspielen (`tools/solution.py`).
3. Metadaten-Cache neu aufbauen: `python tools/metadata.py -u <user> -p <password>`. Erst dadurch bekommen die Lookup-Felder `room_id`, `floor_id` und `location_id` ihren Verweis (`__room_id@name`).
4. Danach `UPDATE api_table_field SET field_name=name WHERE field_name IS NULL;` (erste Zeile von `install/db/post_metacache.sql` des Core). `metadata.py` legt `sys_row_id` der neuen Tabellen mit `field_name=NULL` an, ohne diesen Schritt schlägt jedes Lesen von `iot_room`/`iot_floor` fehl (`Unknown column 'iot_room.None'`).
5. restapi-Dienst neu starten (`./services.sh restart`).
6. Abnahmekriterien prüfen. Automatisiert: `restapi/test/test_iot_room.py`.

**Rollback:** Die neuen Spalten sind NULL-fähig, und bestehende Daten werden nicht geändert. Die neuen Tabellen und Spalten können deshalb im Fehlerfall stehen bleiben. Nur wenn sie stören, werden die Metadaten (Navigation, Views, Feldinstanzen, `api_table`), dann die Fremdschlüssel und Spalten `room_id` und zuletzt die Tabellen `iot_room` und `iot_floor` entfernt.

## 10. Folgethemen

- Doppelte, unbenannte Fremdschlüssel in `install.sql` bereinigen und benennen (siehe 3.5)
- Core: `tools/metadata.py` sollte `field_name` von `sys_row_id` selbst setzen, und der Import einer Lösung sollte `sys_row_id` anlegen
- Bestehende Sensoren und Aktoren Räumen zuordnen (eigener Chat bzw. eigene Spezifikation)
- Auswertungen und Dashboard nach Raum und Etage
- Optional: Plugin `iot_room_delete_check` (`iot_room` / `delete`, `before`, ggf. auch für `iot_floor`) für eine verständliche Meldung beim Löschen belegter Räume und Etagen statt des DB-Fehlers. Die nächste freie ID in `api_event_handler` war am 28.11.2026 10000052.
