from shared.model import iot_device, iot_device_attribute, iot_device_attribute_value

#
# Helper module (no execute()): status of a switch, used by the mqtt plugins
# iot_plugin_shelly_sub_switsh_set and iot_plugin_dk9mbs_sub_switsh_set.
#

#
# Publishes the status for the dashboard (retained) and stores it in
# iot_device_attribute_value (attribute "power" of vendor and class).
#
def set_power_status(api, internal_id, external_id, value, channel, vendor_id, class_id):
    payload=api.json.dumps({"internal_device_id": internal_id,
        "external_device_id": external_id,
        "value": value, "channel": channel})
    api.mqtt.publish(f"restapi/extension/iot/device/{internal_id}", payload, retain=True)

    device=api.db.objects(iot_device).select().where(iot_device.id==external_id).to_entity()
    if device==None:
        api.log.warning(f"Device not found in iot_device {external_id}")
        return

    device_attr=api.db.objects(iot_device_attribute).select().where(iot_device_attribute.name=="power") \
        .where(iot_device_attribute.vendor_id==vendor_id).where(iot_device_attribute.class_id==class_id).to_entity()
    if device_attr==None:
        raise Exception(f"iot_device_attribute not found: name:power vendor_id:{vendor_id} class_id:{class_id}")

    device_attr_val=api.db.objects(iot_device_attribute_value).select().where(iot_device_attribute_value.device_id==external_id) \
        .where(iot_device_attribute_value.device_attribute_id==device_attr.id.value).to_entity()

    if device_attr_val==None:
        device_attr_val=iot_device_attribute_value()
        device_attr_val.device_id.value=external_id
        device_attr_val.device_attribute_id.value=device_attr.id.value
        device_attr_val.value.value=value
        api.db.insert(device_attr_val)
    else:
        device_attr_val.value.value=value
        api.db.update(device_attr_val)
