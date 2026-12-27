#
# Smart home dashboard for the restapi (see README.md).
#
#   browser <- SSE  <- this app <- MQTT <- restapi   (feedback, buttons, sensors)
#   browser -> POST -> this app -> PUT  -> restapi   (target value)
#
# Runs with exactly one worker process, the state is kept in memory:
#   gunicorn --workers 1 --threads 40 --bind 0.0.0.0:5080 "app:create_app()"
#
import ipaddress
import json
import logging
import os
import queue
import time

from flask import Flask, Response, abort, jsonify, render_template, request

from mqtt_listener import MqttListener
from restapi_client import Refresher, RestApiClient, RestApiError, Watcher, WidgetRefresher
from store import Store, WORDS

logger=logging.getLogger(__name__)

MAX_STREAMS=30
KEEPALIVE_SEC=20


def read_config():
    path=os.environ.get('DASHBOARD_CONFIG') or os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")
    with open(path, encoding="utf-8") as file:
        return json.load(file)

def create_app(config=None, start=True, store=None, client=None, watcher=None):
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(name)s %(levelname)s - %(message)s')
    config=config or read_config()
    store=store or Store()
    client=client or RestApiClient(config['restapi']['url'], config['restapi']['apikey'])
    listener=MqttListener(config['mqtt'], config['instance'], store)
    watcher=watcher or Watcher(client, store, listener.hint)
    networks=[ipaddress.ip_network(network) for network in config['allowed_networks']]
    hosts={host.lower() for host in config.get('allowed_hosts', [])} | {'localhost'}
    layout={"rooms": config.get('rooms', {}), "header": config.get('header', []),
        "smoke_max_age_min": config.get('smoke_max_age_min', 120)}

    app=Flask(__name__)
    app.config['MAX_CONTENT_LENGTH']=4096

    if start:
        extra=set()
        for item in layout['header']:
            extra.update(item['sensors'])
        for room in layout['rooms'].values():
            extra.update(room.values())
        Refresher(client, store, extra, config['restapi'].get('refresh_sec', 60)).start()
        WidgetRefresher(client, store, config['restapi'].get('widgets_refresh_sec', 900)).start()
        listener.start()

    # There is no login: only clients of the home network, and only with an IP
    # address or a known name as host (a foreign web site cannot use DNS
    # rebinding to get here)
    @app.before_request
    def check_client():
        address=ipaddress.ip_address((request.remote_addr or '0.0.0.0').split('%')[0])
        address=getattr(address, 'ipv4_mapped', None) or address
        if not any(address in network for network in networks):
            abort(403)
        host=request.host.rsplit(':', 1)[0] if not request.host.endswith(']') else request.host
        host=host.strip('[]').lower()
        if host not in hosts:
            try:
                ipaddress.ip_address(host)
            except ValueError:
                abort(403, "Host is not in allowed_hosts")

    @app.after_request
    def add_headers(response):
        response.headers['Content-Security-Policy']="default-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
        response.headers['X-Content-Type-Options']="nosniff"
        response.headers['Referrer-Policy']="no-referrer"
        return response

    @app.get("/")
    def index():
        return render_template("index.html", layout=layout)

    @app.get("/healthz")
    def health():
        status=store.snapshot()['status']
        return jsonify(status), 200 if all(status[name] for name in ('mqtt', 'restapi', 'loaded')) else 503

    @app.get("/api/stream")
    def stream():
        subscriber=store.subscribe(MAX_STREAMS)
        if subscriber==None:
            abort(503, "Too many streams")

        def generate():
            try:
                while store.is_subscribed(subscriber):
                    try:
                        event, data=subscriber.get(timeout=KEEPALIVE_SEC)
                        yield f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"
                    except queue.Empty:
                        yield ": keepalive\n\n"
            finally:
                store.unsubscribe(subscriber)

        response=Response(generate(), mimetype="text/event-stream")
        response.headers['Cache-Control']="no-cache"
        response.headers['X-Accel-Buffering']="no"
        return response

    # The own header makes the browser ask first (CORS preflight), so another
    # web site cannot switch anything
    @app.post("/api/datapoint/<int:datapoint_id>")
    def set_datapoint(datapoint_id):
        if request.headers.get('X-Dashboard')!='1' or not request.is_json:
            abort(400)
        body=request.get_json()
        value=body.get('value') if isinstance(body, dict) else None
        if value not in ('on', 'off'):
            return jsonify({"error": "value must be on or off"}), 400
        datapoint=store.get_datapoint(datapoint_id)
        if datapoint==None or datapoint['capability']!='switch':
            return jsonify({"error": "Datenpunkt nicht gefunden oder nicht schaltbar"}), 404

        source=f"PUT iot_datapoint/{datapoint_id}"
        store.add_feed(datapoint['name'], f"Soll {WORDS[value]} gesendet", source, "command")
        started=time.monotonic()
        try:
            client.set_target(datapoint_id, value)
        except RestApiError as err:
            logger.error(f"Datapoint {datapoint_id}: {err}")
            store.add_feed(datapoint['name'], "Befehl nicht angenommen", source, "nack")
            return jsonify({"error": "restapi hat den Befehl nicht angenommen"}), 502
        watcher.watch(datapoint_id, started)
        return jsonify({"ok": True})

    return app
