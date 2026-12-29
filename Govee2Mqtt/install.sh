#!/usr/bin/env bash
#
# Installiert oder aktualisiert Govee2Mqtt als systemd-Dienst (Debian/Ubuntu).
#
#   sudo ./install.sh
#
# Beim ersten Mal werden die Broker-Daten abgefragt. Eine vorhandene
# /etc/govee2mqtt.conf bleibt unveraendert, ein erneuter Aufruf ist also ein Update.
#
set -euo pipefail
umask 022

APP_DIR=/opt/govee2mqtt
CONF=/etc/govee2mqtt.conf
UNIT=/etc/systemd/system/govee2mqtt.service

fail() { echo "FEHLER: $*" >&2; exit 1; }
step() { echo "==> $*"; }

cd "$(dirname "$(readlink -f "$0")")"

[ "$(id -u)" -eq 0 ] || fail "Bitte mit sudo starten: sudo ./install.sh"
command -v systemctl >/dev/null || fail "systemd wird benoetigt"
version=$(systemctl --version | awk 'NR==1 {print $2}')
version=${version%%[!0-9]*}
[ "${version:-0}" -ge 247 ] || fail "systemd 247 oder neuer wird benoetigt (Debian 11), gefunden: ${version:-unbekannt}"
for file in govee2mqtt.py govee2mqtt.service govee2mqtt.conf.example requirements.txt; do
    [ -f "$file" ] || fail "$file fehlt, das Skript muss im Ordner Govee2Mqtt liegen"
done

# --- Broker-Daten abfragen, bevor etwas veraendert wird ---------------------
new_conf=no
if [ ! -e "$CONF" ]; then
    [ -t 0 ] || fail "$CONF fehlt. Datei anlegen (Vorlage: govee2mqtt.conf.example) oder das Skript in einem Terminal starten"
    new_conf=yes
    echo "Daten des MQTT-Brokers (Profil \"smarthome\" der restapi)"
    read -r -p "  Host: " MQTT_HOST
    [ -n "$MQTT_HOST" ] || fail "Ohne Host geht es nicht"
    read -r -p "  TLS verwenden? [j/N]: " answer
    case "$answer" in [jJyY]*) MQTT_TLS=yes; port=8883 ;; *) MQTT_TLS=no; port=1883 ;; esac
    read -r -p "  Port [$port]: " MQTT_PORT
    MQTT_PORT=${MQTT_PORT:-$port}
    case "$MQTT_PORT" in *[!0-9]*) fail "Ungueltiger Port: $MQTT_PORT" ;; esac
    read -r -p "  Benutzer: " MQTT_USER
    IFS= read -r -s -p "  Passwort: " MQTT_PASSWORD
    echo
    export MQTT_HOST MQTT_TLS MQTT_PORT MQTT_USER MQTT_PASSWORD
fi

# --- Programm ---------------------------------------------------------------
if ! python3 -c 'import venv, ensurepip' 2>/dev/null; then
    command -v apt-get >/dev/null || fail "Python 3 mit venv fehlt, bitte von Hand installieren"
    step "Installiere python3-venv"
    apt-get update -qq
    apt-get install -y -qq python3-venv
fi

step "Kopiere das Programm nach $APP_DIR"
install -D -m 755 govee2mqtt.py "$APP_DIR/govee2mqtt.py"
install -m 644 requirements.txt "$APP_DIR/requirements.txt"

step "Richte $APP_DIR/.venv ein"
python3 -m venv "$APP_DIR/.venv"
"$APP_DIR/.venv/bin/python" -m pip install --quiet --disable-pip-version-check -r "$APP_DIR/requirements.txt"

# --- Konfiguration ----------------------------------------------------------
if [ "$new_conf" = yes ]; then
    step "Lege $CONF an"
    tmp=$(mktemp "$CONF.XXXXXX")   # mktemp: nur fuer root lesbar
    trap 'rm -f "$tmp"' EXIT
    python3 - govee2mqtt.conf.example "$tmp" <<'PY'
import os
import re
import sys

text = open(sys.argv[1], encoding="utf-8").read()
for key, name in (("host", "HOST"), ("port", "PORT"), ("username", "USER"), ("password", "PASSWORD"), ("tls", "TLS")):
    line = f"{key} = {os.environ['MQTT_' + name]}"
    text, count = re.subn(rf"^{key} =.*$", lambda _match: line, text, count=1, flags=re.M)
    if count != 1:
        sys.exit(f"{key} fehlt in der Vorlage")
with open(sys.argv[2], "w", encoding="utf-8") as file:
    file.write(text)
PY
    mv "$tmp" "$CONF"
    trap - EXIT
    unset MQTT_PASSWORD
else
    step "$CONF ist vorhanden und bleibt unveraendert"
fi

# --- Dienst -----------------------------------------------------------------
step "Richte den Dienst ein"
install -m 644 govee2mqtt.service "$UNIT"
systemctl daemon-reload
systemctl enable --quiet govee2mqtt
systemctl restart govee2mqtt

sleep 5
echo
journalctl -u govee2mqtt -n 20 --no-pager -o cat || true
echo
systemctl is-active --quiet govee2mqtt || fail "Der Dienst laeuft nicht, siehe Meldungen oben"
echo "Fertig, der Dienst laeuft. Oben sollten der Broker und die Lampen stehen."
echo "Log ansehen: sudo journalctl -u govee2mqtt -f"
