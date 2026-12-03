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
        device.address.value=wlan['sta_ip']
        device.network_rssi.value=wlan['rssi']
        device.network_ssid.value=wlan['ssid']

    api.db.update(device)
