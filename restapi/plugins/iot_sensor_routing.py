import datetime

#
# before iot_sensor_data/insert: maps the external sensor id to the internal
# one (iot_sensor_routing). Creates a routing for unknown sensors and cancels
# the insert for disabled or unrouted sensors: the caller gets no error, but
# no value is stored with the external id.
#

# An unexpected error stops the insert too, otherwise the value would be
# stored with the external id.
def config():
    return {"raise_exception": True}

def _validate(params):
    if 'data' not in params:
        return False
    if 'sensor_value' not in params['data']:
        return False
    if 'sensor_id' not in params['data']:
        return False

    return True

def execute(context, plugin_context, params, api):
    if not _validate(params):
        api.log.warning(f"Missings params")
        return

    external_sensor_id=params['data']['sensor_id']['value']

    # check if exists a internal_sensor_id with the external id
    if _sensor_exists(api, external_sensor_id):
        internal_sensor_id=external_sensor_id
    else:
        internal_sensor_id=None

    rs=_read_routing_by_external(api, external_sensor_id)

    if rs.get_eof():
        _create_routing(api, internal_sensor_id, external_sensor_id)
    else:
        if rs.get_result()['status_id']==20:
            _add_log_item(api, "Sensor disabled", f"External_sensor_id: {external_sensor_id} was disabled", 100)
            api.log.info(f"External sensor {external_sensor_id} is disabled, value not stored")
            api.process.cancel()
            return

        internal_sensor_id=rs.get_result()['internal_sensor_id']

        _set_last_value_on(api, external_sensor_id)

    api.log.info(f"external_sensor_id: {external_sensor_id} internal_sensor_id: {internal_sensor_id}")

    if internal_sensor_id==None or internal_sensor_id=="":
        _add_log_item(api, "Sensor not routed", f"No routing found for external_sensor_id: {external_sensor_id} ", 100)
        api.log.info(f"Sensor not registered: {external_sensor_id}, value not stored")
        api.process.cancel()
        return

    params['data']['sensor_id']['value']=internal_sensor_id


def _sensor_exists(api, sensor_id):
    rs=api.db.by_alias("iot_sensor", id=sensor_id, type="select", fetch_mode=1, run_as_system=True)
    return not rs.get_eof()

def _read_routing_by_external(api, external_sensor_id):
    fetch=f"""
    <restapi type="select">
        <table name="iot_sensor_routing" alias="sr"/>
        <select>
            <field name="internal_sensor_id" table_alias="sr" />
            <field name="status_id" table_alias="sr" />
        </select>
        <filter type="and">
            <condition field="external_sensor_id" value="{api.db.escape(external_sensor_id)}" operator="=" />
        </filter>
    </restapi>
    """
    return api.db.fetchxml(fetch, fetch_mode=1, run_as_system=True)

def _create_routing(api, internal_sensor_id, external_sensor_id):
    now=datetime.datetime.now()

    fetch=f"""
    <restapi type="insert">
        <table name="iot_sensor_routing"/>
        <fields>
            <field name="internal_sensor_id" value="{api.db.escape(internal_sensor_id)}" />
            <field name="external_sensor_id" value="{api.db.escape(external_sensor_id)}" />
            <field name="description" value="auto generated" />
            <field name="last_value_on" value="{api.db.escape(now)}" />
            <field name="status_id" value="0" />
        </fields>
    </restapi>
    """
    api.db.fetchxml(fetch, run_as_system=True)

def _set_last_value_on(api, external_sensor_id):
    now=datetime.datetime.now()

    fetch=f"""
    <restapi type="update">
        <table name="iot_sensor_routing"/>
        <fields>
            <field name="last_value_on" value="{api.db.escape(now)}" />
        </fields>
        <filter type="and">
            <condition field="external_sensor_id" value="{api.db.escape(external_sensor_id)}" operator="=" />
         </filter>
    </restapi>
    """
    api.db.fetchxml(fetch, run_as_system=True)


def _add_log_item(api, name, message, source_id):
    fetch=f"""
    <restapi type="insert">
        <table name="iot_log"/>
        <fields>
            <field name="source_id" value="{api.db.escape(source_id)}"/>
            <field name="name" value="{api.db.escape(name)}"/>
            <field name="message" value="{api.db.escape(message)}"/>
        </fields>
    </restapi>
    """
    api.db.fetchxml(fetch, run_as_system=True)
