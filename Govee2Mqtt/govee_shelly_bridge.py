#!/usr/bin/env python3
"""Govee-Lampen per MQTT schalten, als waeren es Shellys (Gen2, ein Kanal).

  MQTT <id>/rpc           Switch.Set  -> Bridge -> Govee-LAN-API (UDP)
  MQTT <name>/events/rpc  NotifyStatus <- Bridge <- Status der Lampe

<name> entsteht aus Modell und Govee-Geraete-ID, z. B. shellygoveeh60b2-aabbccddeeff0011.
<id> ist die MAC-Adresse der Lampe, unter der sie der Netzwerkscan in iot_device fuehrt. Sie steht
auch als src in jeder Meldung, daran erkennt die restapi das Geraet.
Bestaetigt wird erst, wenn die Lampe den neuen Zustand selbst gemeldet hat.

Aufruf: govee_shelly_bridge.py -c /etc/govee-shelly-bridge.conf [--debug]
"""
import argparse
import configparser
import json
import logging
import queue
import re
import signal
import socket
import sys
import time
import warnings

import paho.mqtt.client as mqtt

ARP_TABLE = "/proc/net/arp"
MULTICAST_IP = "239.255.255.250"
PORT_SCAN, PORT_RECEIVE, PORT_COMMAND = 4001, 4002, 4003

STEP_SEC = 0.5         # Abstand der Statusabfragen nach einem Befehl
RESEND_STEPS = 4       # nach so vielen Abfragen den Befehl wiederholen (UDP kann verloren gehen)
COMMAND_TIMEOUT = 10   # danach gilt der Befehl als gescheitert (restapi: nack nach 30 s)
OFFLINE_POLLS = 3      # so viele unbeantwortete Abfragen, dann offline

log = logging.getLogger("bridge")


class Lamp:
    def __init__(self, device, sku, ip, mac):
        # Meldungen muessen auf shelly.../events/rpc kommen, sonst nimmt die restapi sie nicht an
        self.name = f"shellygovee{sku.lower()}-{device.replace(':', '').lower()}"
        self.id = mac  # iot_device.id
        self.device = device
        self.sku = sku
        self.ip = ip
        self.on = None          # letzter von der Lampe gemeldeter Zustand
        self.published = None   # letzter per MQTT gemeldeter Zustand
        self.online = False
        self.missed = 0
        self.next_poll = 0.0
        self.next_full = 0.0
        self.target = None      # laufender Befehl: True/False
        self.deadline = 0.0
        self.next_step = 0.0
        self.step = 0
        self.answered = False   # hat die Lampe seit dem Befehl geantwortet?


class Bridge:
    def __init__(self, config):
        self.poll_sec = config.getfloat("govee", "poll_sec", fallback=10)
        self.scan_sec = config.getfloat("govee", "scan_sec", fallback=60)
        self.full_sec = config.getfloat("govee", "full_status_sec", fallback=300)
        if min(self.poll_sec, self.scan_sec, self.full_sec) < 1:
            raise ValueError("poll_sec, scan_sec und full_status_sec muessen mindestens 1 sein")
        self.ssid = config.get("govee", "ssid", fallback="")
        self.scan_ips = _list(config.get("govee", "scan_ips", fallback=""))
        self.ignore = {name.upper() for name in _list(config.get("govee", "ignore", fallback=""))}
        self.no_mac = set()         # Lampen ohne MAC, nur einmal melden
        self.bind_ip = config.get("govee", "bind_ip", fallback="").strip()

        self.lamps = {}             # Govee-Geraete-ID -> Lamp
        self.events = queue.Queue() # aus dem MQTT-Thread; alles andere laeuft im Hauptthread
        self.connected = False
        self.running = True
        self.next_scan = 0.0
        self.sock = self._open_socket()
        self.client = self._create_client(config)

    # --- Aufbau -----------------------------------------------------------

    def _open_socket(self):
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        # ohne SO_REUSEADDR: ein zweiter Dienst auf 4002 soll auffallen
        sock.bind((self.bind_ip, PORT_RECEIVE))
        sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 2)
        if self.bind_ip:
            sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(self.bind_ip))
        sock.settimeout(0.05)
        return sock

    def _create_client(self, config):
        client_id = config.get("mqtt", "client_id", fallback="govee-shelly-bridge")
        # clean session: Befehle, die waehrend einer Trennung kamen, werden nicht nachgeholt
        if hasattr(mqtt, "CallbackAPIVersion"):  # paho-mqtt 2.x
            with warnings.catch_warnings():  # VERSION1 passt zu 1.x und 2.x, meldet aber "deprecated"
                warnings.simplefilter("ignore", DeprecationWarning)
                client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION1, client_id=client_id, clean_session=True)
        else:
            client = mqtt.Client(client_id=client_id, clean_session=True)

        user = config.get("mqtt", "username", fallback="")
        if user:
            client.username_pw_set(user, config.get("mqtt", "password", fallback=""))
        tls = config.getboolean("mqtt", "tls", fallback=False)
        if tls:
            client.tls_set(ca_certs=config.get("mqtt", "ca_file", fallback="") or None)
        client.on_connect = lambda _c, _u, _f, rc: self.events.put(("connect", rc))
        client.on_disconnect = lambda _c, _u, rc: self.events.put(("disconnect", rc))
        client.on_message = lambda _c, _u, msg: self.events.put(("message", msg))
        client.reconnect_delay_set(1, 60)
        port = config.getint("mqtt", "port", fallback=8883 if tls else 1883)
        client.connect_async(config.get("mqtt", "host"), port, keepalive=30)
        return client

    # --- Hauptschleife ----------------------------------------------------

    def run(self):
        self.client.loop_start()
        try:
            while self.running:
                self._handle_events()
                self._receive_udp()
                now = time.monotonic()
                if now >= self.next_scan:
                    self.next_scan = now + self.scan_sec
                    self._scan()
                for lamp in self.lamps.values():
                    self._work(lamp, now)
        finally:
            for lamp in self.lamps.values():
                info = self._publish(f"{lamp.name}/online", "false", retain=True)
                if info is not None:
                    try:
                        info.wait_for_publish(1)
                    except (RuntimeError, ValueError):
                        pass
            self.client.disconnect()
            self.client.loop_stop()
            self.sock.close()

    def _handle_events(self):
        while True:
            try:
                kind, value = self.events.get_nowait()
            except queue.Empty:
                return
            if kind == "connect":
                self.connected = value == 0
                if not self.connected:
                    log.error("MQTT-Anmeldung abgelehnt: %s", mqtt.connack_string(value))
                    continue
                log.info("Mit dem MQTT-Broker verbunden")
                for lamp in self.lamps.values():
                    self._announce(lamp)
            elif kind == "disconnect":
                if self.connected:
                    log.warning("MQTT-Verbindung getrennt (%s), neuer Versuch laeuft", value)
                self.connected = False
            else:
                self._on_message(value)

    def _work(self, lamp, now):
        if lamp.target is not None:
            if now >= lamp.deadline:
                log.error("%s: Lampe hat '%s' nicht bestaetigt", lamp.id, _text(lamp.target))
                lamp.target = None
                if lamp.answered:
                    self._publish_output(lamp)  # tatsaechlicher Zustand; ohne Antwort nichts behaupten
            elif now >= lamp.next_step:
                if lamp.step % RESEND_STEPS == 0:
                    self._send(lamp.ip, PORT_COMMAND, "turn", {"value": int(lamp.target)})
                else:
                    self._send(lamp.ip, PORT_COMMAND, "devStatus", {})
                lamp.step += 1
                lamp.next_step = now + STEP_SEC
            return

        if now >= lamp.next_poll:
            lamp.next_poll = now + self.poll_sec
            if lamp.missed >= OFFLINE_POLLS and lamp.online:
                lamp.online = False
                log.warning("%s: Lampe %s antwortet nicht mehr", lamp.id, lamp.ip)
                self._publish(f"{lamp.name}/online", "false", retain=True)
            lamp.missed += 1
            self._send(lamp.ip, PORT_COMMAND, "devStatus", {})
        # haelt last_scan_on in iot_device aktuell, aber nur solange die Lampe antwortet
        if lamp.online and lamp.on is not None and now >= lamp.next_full:
            self._publish_full(lamp)

    # --- Govee ------------------------------------------------------------

    def _send(self, ip, port, cmd, data):
        try:
            self.sock.sendto(json.dumps({"msg": {"cmd": cmd, "data": data}}).encode(), (ip, port))
            log.debug("UDP -> %s:%s %s %s", ip, port, cmd, data)
        except OSError as err:
            log.warning("Senden an %s fehlgeschlagen: %s", ip, err)

    def _scan(self):
        for ip in [MULTICAST_IP] + self.scan_ips:
            self._send(ip, PORT_SCAN, "scan", {"account_topic": "reserve"})

    def _receive_udp(self):
        for _ in range(50):  # danach kommen wieder Befehle und Zeitablaeufe dran
            try:
                raw, (ip, _port) = self.sock.recvfrom(8192)
            except socket.timeout:
                return
            except OSError as err:
                log.warning("UDP-Empfang: %s", err)
                return
            log.debug("UDP <- %s %s", ip, raw)
            try:
                msg = json.loads(raw)["msg"]
                cmd, data = msg["cmd"], msg["data"]
            except (ValueError, KeyError, TypeError):
                continue
            if not isinstance(data, dict):
                continue
            if cmd == "scan":
                self._found(ip, data)
            elif cmd == "devStatus" and data.get("onOff") in (0, 1):
                for lamp in self.lamps.values():
                    if lamp.ip == ip:
                        self._status(lamp, data["onOff"] == 1)

    def _found(self, ip, data):
        device, sku = str(data.get("device", "")).upper(), str(data.get("sku", ""))
        if not re.fullmatch(r"([0-9A-F]{2}:){5,7}[0-9A-F]{2}", device) or not re.fullmatch(r"[0-9A-Za-z]{1,20}", sku):
            return
        if device in self.ignore or sku.upper() in self.ignore:
            return
        lamp = self.lamps.get(device)
        if lamp is None:
            mac = _read_mac(ip)
            if mac is None:  # beim naechsten Scan neuer Versuch
                if device not in self.no_mac:
                    self.no_mac.add(device)
                    log.warning("Lampe %s (%s): keine MAC in der ARP-Tabelle, steht sie im selben Netz?", device, ip)
                return
            lamp = self.lamps[device] = Lamp(device, sku, ip, mac)
            log.info("Lampe gefunden: %s (Govee-ID %s, %s, %s)", lamp.id, device, sku, ip)
            self._announce(lamp)
        elif lamp.ip != ip:
            log.info("%s: neue IP %s (bisher %s)", lamp.id, ip, lamp.ip)
            lamp.ip = ip
            lamp.next_poll = lamp.next_full = 0.0

    def _status(self, lamp, on):
        lamp.missed = 0
        lamp.on = on
        lamp.answered = True
        if not lamp.online:
            lamp.online = True
            log.info("%s: Lampe ist erreichbar", lamp.id)
            self._publish(f"{lamp.name}/online", "true", retain=True)
            lamp.next_full = 0.0
        if lamp.target is not None:
            if on != lamp.target:
                return  # noch der alte Zustand, weiter abfragen
            log.info("%s: '%s' bestaetigt", lamp.id, _text(on))
            lamp.target = None
            lamp.next_poll = time.monotonic() + 2  # einmal nachpruefen
            self._publish_output(lamp)
        elif on != lamp.published:
            self._publish_output(lamp)

    # --- Shelly -----------------------------------------------------------

    def _announce(self, lamp):
        """Nach Verbindungsaufbau oder neu gefundener Lampe."""
        if not self.connected:
            return
        self.client.subscribe(f"{lamp.id}/rpc", qos=1)
        self._publish(f"{lamp.name}/online", _bool(lamp.online), retain=True)
        lamp.next_full = 0.0

    def _publish(self, topic, payload, retain=False):
        if not self.connected:
            return None  # nach dem Verbinden wird der ganze Status neu gesendet
        if not isinstance(payload, str):
            payload = json.dumps(payload)
        log.debug("MQTT -> %s %s", topic, payload)
        return self.client.publish(topic, payload, qos=1, retain=retain)

    def _notify(self, lamp, method, status):
        params = {"ts": round(time.time(), 2), **status}
        self._publish(f"{lamp.name}/events/rpc",
                      {"src": lamp.id, "dst": f"{lamp.name}/events", "method": method, "params": params})

    def _publish_output(self, lamp):
        if self.connected:
            lamp.published = lamp.on
        self._notify(lamp, "NotifyStatus", {"switch:0": {"id": 0, "output": lamp.on, "source": "MQTT"}})

    def _publish_full(self, lamp):
        if not self.connected:
            return
        lamp.next_full = time.monotonic() + self.full_sec
        lamp.published = lamp.on
        self._notify(lamp, "NotifyFullStatus", self._full_status(lamp))

    def _full_status(self, lamp):
        # rssi liefert die LAN-API nicht, die restapi braucht aber eine Zahl: 0 = unbekannt
        return {"switch:0": {"id": 0, "output": lamp.on, "source": "MQTT"},
                "wifi": {"sta_ip": lamp.ip, "status": "got ip", "ssid": self.ssid, "rssi": 0}}

    def _on_message(self, msg):
        log.debug("MQTT <- %s %s", msg.topic, msg.payload)
        if msg.retain:
            log.warning("Gespeicherter (retained) Befehl auf %s wird uebergangen", msg.topic)
            return
        lamp = next((lamp for lamp in self.lamps.values() if msg.topic == f"{lamp.id}/rpc"), None)
        try:
            request = json.loads(msg.payload)
        except ValueError:
            log.warning("Kein gueltiges JSON auf %s", msg.topic)
            return
        if lamp is None or not isinstance(request, dict) or "method" not in request:
            return

        answer = {"id": request.get("id"), "src": lamp.id, "dst": request.get("src")}
        try:
            answer["result"] = self._rpc(lamp, request["method"], request.get("params"))
        except ValueError as err:
            log.warning("%s: %s", lamp.id, err)
            answer["error"] = {"code": -103, "message": str(err)}
        src = request.get("src")
        if isinstance(src, str) and src and not re.search(r"[+#\x00]", src):
            self._publish(f"{src}/rpc", answer)

    def _rpc(self, lamp, method, params):
        params = params if isinstance(params, dict) else {}
        if method in ("Switch.Set", "Switch.Toggle", "Switch.GetStatus"):
            channel = params.get("id")
            if isinstance(channel, bool) or channel != 0:
                raise ValueError(f"{method}: es gibt nur Kanal 0")
        if method == "Switch.GetStatus":
            return {"id": 0, "output": lamp.on, "source": "MQTT"}
        if method == "Shelly.GetStatus":
            return self._full_status(lamp)
        if method == "Switch.Toggle":
            current = lamp.on if lamp.target is None else lamp.target
            if current is None:
                raise ValueError("Zustand der Lampe ist noch unbekannt")
            return self._switch(lamp, not current)
        if method == "Switch.Set":
            if not isinstance(params.get("on"), bool):
                raise ValueError("Switch.Set: 'on' muss true oder false sein")
            return self._switch(lamp, params["on"])
        raise ValueError(f"Methode {method} wird nicht unterstuetzt")

    def _switch(self, lamp, on):
        now = time.monotonic()
        log.info("%s: Befehl '%s'", lamp.id, _text(on))
        lamp.target, lamp.step, lamp.next_step, lamp.deadline = on, 0, now, now + COMMAND_TIMEOUT
        lamp.answered = False
        return {"was_on": lamp.on}


def _read_mac(ip):
    """MAC zur IP aus der ARP-Tabelle (Linux), geschrieben wie in iot_device, oder None."""
    with open(ARP_TABLE, encoding="ascii") as file:
        for line in file.readlines()[1:]:
            fields = line.split()  # IP, Typ, Flags, MAC, Maske, Schnittstelle
            if len(fields) >= 4 and fields[0] == ip and fields[3] != "00:00:00:00:00:00":
                return fields[3].upper()
    return None


def _list(text):
    return [part.strip() for part in text.split(",") if part.strip()]


def _text(on):
    return "an" if on else "aus"


def _bool(value):
    return "true" if value else "false"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("-c", "--config", default="/etc/govee-shelly-bridge.conf")
    parser.add_argument("--debug", action="store_true", help="alle Pakete protokollieren")
    args = parser.parse_args()
    logging.basicConfig(level=logging.DEBUG if args.debug else logging.INFO, format="%(levelname)s %(message)s")

    config = configparser.ConfigParser(interpolation=None)  # % im Passwort ist erlaubt
    try:
        with open(args.config, encoding="utf-8") as file:
            config.read_file(file)
        bridge = Bridge(config)
    except (OSError, ValueError, configparser.Error) as err:
        sys.exit(f"Start nicht moeglich: {err}")

    def stop(_signal, _frame):
        bridge.running = False
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    bridge.run()


if __name__ == "__main__":
    main()
