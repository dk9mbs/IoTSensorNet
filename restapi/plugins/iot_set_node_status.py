import datetime

#
# before iot_log/insert: the node must be registered and active (status_id 10).
# Sets last_heard_on and ip_address and passes node_id on in params['data'].
#

def _validate(params):
    if 'data' not in params:
        return False
    for name in ['node_name', 'ip_address', 'source_id']:
        if name not in params['data']:
            return False

    return True

def execute(context, plugin_context, params, api):
    if not _validate(params):
        api.log.warning(f"Missings params")
        return

    node_name=params['data']['node_name']['value']
    ip_address=params['data']['ip_address']['value']
    now=datetime.datetime.now()

    fetch=f"""
    <restapi type="select">
        <table name="iot_node" alias="n"/>
        <select>
            <field name="id" table_alias="n"/>
        </select>
        <filter>
            <condition field="name" value="{api.db.escape(node_name)}" operator="="/>
            <condition field="status_id" value="10" operator="="/>
        </filter>
    </restapi>
    """
    rs=api.db.fetchxml(fetch, fetch_mode=1, run_as_system=True)
    if rs.get_eof():
        _add_log_item(api, "Node not found", f"Node {node_name} not registered in iot_node or deactivated", node_name, 100)
        raise Exception(f"Node not registered or deactivated: {node_name}")

    node_id=rs.get_result()['id']
    rs.close()
    params['data']['node_id']={"value": node_id, "value_old": None}

    fetch=f"""
    <restapi type="update">
        <table name="iot_node"/>
        <fields>
            <field name="last_heard_on" value="{api.db.escape(now)}"/>
            <field name="ip_address" value="{api.db.escape(ip_address)}"/>
        </fields>
        <filter>
            <condition field="id" value="{api.db.escape(node_id)}"/>
        </filter>
    </restapi>
    """
    api.db.fetchxml(fetch, run_as_system=True)

def _add_log_item(api, name, message, node_name, source_id):
    fetch=f"""
    <restapi type="insert">
        <table name="iot_log"/>
        <fields>
            <field name="source_id" value="{api.db.escape(source_id)}"/>
            <field name="name" value="{api.db.escape(name)}"/>
            <field name="message" value="{api.db.escape(message)}"/>
            <field name="node_name" value="{api.db.escape(node_name)}"/>
        </fields>
    </restapi>
    """
    api.db.fetchxml(fetch, run_as_system=True)
