from shared.model import iot_device, iot_device_routing

#
# render_portal_content iot_demo: devices for the dashboard tiles.
#

def execute(context, plugin_context, params, api):
    if 'params' not in params:
        api.log.warning(f"Missings params {params}")
        return

    items=[]
    routing_list=api.db.objects(iot_device_routing).select().where(iot_device_routing.show_dashboard==-1).to_list()
    for routing in routing_list:
        device=api.db.objects(iot_device).select().where(iot_device.id==routing.external_device_id.value).to_entity()

        if device!=None:
            icon=device.icon.value
        else:
            icon=""

        item={"_type":"device", "description":routing.description.value,
            "internal_device_id":routing.internal_device_id.value, "icon":icon}
        items.append(item)

    params['params']['iot_items']=items
