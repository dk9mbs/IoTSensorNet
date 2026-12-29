# Govee2Mqtt

Bridge, die Govee-Lampen im Heimnetz per LAN-API (UDP, ohne Cloud) schaltet und sich am
MQTT-Broker wie ein Shelly (Gen2, ein Kanal) verhält. An der restapi ist dafür nichts zu ändern.

| Richtung | Topic | Inhalt |
|---|---|---|
| restapi → Lampe | `<id>/rpc` | `Switch.Set` mit `{"id": 0, "on": true}` |
| Lampe → restapi | `<name>/events/rpc` | `NotifyStatus`, dazu regelmäßig `NotifyFullStatus` |
| Lampe → alle | `<name>/online` | `true` / `false`, retained |

- `<name>` ist `shellygovee<modell>-<govee-geräte-id>`, z. B. `shellygoveeh60b2-aabbccddeeff0011`.
- `<id>` ist die ID aus `iot_device` und steht als `src` in jeder Meldung. Gibt es die Lampe dort schon,
  wird sie in der Konfiguration unter `[ids]` zugeordnet, sonst ist `<id>` gleich `<name>`.

`NotifyStatus` kommt erst, wenn die Lampe den Zustand selbst gemeldet hat. Schalten per Govee-App
wird bei der nächsten Abfrage erkannt (`poll_sec`).

## Voraussetzungen

- „LAN Control“ ist in der Govee-App je Lampe eingeschaltet.
- Der Rechner steht im selben Netz wie die Lampen, UDP-Port 4002 ist frei und eingehend erlaubt.
- Der MQTT-Benutzer darf `<id>/rpc` lesen und `<name>/events/rpc`, `<name>/online` und
  `iot_restapi/shelly/status/rpc` schreiben.

## Installation (Debian)

```bash
sudo apt install python3-paho-mqtt
sudo install -D -m 755 govee_shelly_bridge.py /opt/govee-shelly-bridge/govee_shelly_bridge.py
sudo install -m 600 govee-shelly-bridge.conf.example /etc/govee-shelly-bridge.conf
sudo nano /etc/govee-shelly-bridge.conf
sudo install -m 644 govee-shelly-bridge.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now govee-shelly-bridge
journalctl -u govee-shelly-bridge -f
```

Fehlen Gerät oder Kanal, legt die restapi sie bei der ersten Meldung an. Danach je Lampe einen Datenpunkt
(`iot_datapoint`, Fähigkeit `switch`) mit diesem Gerätekanal anlegen.
