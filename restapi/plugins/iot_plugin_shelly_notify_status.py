import datetime

from shared.model import iot_device, iot_device_channel

#
# mqtt_message iot_shelly_events: status of a Shelly device (NotifyStatus,
# Shelly.GetStatus, Shelly.CheckForUpdate). Creates the device if needed and
# stores address, wifi, version and switch channels.
#

def _validate(params):
    if 'data' not in params:
        return False
    if 'src' not in params['data']:
        return False

    return True

# Without a wifi connection (Shelly Pro on ethernet, or wifi just lost) the wifi
# status has no rssi and no address. On ethernet the address comes from eth,
# without any address the stored values stay as they are.
def _set_network(device, wlan, eth):
    if wlan.get('sta_ip'):
        device.address.value=wlan['sta_ip']
        if wlan.get('rssi') is not None:
            device.network_rssi.value=wlan['rssi']
        if wlan.get('ssid') is not None:
            device.network_ssid.value=wlan['ssid']
    elif eth and eth.get('ip'):
        device.address.value=eth['ip']
        device.network_rssi.value=0
        device.network_ssid.value=""

def execute(context, plugin_context, params, api):
    if not _validate(params):
        api.log.warning(f"Missings params {params}")
        return

    data=params['data']
    src=data['src']
    id=data.get('id', "")

    device=api.db.objects(iot_device).select().where(iot_device.id==src).to_entity()
    if device==None:
        device=iot_device()
        device.id.value=src
        device.name.value=src
        device.vendor_id.value="shelly"
        device.address.value="0.0.0.0"
        api.db.insert(device)

    wlan=None
    version=None
    version_available=None
    shelly_params={}

    if 'params' in data:
        if 'wifi' in data['params']:
            wlan=data['params']['wifi']
            shelly_params=data['params']

    if 'result' in data:
        if 'wifi' in data['result']:
            wlan=data['result']['wifi']
            shelly_params=data['result']

        if 'ver' in data['result']:
            version=data['result']['ver']

        if id=='Shelly.CheckForUpdate' and 'stable' in data['result']:
            version_available=data['result']['stable']['version']

    for key, switch in shelly_params.items():
        if not str(key).startswith("switch"):
            continue

        channel_id=str(key).split(":")[1]

        channel=api.db.objects(iot_device_channel).select().where(iot_device_channel.device_id==src) \
            .where(iot_device_channel.channel==channel_id).to_entity()
        if channel==None:
            channel=iot_device_channel()
            channel.device_id.value=src
            channel.channel.value=channel_id
            channel.name.value="<new>"
            channel.channel_value.value=switch['output']
            api.db.insert(channel)
        else:
            channel.channel_value.value=switch['output']
            api.db.update(channel)

    device.version_available.value=version_available
    device.last_scan_on.value=datetime.datetime.now()

    if version!=None:
        device.version.value=version

    if wlan!=None:
        _set_network(device, wlan, shelly_params.get('eth'))

    api.db.update(device)
