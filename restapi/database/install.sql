DELETE FROM api_process_log WHERE event_handler_id IN (SELECT id FROM api_event_handler WHERE solution_id=10000);
DELETE FROM api_ui_app_nav_item WHERE solution_id=10000;
DELETE FROM api_ui_app WHERE solution_id=10000;
DELETE FROM api_table_view WHERE solution_id=10000;
DELETE FROM api_event_handler WHERE solution_id=10000;

INSERT IGNORE INTO api_solution(id,name) VALUES (10000, 'IoTSensorNet');

CREATE TABLE IF NOT EXISTS iot_location(
    id int NOT NULL AUTO_INCREMENT,
    name varchar(50) NOT NULL,
    local_gateway_url nvarchar(500) NULL COMMENT 'URL for iot Gateway',
    local_gateway_topic nvarchar(500) NULL COMMENT 'Topic for iot MQTT Gateway',
    local_gateway_protocol varchar(10) NOT NULL DEFAULT 'mqtt' COMMENT 'Protocol for messages',
    PRIMARY KEY(id),
    UNIQUE KEY(name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;

ALTER TABLE iot_location ADD COLUMN IF NOT EXISTS local_gateway_url nvarchar(500) NULL COMMENT 'URL for iot Gateway';
ALTER TABLE iot_location ADD COLUMN IF NOT EXISTS local_gateway_topic nvarchar(500) NULL COMMENT 'Topic for iot MQTT Gateway';
ALTER TABLE iot_location ADD COLUMN IF NOT EXISTS local_gateway_protocol varchar(10) NOT NULL DEFAULT 'mqtt' COMMENT 'Protocol for messages';

INSERT IGNORE INTO iot_location (id,name,local_gateway_url, local_gateway_topic) 
    VALUES (
        1,'DEFAULT','http://localhost:5001/$session_id$/$device$/$command$/$value$','/restapi/iot/local_gw'
        );

/* Etagen und Raeume (docs/iot-room.md) */
CREATE TABLE IF NOT EXISTS iot_floor(
    id varchar(20) NOT NULL COMMENT 'Short name, e.g. EG',
    name varchar(50) NOT NULL COMMENT 'Name, e.g. Erdgeschoss',
    level int NOT NULL DEFAULT '0' COMMENT 'Order of the floors from bottom to top',
    PRIMARY KEY(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;

INSERT IGNORE INTO iot_floor (id,name,level) VALUES ('KG','Keller',-1);
INSERT IGNORE INTO iot_floor (id,name,level) VALUES ('EG','Erdgeschoss',0);
INSERT IGNORE INTO iot_floor (id,name,level) VALUES ('OG','Obergeschoss',1);
INSERT IGNORE INTO iot_floor (id,name,level) VALUES ('DG','Dachgeschoss',2);
INSERT IGNORE INTO iot_floor (id,name,level) VALUES ('AUSSEN','Außen',99);

CREATE TABLE IF NOT EXISTS iot_room(
    id int NOT NULL AUTO_INCREMENT,
    name varchar(50) NOT NULL COMMENT 'Name, e.g. Wohnzimmer',
    location_id int NOT NULL DEFAULT '1' COMMENT 'Location references iot_location',
    floor_id varchar(20) NULL COMMENT 'Floor references iot_floor',
    created_on timestamp default CURRENT_TIMESTAMP NOT NULL,
    PRIMARY KEY(id),
    UNIQUE KEY(location_id, name),
    FOREIGN KEY(location_id) REFERENCES iot_location(id),
    FOREIGN KEY(floor_id) REFERENCES iot_floor(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;

/* System field of the restapi, otherwise only created by api_proc_prepare_api_tables() of the core install */
ALTER TABLE iot_floor ADD COLUMN IF NOT EXISTS sys_row_id varchar(50) NOT NULL DEFAULT UUID();
ALTER TABLE iot_floor ADD UNIQUE KEY IF NOT EXISTS unique_key_iot_floor_sys_row_id (sys_row_id);
ALTER TABLE iot_room ADD COLUMN IF NOT EXISTS sys_row_id varchar(50) NOT NULL DEFAULT UUID();
ALTER TABLE iot_room ADD UNIQUE KEY IF NOT EXISTS unique_key_iot_room_sys_row_id (sys_row_id);


/* Aktoren */
#DROP TABLE IF EXISTS iot_device_attribute_value;
#DROP TABLE IF EXISTS iot_device_attribute;
#DROP TABLE IF EXISTS iot_device_routing;
#DROP TABLE IF EXISTS iot_device;
#DROP TABLE IF EXISTS iot_device_categorie_class_mapping;
#DROP TABLE IF EXISTS iot_device_class;
#DROP TABLE IF EXISTS iot_device_vendor;
#DROP TABLE IF EXISTS iot_device_status;

CREATE TABLE IF NOT EXISTS iot_device_vendor(
    id nvarchar(50) NOT NULL,
    name nvarchar(50) NOT NULL,
    PRIMARY KEY(id)
)ENGINE=InnoDB DEFAULT CHARSET=utf8;

INSERT IGNORE INTO iot_device_vendor(id, name) VALUES ('tuya','Tuya');
INSERT IGNORE INTO iot_device_vendor(id, name) VALUES ('shelly','Shelly');
INSERT IGNORE INTO iot_device_vendor(id, name) VALUES ('govee','Govee');
INSERT IGNORE INTO iot_device_vendor(id, name) VALUES ('dk9mbs','DK9MBS Aktor Node');

CREATE TABLE IF NOT EXISTS iot_device_class(
    id nvarchar(50) NOT NULL,
    name nvarchar(50) NOT NULL,
    PRIMARY KEY(id)
)ENGINE=InnoDB DEFAULT CHARSET=utf8;

INSERT IGNORE INTO iot_device_class(id, name) VALUES ('Bulb','Bulb');
INSERT IGNORE INTO iot_device_class(id, name) VALUES ('Outlet','Wall outlet');
INSERT IGNORE INTO iot_device_class(id, name) VALUES ('shellyplus1','Shelly Relais, 1 Kanal 16A');
INSERT IGNORE INTO iot_device_class(id, name) VALUES ('dk9mbs_io_node','DK9MBS Aktor Node');

CREATE TABLE IF NOT EXISTS iot_device_status (
    id varchar(50) NOT NULL,
    name varchar(50) NOT NULL,
    PRIMARY KEY(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;

INSERT IGNORE INTO iot_device_status(id,name) VALUES ('new','New');
INSERT IGNORE INTO iot_device_status(id,name) VALUES ('active','Active');
INSERT IGNORE INTO iot_device_status(id,name) VALUES ('disabled','Disabled');

CREATE TABLE IF NOT EXISTS iot_device(
    id varchar(250) NOT NULL,
    name varchar(250) NOT NULL,
    product_id nvarchar(250) NULL,
    product_name nvarchar(250) NULL,
    address nvarchar(50) NOT NULL,
    host_name varchar(100) NULL COMMENT 'host name',
    mac varchar(100) NULL COMMENT 'mac address',
    local_key nvarchar(100) NULL,
    version nvarchar(50) NOT NULL DEFAULT '0',
    version_available varchar(50) NULL,
    class_id varchar(50) NULL,
    category varchar(50) NULL,
    vendor_id nvarchar(50) NOT NULL,
    status_id nvarchar(50) NOT NULL DEFAULT 'new',
    location_id int NOT NULL DEFAULT '1',
    icon nvarchar(250) NULL,
    created_on timestamp default CURRENT_TIMESTAMP NOT NULL,
    last_scan_on timestamp NULL,
    network_ssid varchar(250) NULL,
    network_rssi int NOT NULL DEFAULT '0',
    PRIMARY KEY(id),
    FOREIGN KEY(status_id) REFERENCES iot_device_status(id),
    FOREIGN KEY(class_id) REFERENCES iot_device_class(id),
    FOREIGN KEY(vendor_id) REFERENCES iot_device_vendor(id),
    FOREIGN KEY(location_id) REFERENCES iot_location(id)
)ENGINE=InnoDB DEFAULT CHARSET=utf8;

ALTER TABLE iot_device ADD COLUMN IF NOT EXISTS network_ssid varchar(250) NULL;
ALTER TABLE iot_device ADD COLUMN IF NOT EXISTS network_rssi int NOT NULL DEFAULT '0';
ALTER TABLE iot_device ADD COLUMN IF NOT EXISTS version_available varchar(50) NULL AFTER version;
ALTER TABLE iot_device ADD COLUMN IF NOT EXISTS mac varchar(100) NULL AFTER address;
ALTER TABLE iot_device ADD COLUMN IF NOT EXISTS host_name varchar(100) NULL AFTER address;
ALTER TABLE iot_device ADD COLUMN IF NOT EXISTS notify smallint NOT NULL DEFAULT '-1' COMMENT 'Notify in case of watchdog errors';
ALTER TABLE iot_device ADD COLUMN IF NOT EXISTS room_id int NULL COMMENT 'Room references iot_room';
ALTER TABLE iot_device ADD CONSTRAINT fk_iot_device_room_id FOREIGN KEY IF NOT EXISTS (room_id) REFERENCES iot_room (id);

CREATE TABLE IF NOT EXISTS iot_device_channel(
    id int NOT NULL AUTO_INCREMENT COMMENT 'Unique ID',
    name varchar(50) NOT NULL COMMENT 'Alias for the chanel',
    alias varchar(50) NULL COMMENT 'Alias for this channel',
    device_id varchar(250) NOT NULL COMMENT 'ID of the device',
    channel varchar(50) NOT NULL COMMENT 'Name of the device channel',
    channel_value varchar(50) NULL COMMENT 'Current value of the channel',
    PRIMARY KEY(id),
    FOREIGN KEY(device_id) REFERENCES iot_device(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;

ALTER TABLE iot_device_channel ADD COLUMN IF NOT EXISTS alias varchar(50) NULL  COMMENT 'Alias for this channel' AFTER name;


/* after iot_device and iot_device_channel (foreign keys) */
CREATE TABLE IF NOT EXISTS iot_device_log(
    id int NOT NULL AUTO_INCREMENT COMMENT 'Unique ID',
    device_id varchar(250) NOT NULL COMMENT '' COMMENT 'Device ID references to iot_device',
    channel varchar(50) NOT NULL DEFAULT '0' COMMENT 'Name/ID of the channel',
    channel_value varchar(50) NULL DEFAULT '0' COMMENT 'Value/Status',
    action_type varchar(50) NOT NULL DEFAULT 'NOACTION' COMMENT 'INPUT, SWITCH or NOTDEFINED',
    device_channel_id int NULL COMMENT '',
    message text NULL COMMENT 'Message if exists (JSON)',
    created_on timestamp default CURRENT_TIMESTAMP NOT NULL COMMENT '',
    PRIMARY KEY(id),
    FOREIGN KEY(device_id) REFERENCES iot_device(id),
    FOREIGN KEY(device_channel_id) REFERENCES iot_device_channel(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;

CREATE TABLE IF NOT EXISTS iot_device_categorie_class_mapping(
    id int NOT NULL AUTO_INCREMENT COMMENT '',
    category nvarchar(50) NOT NULL,
    class_id nvarchar(50) NOT NULL COMMENT '',
    vendor_id nvarchar(50) NOT NULL COMMENT '',
    PRIMARY KEY(id),
    UNIQUE KEY(category, class_id, vendor_id),
    FOREIGN KEY(class_id) REFERENCES iot_device_class(id),
    FOREIGN KEY(vendor_id) REFERENCES iot_device_vendor(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;

INSERT IGNORE iot_device_categorie_class_mapping (category, class_id, vendor_id) VALUES ('cz','Outlet','tuya');
INSERT IGNORE iot_device_categorie_class_mapping (category, class_id, vendor_id) VALUES ('dj','Bulb','tuya');

CREATE TABLE IF NOT EXISTS iot_device_routing(
    id int NOT NULL AUTO_INCREMENT COMMENT '',
    internal_device_id nvarchar(250) NOT NULL COMMENT '',
    external_device_id nvarchar(250) NOT NULL COMMENT '',
    description varchar(50) NULL COMMENT 'description for this assignment',
    show_dashboard smallint NOT NULL DEFAULT '-1' COMMENT 'Show on Dashboard',
    dashboard_pos smallint NOT NULL DEFAULT '100' COMMENT 'Position on Dashboard',
    created_on timestamp default CURRENT_TIMESTAMP NOT NULL,
    FOREIGN KEY(external_device_id) REFERENCES iot_device(id),
    PRIMARY KEY(id),
    UNIQUE KEY(internal_device_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;

ALTER TABLE iot_device_routing ADD COLUMN IF NOT EXISTS show_dashboard smallint NOT NULL DEFAULT '-1' COMMENT 'Show on Dashboard';
ALTER TABLE iot_device_routing ADD COLUMN IF NOT EXISTS dashboard_pos smallint NOT NULL DEFAULT '100' COMMENT 'Position on Dashboard';

CREATE TABLE IF NOT EXISTS iot_device_attribute(
    id int NOT NULL AUTO_INCREMENT COMMENT 'Unique key',
    name nvarchar(100) NOT NULL COMMENT 'Name of the internal status',
    vendor_id nvarchar(50) NOT NULL COMMENT 'Vendor',
    class_id nvarchar(50) NULL COMMENT 'Device Class',
    device_attribute_key nvarchar(250) NOT NULL COMMENT 'The device internal attribute',
    is_boolean smallint NOT NULL default '0' COMMENT '',
    created_on timestamp default CURRENT_TIMESTAMP NOT NULL COMMENT 'Created on',
    PRIMARY KEY(id),
    UNIQUE KEY(name, vendor_id, class_id),
    FOREIGN KEY(class_id) REFERENCES iot_device_class(id),
    FOREIGN KEY(vendor_id) REFERENCES iot_device_vendor(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;

INSERT IGNORE INTO iot_device_attribute (name, vendor_id,class_id, device_attribute_key, is_boolean) VALUES ('power','tuya','Bulb','20',-1);
INSERT IGNORE INTO iot_device_attribute (name, vendor_id,class_id, device_attribute_key, is_boolean) VALUES ('power','tuya','Outlet','1',-1);
INSERT IGNORE INTO iot_device_attribute (name, vendor_id,class_id, device_attribute_key, is_boolean) VALUES ('power','shelly','shellyplus1','on',-1);
INSERT IGNORE INTO iot_device_attribute (name, vendor_id,class_id, device_attribute_key, is_boolean) VALUES ('power','dk9mbs','dk9mbs_io_node','status',-1);

CREATE TABLE IF NOT EXISTS iot_device_attribute_value(
    id int NOT NULL AUTO_INCREMENT COMMENT '',
    device_id varchar(250) NOT NULL COMMENT '',
    device_attribute_id int NOT NULL COMMENT '',
    value varchar(250) NULL COMMENT '',
    created_on timestamp default CURRENT_TIMESTAMP NOT NULL COMMENT 'Created on',
    UNIQUE KEY(device_id, device_attribute_id),
    PRIMARY KEY(id),
    FOREIGN KEY(device_id) REFERENCES iot_device(id),
    FOREIGN KEY(device_attribute_id) REFERENCES iot_device_attribute(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;


/* Ende Aktoren */

CREATE TABLE IF NOT EXISTS iot_node_status(
    id int NOT NULL,
    name varchar(50) NOT NULL,
    PRIMARY KEY(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;

INSERT IGNORE INTO iot_node_status(id, name) VALUES (10,'Active');
INSERT IGNORE INTO iot_node_status(id, name) VALUES (20,'Disabled');

CREATE TABLE IF NOT EXISTS iot_node (
    id int NOT NULL AUTO_INCREMENT,
    name varchar(250) NOT NULL,
    last_error_code int NULL,
    ip_address varchar(50) NULL,
    last_heard_on timestamp NULL,
    status_id int NOT NULL DEFAULT '0',
    location_id int NULL,
    display_template text NULL,
    version varchar(50) NULL,
    define_onewire smallint NOT NULL default '-1',
    define_dht smallint NOT NULL default '0',
    define_dht_type varchar(10) NOT NULL default 'DHT11',
    define_lightness smallint NOT NULL default '0',
    define_rainfall smallint NOT NULL default '0',
    define_display smallint NOT NULL default '-1',
    define_mqtt smallint NOT NULL default '0',
    define_http smallint NOT NULL default '-1',
    define_https smallint NOT NULL default '-1',
    define_ota smallint NOT NULL default '-1',
    define_bmp smallint NOT NULL default '0',
    define_espnow_sub smallint NOT NULL default '0',
    define_espnow_pub smallint NOT NULL default '0',
    define_mlx90614 smallint NOT NULL default '0',
    PRIMARY KEY(id),
    FOREIGN KEY(status_id) REFERENCES iot_node_status(id),
    FOREIGN KEY(location_id) REFERENCES iot_location(id),
    UNIQUE KEY(name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;

ALTER TABLE iot_node ADD COLUMN IF NOT EXISTS location_id int NULL;
ALTER TABLE iot_node ADD COLUMN IF NOT EXISTS display_template text NULL;
ALTER TABLE iot_node ADD COLUMN IF NOT EXISTS version varchar(50) NULL AFTER display_template;
ALTER TABLE iot_node ADD COLUMN IF NOT EXISTS define_onewire smallint NOT NULL default '-1';
ALTER TABLE iot_node ADD COLUMN IF NOT EXISTS define_dht smallint NOT NULL default '0';
ALTER TABLE iot_node ADD COLUMN IF NOT EXISTS define_dht_type varchar(10) NOT NULL default 'DHT11';
ALTER TABLE iot_node ADD COLUMN IF NOT EXISTS define_lightness smallint NOT NULL default '0';
ALTER TABLE iot_node ADD COLUMN IF NOT EXISTS define_rainfall smallint NOT NULL default '0';
ALTER TABLE iot_node ADD COLUMN IF NOT EXISTS define_display smallint NOT NULL default '-1';
ALTER TABLE iot_node ADD COLUMN IF NOT EXISTS define_mqtt smallint NOT NULL default '0';
ALTER TABLE iot_node ADD COLUMN IF NOT EXISTS define_http smallint NOT NULL default '-1';
ALTER TABLE iot_node ADD COLUMN IF NOT EXISTS define_https smallint NOT NULL default '-1';
ALTER TABLE iot_node ADD COLUMN IF NOT EXISTS define_ota smallint NOT NULL default '-1';
ALTER TABLE iot_node ADD COLUMN IF NOT EXISTS define_bmp smallint NOT NULL default '0';
ALTER TABLE iot_node ADD COLUMN IF NOT EXISTS define_espnow_sub smallint NOT NULL default '0';
ALTER TABLE iot_node ADD COLUMN IF NOT EXISTS define_espnow_pub smallint NOT NULL default '0';
ALTER TABLE iot_node ADD COLUMN IF NOT EXISTS define_mlx90614 smallint NOT NULL default '0';
ALTER TABLE iot_node ADD CONSTRAINT  FOREIGN KEY IF NOT EXISTS (location_id) REFERENCES iot_location (id);

CREATE TABLE IF NOT EXISTS iot_sensor_data(
    id int NOT NULL AUTO_INCREMENT,
    sensor_id varchar(250) NOT NULL,
    sensor_namespace varchar(500) NOT NULL,
    sensor_value numeric(15,4) NOT NULL,
    created_on timestamp default CURRENT_TIMESTAMP NOT NULL,
    PRIMARY KEY(id),
    INDEX (sensor_id, created_on)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;

/*
Start Archiv
*/
CREATE TABLE IF NOT EXISTS iot_sensor_data_archiv(
    id int NOT NULL,
    sensor_id varchar(250) NOT NULL,
    sensor_namespace varchar(500) NOT NULL,
    sensor_value numeric(15,4) NOT NULL,
    created_on timestamp default CURRENT_TIMESTAMP NOT NULL,
    PRIMARY KEY(id),
    INDEX (sensor_id, created_on)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;

/*
Ende Archiv
*/

CREATE TABLE IF NOT EXISTS iot_sensor_type(
    id int NOT NULL,
    name varchar(50) NOT NULL,
    PRIMARY KEY(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;

INSERT IGNORE INTO iot_sensor_type (id, name) VALUES (1, 'DS 1820');
INSERT IGNORE INTO iot_sensor_type (id, name) VALUES (2, 'DHT 11');
INSERT IGNORE INTO iot_sensor_type (id, name) VALUES (3, 'DHT 22');
INSERT IGNORE INTO iot_sensor_type (id, name) VALUES (4, 'BMP180');
INSERT IGNORE INTO iot_sensor_type (id, name) VALUES (5, 'MLX 90614');
INSERT IGNORE INTO iot_sensor_type (id, name) VALUES (6, 'Taupunkt Berechnung');
INSERT IGNORE INTO iot_sensor_type (id, name) VALUES (7, 'DWD API');
INSERT IGNORE INTO iot_sensor_type (id, name) VALUES (8, 'Shelly BLE H&T');
INSERT IGNORE INTO iot_sensor_type (id, name) VALUES (10000001, 'X-Sense Rauchmelder');
INSERT IGNORE INTO iot_sensor_type (id, name) VALUES (10000003, 'X-Sense Kohlenmonoxidmelder');

CREATE TABLE IF NOT EXISTS iot_sensor (
    id varchar(250) NOT NULL COMMENT 'unique id',
    alias varchar(250) NOT NULL COMMENT 'sensor_id',
    description varchar(250) NOT NULL,
    last_value decimal(15,4) DEFAULT NULL,
    last_value_on datetime DEFAULT NULL,
    min_value decimal(15,4) NOT NULL DEFAULT 0.0000,
    max_value decimal(15,4) NOT NULL DEFAULT 0.0000,
    unit varchar(50) NOT NULL default 'unit',
    days_in_history int NOT NULL default '0' COMMENT 'auto delete in days',
    auto_delete_sensor_data smallint NOT NULL default '0' COMMENT '0=yes -1=no',
    watchdog_warning_sec int(11) DEFAULT NULL COMMENT 'Watchdog warnmeldungen wenn x sec. keine Nachricht',
    type_id int(11) DEFAULT NULL,
    notify smallint NOT NULL DEFAULT '-1' COMMENT 'Notify in case of watchdog errors',
    PRIMARY KEY(id),
    FOREIGN KEY (type_id) REFERENCES iot_sensor_type (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;

ALTER TABLE iot_sensor ADD COLUMN IF NOT EXISTS type_id int NULL;
ALTER TABLE iot_sensor ADD CONSTRAINT  FOREIGN KEY IF NOT EXISTS (type_id) REFERENCES iot_sensor_type (id);
ALTER TABLE iot_sensor ADD COLUMN IF NOT EXISTS notify smallint NOT NULL DEFAULT '-1' COMMENT 'Notify in case of watchdog errors';
ALTER TABLE iot_sensor ADD COLUMN IF NOT EXISTS store_min_interval_sec int NULL COMMENT 'Min. seconds between two values stored because of a change';
ALTER TABLE iot_sensor ADD COLUMN IF NOT EXISTS store_max_interval_sec int NULL COMMENT 'Heartbeat: store at the latest after x sec. NULL=no throttling';
ALTER TABLE iot_sensor ADD COLUMN IF NOT EXISTS store_deadband decimal(10,4) NULL COMMENT 'Min. change to store immediately. NULL or 0=heartbeat only';
ALTER TABLE iot_sensor ADD COLUMN IF NOT EXISTS store_last_value decimal(18,4) NULL COMMENT 'Last stored value (iot_sensor_throttle)';
ALTER TABLE iot_sensor ADD COLUMN IF NOT EXISTS store_last_on datetime NULL COMMENT 'Last stored on (iot_sensor_throttle)';
ALTER TABLE iot_sensor ADD COLUMN IF NOT EXISTS room_id int NULL COMMENT 'Room references iot_room';
ALTER TABLE iot_sensor ADD CONSTRAINT fk_iot_sensor_room_id FOREIGN KEY IF NOT EXISTS (room_id) REFERENCES iot_room (id);

CREATE TABLE IF NOT EXISTS iot_sensor_routing_status(
    id int NOT NULL,
    name varchar(50) NOT NULL,
    PRIMARY KEY(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;

INSERT IGNORE INTO iot_sensor_routing_status(id, name) VALUES (0,'New');
INSERT IGNORE INTO iot_sensor_routing_status(id, name) VALUES (10,'Active');
INSERT IGNORE INTO iot_sensor_routing_status(id, name) VALUES (20,'Disabled');


CREATE TABLE IF NOT EXISTS iot_sensor_routing (
    id int NOT NULL AUTO_INCREMENT COMMENT 'unique id',
    internal_sensor_id varchar(250) NULL COMMENT 'sensorid for internal use',
    external_sensor_id varchar(250) NOT NULL COMMENT 'sensor id from a foreign network',
    description varchar(50) NULL COMMENT 'description for this assignment',
    status_id int NOT NULL default '0' COMMENT '0=new 1=enabled',
    created_on timestamp default CURRENT_TIMESTAMP NOT NULL,
    last_value_on timestamp NULL,
    PRIMARY KEY(id),
    UNIQUE KEY(external_sensor_id),
    FOREIGN KEY(status_id) REFERENCES iot_sensor_routing_status(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;

/* Smarthome: Datenpunkte (docs/smarthome-datapoint-rule.md, 4) */
CREATE TABLE IF NOT EXISTS iot_datapoint_capability(
    id varchar(20) NOT NULL COMMENT 'Short name, e.g. switch',
    name varchar(50) NOT NULL COMMENT 'Name, e.g. Schalter',
    is_enabled smallint NOT NULL DEFAULT '-1' COMMENT '0: planned, without effect in this stage',
    PRIMARY KEY(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;

INSERT IGNORE INTO iot_datapoint_capability (id,name,is_enabled) VALUES ('switch','Schalter',-1);
INSERT IGNORE INTO iot_datapoint_capability (id,name,is_enabled) VALUES ('sensor','Messwert',-1);
INSERT IGNORE INTO iot_datapoint_capability (id,name,is_enabled) VALUES ('contact','Kontakt',-1);
INSERT IGNORE INTO iot_datapoint_capability (id,name,is_enabled) VALUES ('button','Taster',-1);
INSERT IGNORE INTO iot_datapoint_capability (id,name,is_enabled) VALUES ('dimmer','Dimmer',0);
INSERT IGNORE INTO iot_datapoint_capability (id,name,is_enabled) VALUES ('color','Farbe',0);
INSERT IGNORE INTO iot_datapoint_capability (id,name,is_enabled) VALUES ('cover','Rollladen',0);

CREATE TABLE IF NOT EXISTS iot_datapoint(
    id int NOT NULL AUTO_INCREMENT,
    name varchar(100) NOT NULL COMMENT 'Name, e.g. Licht Flur',
    room_id int NULL COMMENT 'Room references iot_room',
    capability varchar(20) NOT NULL COMMENT 'References iot_datapoint_capability',
    device_id varchar(250) NULL COMMENT 'Origin Shelly: references iot_device',
    channel varchar(50) NULL COMMENT 'Origin Shelly: channel or input, e.g. 0',
    device_channel_id int NULL COMMENT 'Origin Shelly: references iot_device_channel, sets device_id and channel',
    sensor_id varchar(250) NULL COMMENT 'Origin measured value: references iot_sensor',
    iob_state varchar(250) NULL COMMENT 'Origin ioBroker: state id',
    action varchar(100) NULL COMMENT 'Origin own plugin: action called to send, prefix iot_send_',
    target_value varchar(50) NULL COMMENT 'Target value, written only by the restapi',
    target_on datetime NULL,
    actual_value varchar(50) NULL COMMENT 'Actual value, written only by the device',
    actual_on datetime NULL,
    last_event varchar(50) NULL COMMENT 'Only button: last event, e.g. single_push',
    last_packet_id smallint NULL COMMENT 'Only BTHome button: packet id of the last event, detects repetitions',
    ack_state varchar(10) NULL COMMENT 'ack, pending, nack, empty without target value',
    ack_on datetime NULL,
    delayed_target_value varchar(50) NULL COMMENT 'Planned target value, written only by the restapi',
    delayed_target_on datetime NULL COMMENT 'Time the planned target value is set',
    is_enabled smallint NOT NULL DEFAULT '-1',
    created_on timestamp default CURRENT_TIMESTAMP NOT NULL,
    PRIMARY KEY(id),
    UNIQUE KEY unique_key_iot_datapoint_name (name),
    UNIQUE KEY unique_key_iot_datapoint_origin (device_id, channel, capability),
    UNIQUE KEY unique_key_iot_datapoint_sensor (sensor_id),
    UNIQUE KEY unique_key_iot_datapoint_iob (iob_state),
    KEY key_iot_datapoint_ack (ack_state, ack_on),
    CONSTRAINT fk_iot_datapoint_room_id FOREIGN KEY(room_id) REFERENCES iot_room(id),
    CONSTRAINT fk_iot_datapoint_capability FOREIGN KEY(capability) REFERENCES iot_datapoint_capability(id),
    CONSTRAINT fk_iot_datapoint_device_id FOREIGN KEY(device_id) REFERENCES iot_device(id),
    CONSTRAINT fk_iot_datapoint_device_channel_id FOREIGN KEY(device_channel_id) REFERENCES iot_device_channel(id),
    CONSTRAINT fk_iot_datapoint_sensor_id FOREIGN KEY(sensor_id) REFERENCES iot_sensor(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;

/* System field of the restapi, otherwise only created by api_proc_prepare_api_tables() of the core install */
ALTER TABLE iot_datapoint_capability ADD COLUMN IF NOT EXISTS sys_row_id varchar(50) NOT NULL DEFAULT UUID();
ALTER TABLE iot_datapoint_capability ADD UNIQUE KEY IF NOT EXISTS unique_key_iot_datapoint_capability_sys_row_id (sys_row_id);
ALTER TABLE iot_datapoint ADD COLUMN IF NOT EXISTS sys_row_id varchar(50) NOT NULL DEFAULT UUID();
ALTER TABLE iot_datapoint ADD UNIQUE KEY IF NOT EXISTS unique_key_iot_datapoint_sys_row_id (sys_row_id);

/* Stage 2: a Shelly channel may carry a switch and a button (input of the same number) */
ALTER TABLE iot_datapoint ADD UNIQUE KEY IF NOT EXISTS unique_key_iot_datapoint_origin (device_id, channel, capability);
ALTER TABLE iot_datapoint DROP INDEX IF EXISTS unique_key_iot_datapoint_device;

/* Delayed target value (plugin iot_datapoint_delayed_target) */
ALTER TABLE iot_datapoint ADD COLUMN IF NOT EXISTS delayed_target_value varchar(50) NULL COMMENT 'Planned target value, written only by the restapi' AFTER ack_on;
ALTER TABLE iot_datapoint ADD COLUMN IF NOT EXISTS delayed_target_on datetime NULL COMMENT 'Time the planned target value is set' AFTER delayed_target_value;
ALTER TABLE iot_datapoint ADD KEY IF NOT EXISTS key_iot_datapoint_delayed (delayed_target_on);

/* Shelly origin chosen from iot_device_channel (plugin iot_datapoint_channel) */
ALTER TABLE iot_datapoint ADD COLUMN IF NOT EXISTS device_channel_id int NULL COMMENT 'Origin Shelly: references iot_device_channel, sets device_id and channel' AFTER channel;
ALTER TABLE iot_datapoint ADD COLUMN IF NOT EXISTS last_packet_id smallint NULL COMMENT 'Only BTHome button: packet id of the last event, detects repetitions' AFTER last_event;
ALTER TABLE iot_datapoint ADD CONSTRAINT fk_iot_datapoint_device_channel_id FOREIGN KEY IF NOT EXISTS (device_channel_id) REFERENCES iot_device_channel (id);

/* Origin own plugin (docs/smarthome-datapoint-rule.md, 4.1, 6.2) */
ALTER TABLE iot_datapoint ADD COLUMN IF NOT EXISTS action varchar(100) NULL COMMENT 'Origin own plugin: action called to send, prefix iot_send_' AFTER iob_state;

/* Smarthome: Regeln (docs/smarthome-datapoint-rule.md, 4.2) */
CREATE TABLE IF NOT EXISTS iot_rule(
    id int NOT NULL AUTO_INCREMENT,
    name varchar(100) NOT NULL COMMENT 'Name, e.g. Taster Flur schaltet Licht',
    is_enabled smallint NOT NULL DEFAULT '-1',
    trigger_datapoint_id int NOT NULL COMMENT 'The rule listens to this datapoint',
    trigger_value varchar(50) NOT NULL COMMENT 'New actual value, or event of a button',
    action_datapoint_id int NOT NULL COMMENT 'Target value of this datapoint is set',
    action_value varchar(50) NULL COMMENT 'on, off or toggle, may be empty with delayed_action_value',
    delayed_action_value varchar(50) NULL COMMENT 'Optional: on or off, set after delay',
    delay int NULL COMMENT 'Minutes until delayed_action_value is set',
    condition_datapoint_id int NULL COMMENT 'Optional: the rule runs only if the actual value of this datapoint meets the condition',
    condition_operator varchar(2) NULL COMMENT 'Optional: =, !=, < or >, empty means =',
    condition_value varchar(50) NULL COMMENT 'Value the actual value of condition_datapoint_id is compared with',
    sorting int NOT NULL DEFAULT '100',
    created_on timestamp default CURRENT_TIMESTAMP NOT NULL,
    PRIMARY KEY(id),
    KEY key_iot_rule_trigger (trigger_datapoint_id, is_enabled, sorting),
    CONSTRAINT fk_iot_rule_trigger_datapoint_id FOREIGN KEY(trigger_datapoint_id) REFERENCES iot_datapoint(id),
    CONSTRAINT fk_iot_rule_action_datapoint_id FOREIGN KEY(action_datapoint_id) REFERENCES iot_datapoint(id),
    CONSTRAINT fk_iot_rule_condition_datapoint_id FOREIGN KEY(condition_datapoint_id) REFERENCES iot_datapoint(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;

/* Optional delayed action, action_value may be empty then */
ALTER TABLE iot_rule MODIFY COLUMN action_value varchar(50) NULL COMMENT 'on, off or toggle, may be empty with delayed_action_value';
ALTER TABLE iot_rule ADD COLUMN IF NOT EXISTS delayed_action_value varchar(50) NULL COMMENT 'Optional: on or off, set after delay' AFTER action_value;
ALTER TABLE iot_rule ADD COLUMN IF NOT EXISTS delay int NULL COMMENT 'Minutes until delayed_action_value is set' AFTER delayed_action_value;

/* Optional condition on the actual value of another datapoint */
ALTER TABLE iot_rule ADD COLUMN IF NOT EXISTS condition_datapoint_id int NULL COMMENT 'Optional: the rule runs only if the actual value of this datapoint meets the condition' AFTER action_value;
ALTER TABLE iot_rule ADD COLUMN IF NOT EXISTS condition_operator varchar(2) NULL COMMENT 'Optional: =, !=, < or >, empty means =' AFTER condition_datapoint_id;
ALTER TABLE iot_rule ADD COLUMN IF NOT EXISTS condition_value varchar(50) NULL COMMENT 'Value the actual value of condition_datapoint_id is compared with' AFTER condition_operator;
ALTER TABLE iot_rule ADD CONSTRAINT fk_iot_rule_condition_datapoint_id FOREIGN KEY IF NOT EXISTS (condition_datapoint_id) REFERENCES iot_datapoint (id);

ALTER TABLE iot_rule ADD COLUMN IF NOT EXISTS sys_row_id varchar(50) NOT NULL DEFAULT UUID();
ALTER TABLE iot_rule ADD UNIQUE KEY IF NOT EXISTS unique_key_iot_rule_sys_row_id (sys_row_id);

CREATE TABLE IF NOT EXISTS iot_log_source (
    id int NOT NULL,
    name varchar(50) NOT NULL,
    PRIMARY KEY(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;

INSERT IGNORE INTO iot_log_source(id,name) VALUES (1,'Node');
INSERT IGNORE INTO iot_log_source(id,name) VALUES (2,'Node (Serial Debug)');
INSERT IGNORE INTO iot_log_source(id,name) VALUES (100,'System');

CREATE TABLE IF NOT EXISTS iot_log (
    id int NOT NULL AUTO_INCREMENT,
    name varchar(250) NOT NULL,
    message text NULL,
    source_id int NOT NULL,
    node_id int NULL COMMENT 'in case of source_id=1',
    node_name varchar(250) NULL COMMENT 'in case of source_id=1',
    ip_address varchar(50) NULL COMMENT 'in case of source_id=1',
    created_on timestamp default CURRENT_TIMESTAMP NOT NULL,
    PRIMARY KEY(id),
    FOREIGN KEY(source_id) REFERENCES iot_log_source(id),
    FOREIGN KEY(node_id) REFERENCES iot_node(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8;


CREATE TABLE IF NOT EXISTS iot_manual_sensor_data_status (
    id int NOT NULL,
    name varchar(50) NOT NULL,
    created_on timestamp default CURRENT_TIMESTAMP NOT NULL,
    PRIMARY KEY(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;

INSERT IGNORE INTO iot_manual_sensor_data_status (id,name) VALUES (10,'New');
INSERT IGNORE INTO iot_manual_sensor_data_status (id,name) VALUES (20,'Processed');
INSERT IGNORE INTO iot_manual_sensor_data_status (id,name) VALUES (30,'Error');

CREATE TABLE IF NOT EXISTS iot_manual_sensor_data (
    id int NOT NULL AUTO_INCREMENT,
    name varchar(50) NOT NULL,
    external_sensor_id varchar(250) NOT NULL COMMENT 'External Sensor ID from iot_sensor_routing',
    value decimal(15,4) DEFAULT NULL,
    status_id int NOT NULL DEFAULT 10,
    error_text text NULL COMMENT 'In case of process error',
    created_on timestamp default CURRENT_TIMESTAMP NOT NULL,
    PRIMARY KEY(id),
    FOREIGN KEY(status_id) REFERENCES iot_manual_sensor_data_status(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;

CREATE TABLE IF NOT EXISTS iot_sensor_change(
    id int NOT NULL AUTO_INCREMENT,
    change_subject varchar(250) NOT NULL,
    sensor_id varchar(250) NULL,
    change_date datetime NOT NULL,
    change_text text NULL,
    created_on timestamp default CURRENT_TIMESTAMP NOT NULL,
    PRIMARY KEY(id),
    FOREIGN KEY(sensor_id) REFERENCES iot_sensor(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;

CREATE TABLE IF NOT EXISTS iot_dew_point_sensor(
    id int NOT NULL AUTO_INCREMENT COMMENT '',
    name varchar(100) NOT NULL COMMENT '',
    dew_point_sensor_id varchar(250) NOT NULL COMMENT '',
    abs_hum_sensor_id varchar(250) NOT NULL COMMENT '',
    temp_sensor_id varchar(250) NOT NULL COMMENT '',
    rel_hum_sensor_id varchar(250) NOT NULL COMMENT '',
    created_on datetime NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '',
    CONSTRAINT `foreign_reference_iot_dew_point_dew_point_sensor_id` FOREIGN KEY(dew_point_sensor_id) REFERENCES iot_sensor(id),
    CONSTRAINT `foreign_reference_iot_dew_point_abs_hum_sensor_id` FOREIGN KEY(abs_hum_sensor_id) REFERENCES iot_sensor(id),
    CONSTRAINT `foreign_reference_iot_dew_point_sensor_temp_sensor_id` FOREIGN KEY(temp_sensor_id) REFERENCES iot_sensor(id),
    CONSTRAINT `foreign_reference_iot_dew_point_sensor_rel_hum_sensor_id` FOREIGN KEY(rel_hum_sensor_id) REFERENCES iot_sensor(id),
    PRIMARY KEY(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;

/*
Agenten (IoT-Dashboard): zentrale Konfiguration pro Rechner.
Der Agenten-Runner (agents/run_agents.py) holt sich mit dem API-Key von
IoTSrv seinen Eintrag aus iot_agent_host und die Agenten aus iot_agent_config.
*/
CREATE TABLE IF NOT EXISTS iot_agent_host(
    id varchar(100) NOT NULL COMMENT 'Rechnername, z.B. nextcloud',
    description varchar(250) NULL,
    enabled smallint NOT NULL DEFAULT '-1',
    last_seen_on timestamp NULL COMMENT 'letzter Abruf durch den Runner',
    created_on timestamp DEFAULT CURRENT_TIMESTAMP NOT NULL,
    PRIMARY KEY(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

/*
Ausgabetyp eines Agenten: wie der Runner die JSON-Ausgabe des Agenten auf
stdout ({"data": [...]}) verarbeitet.
*/
CREATE TABLE IF NOT EXISTS iot_agent_output_type(
    id int NOT NULL,
    name varchar(100) NOT NULL,
    created_on timestamp DEFAULT CURRENT_TIMESTAMP NOT NULL,
    PRIMARY KEY(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

INSERT IGNORE INTO iot_agent_output_type(id, name) VALUES (1, 'No Action');
INSERT IGNORE INTO iot_agent_output_type(id, name) VALUES (2, 'Add Sensor Value');
INSERT IGNORE INTO iot_agent_output_type(id, name) VALUES (3, 'Add/Update Device');
INSERT IGNORE INTO iot_agent_output_type(id, name) VALUES (4, 'Update Device');
INSERT IGNORE INTO iot_agent_output_type(id, name) VALUES (5, 'Update Notification');

/* Stammdaten der Agenten (unabhaengig vom Rechner) */
CREATE TABLE IF NOT EXISTS iot_agent(
    id varchar(100) NOT NULL COMMENT 'Ordnername unter agents/, z.B. nmap',
    description varchar(250) NULL,
    output_type_id int NOT NULL DEFAULT '1',
    created_on timestamp DEFAULT CURRENT_TIMESTAMP NOT NULL,
    PRIMARY KEY(id),
    CONSTRAINT `foreign_reference_iot_agent_output_type_id` FOREIGN KEY(output_type_id) REFERENCES iot_agent_output_type(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

ALTER TABLE iot_agent ADD COLUMN IF NOT EXISTS output_type_id int NOT NULL DEFAULT '1' AFTER description;

INSERT IGNORE INTO iot_agent(id, description) VALUES ('nmap', 'Netzwerk-Scan, traegt Geraete in iot_device ein');
INSERT IGNORE INTO iot_agent(id, description) VALUES ('shelly', 'Fragt die Shellys per HTTP ab');
INSERT IGNORE INTO iot_agent(id, description) VALUES ('omada_syslog', 'WLAN-Score aus den Omada-Syslogs');
INSERT IGNORE INTO iot_agent(id, description) VALUES ('notify', 'Benachrichtigungen (Nextcloud Talk, Telegram)');
INSERT IGNORE INTO iot_agent(id, description) VALUES ('disk_usage', 'Festplattenbelegung des Rechners');
INSERT IGNORE INTO iot_agent(id, description, output_type_id) VALUES ('watchdog', 'Erkennt auffaellige Geraete/Sensoren, stellt Meldungen in iot_notification', 1);
INSERT IGNORE INTO iot_agent(id, description, output_type_id) VALUES ('shelly_syslog', 'Bewertet die Zugriffe auf die Shellys aus deren Syslogs', 2);
/* notify verschickt nur noch die Warteschlange iot_notification und setzt sie ueber den Runner auf erledigt */
UPDATE iot_agent SET description='Verschickt die Meldungen aus iot_notification (Nextcloud Talk, Telegram)', output_type_id=5
    WHERE id='notify' AND output_type_id=1;

CREATE TABLE IF NOT EXISTS iot_agent_config(
    id int NOT NULL AUTO_INCREMENT,
    host_id varchar(100) NOT NULL,
    agent varchar(100) NOT NULL COMMENT 'Ordnername unter agents/, z.B. nmap',
    enabled smallint NOT NULL DEFAULT '0',
    every_minutes int NOT NULL DEFAULT '5',
    timeout_seconds int NOT NULL DEFAULT '300',
    settings text NULL COMMENT 'JSON mit den Einstellungen des Agenten',
    created_on timestamp DEFAULT CURRENT_TIMESTAMP NOT NULL,
    PRIMARY KEY(id),
    UNIQUE KEY(host_id, agent),
    CONSTRAINT `foreign_reference_iot_agent_config_host_id` FOREIGN KEY(host_id) REFERENCES iot_agent_host(id),
    CONSTRAINT `foreign_reference_iot_agent_config_agent` FOREIGN KEY(agent) REFERENCES iot_agent(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

/* bestehende Installationen: bereits konfigurierte Agenten anlegen, dann den Fremdschluessel */
INSERT IGNORE INTO iot_agent(id) SELECT DISTINCT agent FROM iot_agent_config;
ALTER TABLE iot_agent_config ADD CONSTRAINT `foreign_reference_iot_agent_config_agent`
    FOREIGN KEY IF NOT EXISTS (agent) REFERENCES iot_agent(id);

/*
Ergebnis des letzten Laufs je Agent und Rechner (ein Datensatz je
iot_agent_config), geschrieben vom Runner. message: kurze Meldung des Agenten
({"data": [...], "message": "..."}) bzw. des Runners bei Fehlern.
*/
CREATE TABLE IF NOT EXISTS iot_agent_status(
    id int NOT NULL AUTO_INCREMENT,
    config_id int NOT NULL,
    last_start_on timestamp NULL,
    exit_code int NULL,
    duration_sec decimal(10,1) NULL,
    message varchar(250) NULL,
    created_on timestamp DEFAULT CURRENT_TIMESTAMP NOT NULL,
    PRIMARY KEY(id),
    UNIQUE KEY(config_id),
    CONSTRAINT `foreign_reference_iot_agent_status_config_id` FOREIGN KEY(config_id) REFERENCES iot_agent_config(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

/*
Warteschlange der Benachrichtigungen. Jeder Agent kann Meldungen einstellen
({"data": [...], "notify": ["Text", ...]}), der Runner legt sie mit status 'new'
an. Ein Versand-Agent (notify) verschickt die offenen Meldungen und setzt sie
ueber den Runner (Ausgabetyp 'Update Notification') auf 'sent' bzw. 'failed'.
config_id: Agent, der die Meldung erzeugt hat (NULL bei lokaler Konfiguration).
*/
CREATE TABLE IF NOT EXISTS iot_notification_status(
    id varchar(20) NOT NULL,
    name varchar(100) NOT NULL,
    created_on timestamp DEFAULT CURRENT_TIMESTAMP NOT NULL,
    PRIMARY KEY(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

INSERT IGNORE INTO iot_notification_status(id, name) VALUES ('new', 'Neu');
INSERT IGNORE INTO iot_notification_status(id, name) VALUES ('sent', 'Gesendet');
INSERT IGNORE INTO iot_notification_status(id, name) VALUES ('failed', 'Fehlgeschlagen');

CREATE TABLE IF NOT EXISTS iot_notification(
    id int NOT NULL AUTO_INCREMENT,
    config_id int NULL,
    message varchar(1000) NOT NULL,
    status_id varchar(20) NOT NULL DEFAULT 'new',
    attempts int NOT NULL DEFAULT '0',
    last_error varchar(250) NULL,
    sent_on timestamp NULL,
    created_on timestamp DEFAULT CURRENT_TIMESTAMP NOT NULL,
    PRIMARY KEY(id),
    KEY(status_id),
    CONSTRAINT `foreign_reference_iot_notification_config_id` FOREIGN KEY(config_id) REFERENCES iot_agent_config(id) ON DELETE SET NULL,
    CONSTRAINT `foreign_reference_iot_notification_status_id` FOREIGN KEY(status_id) REFERENCES iot_notification_status(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

/* Record meta type of the core (api_record_meta): agent configuration, e.g. the origin of an api_notification (restapi docs/notification.md) */
INSERT IGNORE INTO api_record_meta_type(id, name, description)
    VALUES (100000001, 'Agent Config', 'Agent-Konfiguration (iot_agent_config.id) in value_int, z. B. der Agent, der eine Benachrichtigung (api_notification) eingestellt hat.');

/* Energy counters of the Shellys (docs/energy-counter.md): one row per counter, overwritten by every message */
CREATE TABLE IF NOT EXISTS iot_energy_counter(
    id int NOT NULL AUTO_INCREMENT,
    device_id varchar(250) NOT NULL COMMENT 'Shelly, references iot_device',
    channel varchar(50) NOT NULL DEFAULT '0' COMMENT 'number of the component, e.g. 0 for pm1:0',
    device_channel_id int NULL COMMENT 'references iot_device_channel, sets device_id and channel, without it nothing is counted',
    sensor_id varchar(250) NOT NULL COMMENT 'consumption per hour in kWh, references iot_sensor',
    last_total decimal(15,3) NULL COMMENT 'last counter in Wh',
    last_ts decimal(15,3) NULL COMMENT 'time of the last counter (unix time of the Shelly)',
    last_on datetime NULL COMMENT 'last_ts in local time, only for display',
    hour_wh decimal(15,3) NOT NULL DEFAULT '0' COMMENT 'consumption of the current hour in Wh',
    is_enabled smallint NOT NULL DEFAULT '-1',
    created_on timestamp DEFAULT CURRENT_TIMESTAMP NOT NULL,
    sys_row_id varchar(50) NOT NULL DEFAULT UUID(),
    PRIMARY KEY(id),
    UNIQUE KEY unique_key_iot_energy_counter_origin (device_id, channel),
    UNIQUE KEY unique_key_iot_energy_counter_sensor (sensor_id),
    UNIQUE KEY unique_key_iot_energy_counter_sys_row_id (sys_row_id),
    CONSTRAINT fk_iot_energy_counter_device_id FOREIGN KEY(device_id) REFERENCES iot_device(id),
    CONSTRAINT fk_iot_energy_counter_device_channel_id FOREIGN KEY(device_channel_id) REFERENCES iot_device_channel(id),
    CONSTRAINT fk_iot_energy_counter_sensor_id FOREIGN KEY(sensor_id) REFERENCES iot_sensor(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;

/* existing installations: counter chosen from iot_device_channel (plugin iot_energy_counter_channel), existing rows are linked */
ALTER TABLE iot_energy_counter ADD COLUMN IF NOT EXISTS device_channel_id int NULL COMMENT 'references iot_device_channel, sets device_id and channel, without it nothing is counted' AFTER channel;
ALTER TABLE iot_energy_counter ADD CONSTRAINT fk_iot_energy_counter_device_channel_id FOREIGN KEY IF NOT EXISTS (device_channel_id) REFERENCES iot_device_channel (id);
UPDATE iot_energy_counter SET device_channel_id=(SELECT MIN(c.id) FROM iot_device_channel c
    WHERE c.device_id=iot_energy_counter.device_id AND c.channel=iot_energy_counter.channel)
    WHERE device_channel_id IS NULL;

/* Agenten-Tabellen auf utf8mb4 (Meldungen enthalten Emojis mit 4 Byte).
   Fuer bestehende Installationen. MariaDB aendert keine Spalte, die in einem
   Fremdschluessel steckt (auch nicht mit FOREIGN_KEY_CHECKS=0), daher die
   Fremdschluessel auf Textspalten erst entfernen, dann alle Tabellen
   umstellen und die Fremdschluessel neu anlegen. Der Umbau kopiert die
   Tabellen und braucht Plattenplatz, daher nur, solange noch eine Tabelle
   oder Spalte einen anderen Zeichensatz hat. Die Fremdschluessel stehen
   ausserhalb der Pruefung: Sie werden auch nach einem abgebrochenen Lauf
   ergaenzt, vorhandene bleiben unveraendert. Mehrfach ausfuehrbar. */
DROP PROCEDURE IF EXISTS iot_proc_agent_utf8mb4;
delimiter //
CREATE PROCEDURE iot_proc_agent_utf8mb4()
BEGIN
    IF EXISTS (SELECT 1 FROM information_schema.tables
            WHERE table_schema=DATABASE() AND table_collation NOT LIKE 'utf8mb4%'
                AND table_name IN ('iot_agent_host','iot_agent_output_type','iot_agent','iot_agent_config',
                    'iot_agent_status','iot_notification_status','iot_notification'))
        OR EXISTS (SELECT 1 FROM information_schema.columns
            WHERE table_schema=DATABASE() AND character_set_name<>'utf8mb4'
                AND table_name IN ('iot_agent_host','iot_agent_output_type','iot_agent','iot_agent_config',
                    'iot_agent_status','iot_notification_status','iot_notification')) THEN
        ALTER TABLE iot_agent_config DROP FOREIGN KEY IF EXISTS `foreign_reference_iot_agent_config_host_id`;
        ALTER TABLE iot_agent_config DROP FOREIGN KEY IF EXISTS `foreign_reference_iot_agent_config_agent`;
        ALTER TABLE iot_notification DROP FOREIGN KEY IF EXISTS `foreign_reference_iot_notification_status_id`;
        ALTER TABLE iot_agent_host CONVERT TO CHARACTER SET utf8mb4;
        ALTER TABLE iot_agent_output_type CONVERT TO CHARACTER SET utf8mb4;
        ALTER TABLE iot_agent CONVERT TO CHARACTER SET utf8mb4;
        ALTER TABLE iot_agent_config CONVERT TO CHARACTER SET utf8mb4;
        ALTER TABLE iot_agent_status CONVERT TO CHARACTER SET utf8mb4;
        ALTER TABLE iot_notification_status CONVERT TO CHARACTER SET utf8mb4;
        ALTER TABLE iot_notification CONVERT TO CHARACTER SET utf8mb4;
    END IF;
END//
delimiter ;
call iot_proc_agent_utf8mb4();
DROP PROCEDURE IF EXISTS iot_proc_agent_utf8mb4;

ALTER TABLE iot_agent_config ADD CONSTRAINT `foreign_reference_iot_agent_config_host_id`
    FOREIGN KEY IF NOT EXISTS (host_id) REFERENCES iot_agent_host(id);
ALTER TABLE iot_agent_config ADD CONSTRAINT `foreign_reference_iot_agent_config_agent`
    FOREIGN KEY IF NOT EXISTS (agent) REFERENCES iot_agent(id);
ALTER TABLE iot_notification ADD CONSTRAINT `foreign_reference_iot_notification_status_id`
    FOREIGN KEY IF NOT EXISTS (status_id) REFERENCES iot_notification_status(id);

INSERT IGNORE INTO api_user (id,username,password,is_admin,disabled,solution_id) VALUES (10000,'IoTSrv','password',0,0,10000);
INSERT IGNORE INTO api_user (id,username,password,is_admin,disabled,solution_id) VALUES (10001,'IoTAdmin','password',0,-1,10000);

INSERT IGNORE INTO api_group(id,groupname,solution_id) VALUES (10000,'IoTSensorNetworkSrv',10000);
INSERT IGNORE INTO api_group(id,groupname,solution_id) VALUES (10001,'IoTSensorNetworkAdmin',10000);

INSERT IGNORE INTO api_user_group(user_id,group_id,solution_id) VALUES (10000,10000,10000);
INSERT IGNORE INTO api_user_group(user_id,group_id,solution_id) VALUES (10001,10001,10000);


INSERT IGNORE INTO api_table(id,alias,table_name,id_field_name,id_field_type,desc_field_name,solution_id)
    VALUES
    (10000,'iot_sensor_data','iot_sensor_data','id','int','sensor_value',10000);

INSERT IGNORE INTO api_table(id,alias,table_name,id_field_name,id_field_type,desc_field_name,solution_id)
    VALUES
    (10001,'iot_sensor','iot_sensor','id','int','description',10000);

INSERT IGNORE INTO api_table(id,alias,table_name,id_field_name,id_field_type,desc_field_name,solution_id)
    VALUES
    (10002,'iot_sensor_routing','iot_sensor_routing','id','int','description',10000);

INSERT IGNORE INTO api_table(id,alias,table_name,id_field_name,id_field_type,desc_field_name,solution_id)
    VALUES
    (10003,'iot_sensor_routing_status','iot_sensor_routing_status','id','int','name',10000);

INSERT IGNORE INTO api_table(id,alias,table_name,id_field_name,id_field_type,desc_field_name,solution_id)
    VALUES
    (10004,'iot_log_source','iot_log_source','id','int','name',10000);

INSERT IGNORE INTO api_table(id,alias,table_name,id_field_name,id_field_type,desc_field_name,solution_id)
    VALUES
    (10005,'iot_log','iot_log','id','int','name',10000);

INSERT IGNORE INTO api_table(id,alias,table_name,id_field_name,id_field_type,desc_field_name,solution_id)
    VALUES
    (10006,'iot_node','iot_node','id','int','name',10000);

INSERT IGNORE INTO api_table(id,alias,table_name,id_field_name,id_field_type,desc_field_name,solution_id)
    VALUES
    (10007,'iot_node_status','iot_node_status','id','int','name',10000);

INSERT IGNORE INTO api_table(id,alias,table_name,id_field_name,id_field_type,desc_field_name,solution_id)
    VALUES
    (10008,'iot_location','iot_location','id','int','name',10000);

INSERT IGNORE INTO api_table(id,alias,table_name,id_field_name,id_field_type,desc_field_name,solution_id)
    VALUES
    (10009,'iot_sensor_type','iot_sensor_type','id','int','name',10000);

INSERT IGNORE INTO api_table(id,alias,table_name,id_field_name,id_field_type,desc_field_name,solution_id)
    VALUES
    (10010,'iot_manual_sensor_data','iot_manual_sensor_data','id','int','name',10000);

INSERT IGNORE INTO api_table(id,alias,table_name,id_field_name,id_field_type,desc_field_name,solution_id)
    VALUES
    (10011,'iot_manual_sensor_data_status','iot_manual_sensor_data_status','id','int','name',10000);

INSERT IGNORE INTO api_table(id,alias,table_name,id_field_name,id_field_type,desc_field_name,solution_id)
    VALUES
    (10012,'iot_device','iot_device','id','string','name',10000);

INSERT IGNORE INTO api_table(id,alias,table_name,id_field_name,id_field_type,desc_field_name,solution_id)
    VALUES
    (10013,'iot_device_class','iot_device_class','id','string','name',10000);

INSERT IGNORE INTO api_table(id,alias,table_name,id_field_name,id_field_type,desc_field_name,solution_id)
    VALUES
    (10014,'iot_device_vendor','iot_device_vendor','id','string','name',10000);

INSERT IGNORE INTO api_table(id,alias,table_name,id_field_name,id_field_type,desc_field_name,solution_id)
    VALUES
    (10015,'iot_device_status','iot_device_status','id','string','name',10000);

INSERT IGNORE INTO api_table(id,alias,table_name,id_field_name,id_field_type,desc_field_name,solution_id)
    VALUES
    (10016,'iot_device_categorie_class_mapping','iot_device_categorie_class_mapping','id','int','category',10000);

INSERT IGNORE INTO api_table(id,alias,table_name,id_field_name,id_field_type,desc_field_name,solution_id)
    VALUES
    (10017,'iot_device_routing','iot_device_routing','id','int','description',10000);

INSERT IGNORE INTO api_table(id,alias,table_name,id_field_name,id_field_type,desc_field_name,solution_id)
    VALUES
    (10018,'iot_device_attribute','iot_device_attribute','id','int','name',10000);

INSERT IGNORE INTO api_table(id,alias,table_name,id_field_name,id_field_type,desc_field_name,solution_id)
    VALUES
    (10019,'iot_device_attribute_value','iot_device_attribute_value','id','int','name',10000);

INSERT IGNORE INTO api_table(id,alias,table_name,id_field_name,id_field_type,desc_field_name,solution_id)
    VALUES
    (10020,'iot_sensor_change','iot_sensor_change','id','int','change_text',10000);

INSERT IGNORE INTO api_table(id,alias,table_name,id_field_name,id_field_type,desc_field_name,solution_id)
    VALUES
    (10021,'iot_dew_point_sensor','iot_dew_point_sensor','id','int','name',10000);

INSERT IGNORE INTO api_table(id,alias,table_name,id_field_name,id_field_type,desc_field_name,solution_id)
    VALUES
    (10022,'iot_device_channel','iot_device_channel','id','int','name',10000);

INSERT IGNORE INTO api_table(id,alias,table_name,id_field_name,id_field_type,desc_field_name,solution_id)
    VALUES
    (10023,'iot_device_log','iot_device_log','id','int','action_type',10000);

INSERT IGNORE INTO api_table(id,alias,table_name,id_field_name,id_field_type,desc_field_name,solution_id)
    VALUES
    (10024,'iot_agent_host','iot_agent_host','id','string','id',10000);

INSERT IGNORE INTO api_table(id,alias,table_name,id_field_name,id_field_type,desc_field_name,solution_id)
    VALUES
    (10025,'iot_agent_config','iot_agent_config','id','int','agent',10000);

INSERT IGNORE INTO api_table(id,alias,table_name,id_field_name,id_field_type,desc_field_name,solution_id)
    VALUES
    (10026,'iot_agent_output_type','iot_agent_output_type','id','int','name',10000);

INSERT IGNORE INTO api_table(id,alias,table_name,id_field_name,id_field_type,desc_field_name,solution_id)
    VALUES
    (10027,'iot_agent','iot_agent','id','string','id',10000);

INSERT IGNORE INTO api_table(id,alias,table_name,id_field_name,id_field_type,desc_field_name,solution_id)
    VALUES
    (10028,'iot_agent_status','iot_agent_status','id','int','message',10000);

INSERT IGNORE INTO api_table(id,alias,table_name,id_field_name,id_field_type,desc_field_name,solution_id)
    VALUES
    (10029,'iot_notification_status','iot_notification_status','id','string','name',10000);

INSERT IGNORE INTO api_table(id,alias,table_name,id_field_name,id_field_type,desc_field_name,solution_id)
    VALUES
    (10030,'iot_notification','iot_notification','id','int','message',10000);

INSERT IGNORE INTO api_table(id,alias,table_name,id_field_name,id_field_type,desc_field_name,solution_id)
    VALUES
    (10031,'iot_room','iot_room','id','int','name',10000);

INSERT IGNORE INTO api_table(id,alias,table_name,id_field_name,id_field_type,desc_field_name,solution_id)
    VALUES
    (10032,'iot_floor','iot_floor','id','string','name',10000);

/* Smarthome (docs/smarthome-datapoint-rule.md, 7) */
INSERT IGNORE INTO api_table(id,alias,table_name,id_field_name,id_field_type,desc_field_name,description,solution_id)
    VALUES
    (10033,'iot_datapoint','iot_datapoint','id','int','name',
    'Logical datapoint of the smart home (e.g. a light, a button, a sensor) with target value (target_value, written by the restapi, sends the command to the device) and actual value (actual_value, written by the device or by the action iot_datapoint_set with ack=true). ack_state shows whether the device confirmed the target value: ack, pending or nack. At most one origin is set: device_id+channel (Shelly, filled from device_channel_id if that is set), sensor_id (iot_sensor), iob_state (ioBroker) or action (own plugin that sends). Without origin nothing is sent; such a datapoint is confirmed only by iot_datapoint_set with ack=true (e.g. a variable). delayed_target_value and delayed_target_on: planned target value and the time it is set, removed by every new target value without a plan. To switch, use the tool smarthome_set_datapoint.',
    10000);

INSERT IGNORE INTO api_table(id,alias,table_name,id_field_name,id_field_type,desc_field_name,description,solution_id)
    VALUES
    (10034,'iot_rule','iot_rule','id','int','name',
    'Simple smart home rule: when the actual value of trigger_datapoint_id becomes trigger_value (for a button: when the event trigger_value arrives), the target value of action_datapoint_id is set to action_value (on, off or toggle). Optional delayed action: delay minutes later the target value is set to delayed_action_value (on or off); action_value may be empty then (switch on delay). A new command to that datapoint replaces or removes the planned one. Optional condition: the rule runs only if the actual value of condition_datapoint_id compared with condition_operator (=, !=, < or >, empty means =) to condition_value is true; a change of that datapoint does not trigger the rule. Several matching rules run in the order of sorting.',
    10000);

INSERT IGNORE INTO api_table(id,alias,table_name,id_field_name,id_field_type,desc_field_name,description,solution_id)
    VALUES
    (10035,'iot_datapoint_capability','iot_datapoint_capability','id','string','name',
    'Capabilities of smart home datapoints (switch, sensor, contact, button, ...). is_enabled=0: planned, without effect.',
    10000);

INSERT IGNORE INTO api_table(id,alias,table_name,id_field_name,id_field_type,desc_field_name,description,solution_id)
    VALUES
    (10036,'iot_energy_counter','iot_energy_counter','id','int','sensor_id',
    'Energy counters of the Shellys: last counter in Wh (last_total) and consumption of the current hour in Wh (hour_wh), written by a plugin. The consumption per hour in kWh is stored in iot_sensor_data for sensor_id, created_on is the begin of the hour.',
    10000);

/* existing installations: description with the condition of a rule */
UPDATE api_table SET description='Simple smart home rule: when the actual value of trigger_datapoint_id becomes trigger_value (for a button: when the event trigger_value arrives), the target value of action_datapoint_id is set to action_value (on, off or toggle). Optional delayed action: delay minutes later the target value is set to delayed_action_value (on or off); action_value may be empty then (switch on delay). A new command to that datapoint replaces or removes the planned one. Optional condition: the rule runs only if the actual value of condition_datapoint_id compared with condition_operator (=, !=, < or >, empty means =) to condition_value is true; a change of that datapoint does not trigger the rule. Several matching rules run in the order of sorting.' WHERE id=10034;

/* existing installations: description with device_channel_id */
UPDATE api_table SET description='Logical datapoint of the smart home (e.g. a light, a button, a sensor) with target value (target_value, written by the restapi, sends the command to the device) and actual value (actual_value, written by the device or by the action iot_datapoint_set with ack=true). ack_state shows whether the device confirmed the target value: ack, pending or nack. At most one origin is set: device_id+channel (Shelly, filled from device_channel_id if that is set), sensor_id (iot_sensor), iob_state (ioBroker) or action (own plugin that sends). Without origin nothing is sent; such a datapoint is confirmed only by iot_datapoint_set with ack=true (e.g. a variable). delayed_target_value and delayed_target_on: planned target value and the time it is set, removed by every new target value without a plan. To switch, use the tool smarthome_set_datapoint.' WHERE id=10033;


INSERT IGNORE INTO api_table_field (table_id,label,name,type_id,control_config) VALUES(10017, 'ID','id','int','{"disabled": true}');
INSERT IGNORE INTO api_table_field (table_id,label,name,type_id,control_config) VALUES(10017, 'Erstellt am','created_on','datetime','{"disabled": true}');
INSERT IGNORE INTO api_table_field (table_id,label,name,type_id,control_config) VALUES(10018, 'ID','id','int','{"disabled": true}');
INSERT IGNORE INTO api_table_field (table_id,label,name,type_id,control_config) VALUES(10018, 'Erstellt am','created_on','datetime','{"disabled": true}');
INSERT IGNORE INTO api_table_field (table_id,label,name,type_id,control_config) VALUES(10019, 'Erstellt am','created_on','datetime','{"disabled": true}');
INSERT IGNORE INTO api_table_field (table_id,label,name,type_id,control_config) VALUES(10019, 'ID','id','datetime','{"disabled": true}');

/*
 * control of all dropdowns of reference fields: 21 = dropdown with search (SELECTSEARCH).
 * A restapi without it gets the normal dropdown (2), otherwise the foreign key of control_id stops this script.
 */
SET @control_search=IF(EXISTS(SELECT 1 FROM api_table_field_control WHERE id=21 AND control='SELECTSEARCH'),21,2);

/*
 * Reference fields of tables without own field definitions: position and label as created by tools/metadata.py,
 * only the control is set.
 */
/* internal_sensor_id has no foreign key (routings of deleted sensors exist): set the reference here, tools/metadata.py keeps it */
call api_proc_create_table_field_instance(10002,10, 'internal_sensor_id','internal_sensor_id','string',@control_search,'{}', @out_value);
UPDATE api_table_field
    SET is_lookup=-1, referenced_table_name='iot_sensor', referenced_table_id=10001, referenced_field_name='id'
    WHERE id=@out_value AND provider_id='MANUFACTURER';
call api_proc_create_table_field_instance(10002,10, 'status_id','status_id','int',@control_search,'{}', @out_value);
call api_proc_create_table_field_instance(10005,10, 'source_id','source_id','int',@control_search,'{}', @out_value);
call api_proc_create_table_field_instance(10005,10, 'node_id','node_id','int',@control_search,'{}', @out_value);
call api_proc_create_table_field_instance(10010,10, 'status_id','status_id','int',@control_search,'{}', @out_value);
call api_proc_create_table_field_instance(10016,10, 'class_id','class_id','string',@control_search,'{}', @out_value);
call api_proc_create_table_field_instance(10016,10, 'vendor_id','vendor_id','string',@control_search,'{}', @out_value);
call api_proc_create_table_field_instance(10018,10, 'vendor_id','vendor_id','string',@control_search,'{}', @out_value);
call api_proc_create_table_field_instance(10018,10, 'class_id','class_id','string',@control_search,'{}', @out_value);
call api_proc_create_table_field_instance(10019,10, 'device_id','device_id','string',@control_search,'{}', @out_value);
call api_proc_create_table_field_instance(10019,10, 'device_attribute_id','device_attribute_id','int',@control_search,'{}', @out_value);

/* iot_sensor_type: sys_row_id read only. id stays editable, it has no AUTO_INCREMENT and is entered on insert. */
call api_proc_create_table_field_instance(10009,1000, 'sys_row_id','Row ID','string',1,'{"disabled": true}', @out_value);

call api_proc_create_table_field_instance(10001,100, 'id','ID','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10001,200, 'alias','Alias','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10001,300, 'description','Bezeichnung','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10001,400, 'last_value','Letzter Wert','decimal',14,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(10001,500, 'last_value_on','Letzter Wert von','datetime',9,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(10001,600, 'min_value','Min. Wert','decimal',14,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10001,700, 'max_value','Max. Wert','decimal',14,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10001,800, 'unit','Einheit','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10001,900, 'days_in_history','Messwerte aufbewaren (in Tagen)','int',14,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10001,1000, 'auto_delete_sensor_data','Messwerte automatisch löschen','int',19,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10001,1100, 'watchdog_warning_sec','Watchdog in Sek.','int',14,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10001,1200, 'type_id','Typ','int',@control_search,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10001,1250, 'room_id','Raum','int',@control_search,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10001,1300, 'notify','Benachrichtigungen','int',19,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10001,1400, 'store_min_interval_sec','Speichern: Mindestabstand bei Änderung (Sek.)','int',14,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10001,1500, 'store_max_interval_sec','Speichern: spätestens nach (Sek.)','int',14,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10001,1600, 'store_deadband','Speichern: Mindeständerung','decimal',14,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10001,1700, 'store_last_value','Zuletzt gespeicherter Wert','decimal',14,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(10001,1800, 'store_last_on','Zuletzt gespeichert am','datetime',9,'{"disabled": true}', @out_value);

/* iot_device */
call api_proc_create_table_field_instance(10012,100, 'id','ID','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10012,200, 'name','Bezeichnung','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10012,300, 'product_id','Product ID (Hersteller)','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10012,400, 'product_name','Product Name (Hersteller)','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10012,500, 'address','Adresse','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10012,500, 'host_name','Hostname','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10012,500, 'mac','MAC','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10012,600, 'local_key','Lokaler Key (API)','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10012,700, 'version','Version','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10012,700, 'version_available','Verfügbare Version','string',1,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(10012,800, 'class_id','Klasse','string',@control_search,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10012,900, 'category','Kategorie','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10012,1000, 'vendor_id','Hersteller','string',@control_search,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10012,1100, 'status_id','Status','string',@control_search,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10012,1200, 'location_id','Standort','int',@control_search,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10012,1250, 'room_id','Raum','int',@control_search,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10012,1300, 'icon','Icon','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10012,1400, 'created_on','Erstellt am','datetime',9,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(10012,1500, 'last_scan_on','Letzter Scan','datetime',9,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(10012,1600, 'network_ssid','Netzwerk SSID','string',1,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(10012,1700, 'network_rssi','RSSI (Netzwerk)','int',14,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(10012,1800, '_channel','Channel','string',200,'{"columns": "id,name,alias,channel"}', @out_value);
UPDATE api_table_field
    SET is_virtual=-1, field_name='id',referenced_table_name='iot_device_channel',referenced_table_id=10022,referenced_field_name='device_id'
    WHERE id=@out_value;

call api_proc_create_table_field_instance(10012,1900, 'notify','Benachrichtigungen','int',19,'{"disabled": false}', @out_value);

/* iot_device_channel */
call api_proc_create_table_field_instance(10022,100, 'id','ID','int',1,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(10022,200, 'name','Bezeichnung','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10022,300, 'alias','Alias','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10022,400, 'device_id','Device','string',@control_search,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(10022,500, 'channel','Kanal','string',1,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(10022,600, 'channel_value','Letzter Wert','string',1,'{"disabled": true}', @out_value);
/*call api_proc_create_table_field_instance(10022,700, '_vendor_id','Hersteller','string',1,'{"disabled": true}', @out_value);*/
/*UPDATE api_table_field
    SET is_virtual=-1, field_name='id',referenced_table_name='iot_device',referenced_table_id=10012,referenced_field_name='vendor_id',
    is_lookup=-1, referenced_value_field_name='vendor_id' 
    WHERE id=@out_value;*/



/* iot_device_log */
call api_proc_create_table_field_instance(10023,100, 'id','ID','int',1,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(10023,200, 'action_type','BezeichnungAktion','string',1,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(10023,400, 'device_id','Device','string',@control_search,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(10023,450, 'device_channel_id','Kanal','int',@control_search,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(10023,500, 'channel','Kanal','string',1,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(10023,500, 'channel_value','Wert/Status','string',1,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(10023,500, 'message','Nachricht','string',1,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(10023,600, 'created_on','Erstellt am','datetime',9,'{"disabled": true}', @out_value);

/* iot_agent_host */
call api_proc_create_table_field_instance(10024,100, 'id','Rechner','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10024,200, 'description','Beschreibung','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10024,300, 'enabled','Aktiv','int',19,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10024,400, 'last_seen_on','Zuletzt gesehen','datetime',9,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(10024,500, 'created_on','Erstellt am','datetime',9,'{"disabled": true}', @out_value);

/* iot_agent_config */
call api_proc_create_table_field_instance(10025,100, 'id','ID','int',14,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(10025,200, 'host_id','Rechner','string',@control_search,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10025,300, 'agent','Agent','string',@control_search,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10025,400, 'enabled','Aktiv','int',19,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10025,500, 'every_minutes','Intervall (Min.)','int',14,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10025,600, 'timeout_seconds','Timeout (Sek.)','int',14,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10025,700, 'settings','Einstellungen (JSON)','string',101,'{"disabled": false, "mode":"ace/mode/json"}', @out_value);
call api_proc_create_table_field_instance(10025,800, 'created_on','Erstellt am','datetime',9,'{"disabled": true}', @out_value);

/* iot_agent_output_type */
call api_proc_create_table_field_instance(10026,100, 'id','ID','int',14,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10026,200, 'name','Bezeichnung','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10026,300, 'created_on','Erstellt am','datetime',9,'{"disabled": true}', @out_value);

/* iot_agent */
call api_proc_create_table_field_instance(10027,100, 'id','Agent','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10027,200, 'description','Beschreibung','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10027,300, 'output_type_id','Ausgabetyp','int',@control_search,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10027,400, 'created_on','Erstellt am','datetime',9,'{"disabled": true}', @out_value);

/* iot_agent_status */
call api_proc_create_table_field_instance(10028,100, 'id','ID','int',14,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(10028,200, 'config_id','Agent','int',@control_search,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(10028,300, 'last_start_on','Letzter Start','datetime',9,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(10028,400, 'exit_code','Exitcode','int',14,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(10028,500, 'duration_sec','Dauer (Sek.)','decimal',14,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(10028,600, 'message','Meldung','string',1,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(10028,700, 'created_on','Erstellt am','datetime',9,'{"disabled": true}', @out_value);

/* iot_notification_status */
call api_proc_create_table_field_instance(10029,100, 'id','ID','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10029,200, 'name','Bezeichnung','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10029,300, 'created_on','Erstellt am','datetime',9,'{"disabled": true}', @out_value);

/* iot_notification */
call api_proc_create_table_field_instance(10030,100, 'id','ID','int',14,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(10030,200, 'config_id','Agent','int',@control_search,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(10030,300, 'message','Meldung','string',1,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(10030,400, 'status_id','Status','string',@control_search,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10030,500, 'attempts','Versuche','int',14,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10030,600, 'last_error','Letzter Fehler','string',1,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(10030,700, 'sent_on','Gesendet am','datetime',9,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(10030,800, 'created_on','Erstellt am','datetime',9,'{"disabled": true}', @out_value);



/* iot_room */
call api_proc_create_table_field_instance(10031,100, 'id','ID','int',14,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(10031,200, 'name','Bezeichnung','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10031,300, 'location_id','Standort','int',@control_search,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10031,400, 'floor_id','Etage','string',@control_search,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10031,500, 'created_on','Erstellt am','datetime',9,'{"disabled": true}', @out_value);

/* iot_floor */
call api_proc_create_table_field_instance(10032,100, 'id','Kürzel','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10032,200, 'name','Bezeichnung','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10032,300, 'level','Reihenfolge','int',14,'{"disabled": false}', @out_value);

/* iot_datapoint */
call api_proc_create_table_field_instance(10033,100, 'id','ID','int',14,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(10033,200, 'name','Bezeichnung','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10033,300, 'room_id','Raum','int',@control_search,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10033,400, 'capability','Fähigkeit','string',@control_search,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10033,450, 'device_channel_id','Gerätekanal (Shelly)','int',@control_search,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10033,500, 'device_id','Gerät (Shelly)','string',@control_search,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(10033,600, 'channel','Kanal','string',1,'{"disabled": true}', @out_value);
/* existing installations: device and channel come from the device channel */
UPDATE api_table_field SET control_config='{"disabled": true}' WHERE table_id=10033 AND name IN ('device_id','channel');
call api_proc_create_table_field_instance(10033,700, 'sensor_id','Sensor','string',@control_search,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10033,800, 'iob_state','ioBroker-State','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10033,850, 'action','Sende-Aktion (iot_send_...)','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10033,900, 'target_value','Sollwert','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10033,1000, 'target_on','Sollwert von','datetime',9,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(10033,1100, 'actual_value','Istwert','string',1,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(10033,1200, 'actual_on','Istwert von','datetime',9,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(10033,1300, 'last_event','Letztes Ereignis','string',1,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(10033,1310, 'last_packet_id','Paket-ID (BTHome)','int',1,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(10033,1400, 'ack_state','Bestätigung','string',1,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(10033,1500, 'ack_on','Bestätigung von','datetime',9,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(10033,1510, 'delayed_target_value','Geplanter Sollwert','string',1,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(10033,1520, 'delayed_target_on','Geplant für','datetime',9,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(10033,1600, 'is_enabled','Aktiv','int',19,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10033,1700, 'created_on','Erstellt am','datetime',9,'{"disabled": true}', @out_value);

/* iot_energy_counter */
call api_proc_create_table_field_instance(10036,100, 'id','ID','int',14,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(10036,150, 'device_channel_id','Gerätekanal (Shelly)','int',@control_search,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10036,200, 'device_id','Gerät (Shelly)','string',@control_search,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(10036,300, 'channel','Kanal','string',1,'{"disabled": true}', @out_value);
/* existing installations: device and channel come from the device channel */
UPDATE api_table_field SET control_config='{"disabled": true}' WHERE table_id=10036 AND name IN ('device_id','channel');
call api_proc_create_table_field_instance(10036,400, 'sensor_id','Sensor (kWh je Stunde)','string',@control_search,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10036,500, 'last_total','Letzter Zählerstand (Wh)','string',1,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(10036,600, 'last_on','Letzte Meldung','datetime',9,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(10036,700, 'hour_wh','Laufende Stunde (Wh)','string',1,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(10036,800, 'last_ts','Letzte Meldung (Unixzeit)','string',1,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(10036,900, 'is_enabled','Aktiv','int',19,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10036,1000, 'created_on','Erstellt am','datetime',9,'{"disabled": true}', @out_value);

/* iot_rule */
call api_proc_create_table_field_instance(10034,100, 'id','ID','int',14,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(10034,200, 'name','Bezeichnung','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10034,300, 'trigger_datapoint_id','Auslöser','int',@control_search,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10034,400, 'trigger_value','Auslösewert','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10034,500, 'action_datapoint_id','Ziel-Datenpunkt','int',@control_search,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10034,600, 'action_value','Schaltbefehl (on/off/toggle)','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10034,604, 'delayed_action_value','Verzögerter Schaltbefehl (on/off)','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10034,606, 'delay','Verzögerung (Minuten)','int',14,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10034,610, 'condition_datapoint_id','Bedingung: Datenpunkt','int',@control_search,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10034,620, 'condition_operator','Bedingung: Vergleich (=, !=, <, >)','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10034,630, 'condition_value','Bedingung: Wert','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10034,700, 'sorting','Reihenfolge','int',14,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10034,800, 'is_enabled','Aktiv','int',19,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10034,900, 'created_on','Erstellt am','datetime',9,'{"disabled": true}', @out_value);

/* iot_datapoint_capability */
call api_proc_create_table_field_instance(10035,100, 'id','Kürzel','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10035,200, 'name','Bezeichnung','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10035,300, 'is_enabled','Aktiv','int',19,'{"disabled": false}', @out_value);

/* iot_device_routing */
call api_proc_create_table_field_instance(10017,100, 'id','ID','int',14,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(10017,200, 'internal_device_id','Interne ID','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10017,300, 'external_device_id','Externe ID','string',@control_search,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10017,400, 'description','Bezeichnung im Dashboard','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10017,500, 'show_dashboard','Anzeige im Dashboard','int',19,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10017,600, 'dashboard_pos','Dashboard Pos','int',14,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10017,700, 'created_on','Erstellt am','datetime',9,'{"disabled": true}', @out_value);

/* localtion */
call api_proc_create_table_field_instance(10008,100, 'id','ID','int',14,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(10008,100, 'name','Name','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10008,100, 'local_gateway_url','Gateway URL (HTTP)','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10008,100, 'local_gateway_topic','Gateway Topic (MQTT)','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10008,100, 'local_gateway_protocol','Gateway Protokoll','string',20,'{"disabled": false}', @out_value);
UPDATE api_table_field SET control_config='{"listitems": "mqtt;MQTT|http;HTTP"}' WHERE id=@out_value;

/* iot_node */
call api_proc_create_table_field_instance(10006,100, 'id','ID','int',14,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(10006,200, 'name','Name','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10006,300, 'last_error_code','Letzter Fehlercode','int',14,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(10006,400, 'ip_address','IP Adresse','string',1,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(10006,500, 'last_heard_on','Zuletzt gehört','datetime',9,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(10006,600, 'status_id','Status','int',@control_search,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10006,700, 'location_id','Ort','int',@control_search,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10006,800, 'display_template','Display (jinja)','string',18,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10006,900, 'version','Version','string',1,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(10006,1000, 'define_onewire','#define onewire','int',19,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10006,1100, 'define_dht','#define dht','int',19,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10006,1200, 'define_dht_type','#define dht_type','string',20,'{"listitems": "DHT11;DHT11|DHT22;DHT22", "disabled": false}', @out_value);
call api_proc_create_table_field_instance(10006,1300, 'define_lightness','#define lightness','int',19,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10006,1400, 'define_rainfall','#define rainfall','int',19,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10006,1500, 'define_display','#define display','int',19,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10006,1600, 'define_mqtt','#define mqtt','int',19,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10006,1700, 'define_http','#define http','int',19,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10006,1800, 'define_https','#define https','int',19,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10006,1900, 'define_ota','#define ota','int',19,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10006,2000, 'define_bmp','#define bmp','int',19,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10006,2100, 'define_espnow_sub','#define espnow_sub','int',19,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10006,2200, 'define_espnow_pub','#define espnow_pub','int',19,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10006,2300, 'define_mlx90614','#define mlx90614','int',19,'{"disabled": false}', @out_value);

/* sensor change */
call api_proc_create_table_field_instance(10020,100, 'id','ID','int',14,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(10020,100, 'change_subject','Subject','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10020,100, 'sensor_id','Sensor','string',@control_search,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10020,100, 'change_date','Datum','datetime',9,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10020,100, 'change_text','Text','string',18,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10020,100, 'created_on','Erstellt am','datetime',9,'{"disabled": true}', @out_value);

/* dew_point_sensor */
DELETE FROM api_table_field WHERE table_id=10021;
call api_proc_create_table_field_instance(10021,100, 'id','ID','int',14,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(10021,200, 'name','Bezeichnung','int',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10021,300, 'temp_sensor_id','Temperatur Sensor (Eingang)','int',@control_search,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10021,400, 'rel_hum_sensor_id','Rel. Luftfeuchte Sensor (Eingang)','int',@control_search,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10021,500, 'dew_point_sensor_id','Taupunkt Sensor (Ausgang)','int',@control_search,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10021,500, 'abs_hum_sensor_id','Abs. Luftfeuchte Sensor (Ausgang)','int',@control_search,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10021,800, 'created_on','Erstellt am','datetime',9,'{"disabled": true}', @out_value);

/* device_channel */
call api_proc_create_table_field_instance(10022,100, 'id','ID','int',14,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(10022,200, 'name','Bezeichnung','int',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10022,300, 'device_id','Device','string',@control_search,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10022,400, 'channel','Kanal (Device)','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10022,500, 'channel_value','Last value','string',1,'{"disabled": false}', @out_value);


INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,solution_id)
    VALUES
    (10000,10000,-1,-1,0,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,solution_id)
    VALUES
    (10000,10001,0,-1,0,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,solution_id)
    VALUES
    (10000,10002,0,-1,0,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,solution_id)
    VALUES
    (10000,10003,0,-1,0,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,solution_id)
    VALUES
    (10000,10004,0,-1,0,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,solution_id)
    VALUES
    (10000,10005,-1,-1,0,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,solution_id)
    VALUES
    (10000,10006,0,-1,0,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,solution_id)
    VALUES
    (10000,10007,0,-1,0,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,solution_id)
    VALUES
    (10000,10008,0,-1,0,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,solution_id)
    VALUES
    (10000,10009,0,-1,0,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,solution_id)
    VALUES
    (10000,10010,-1,-1,0,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,solution_id)
    VALUES
    (10000,10011,0,-1,0,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,solution_id)
    VALUES
    (10000,10012,-1,-1,-1,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,solution_id)
    VALUES
    (10000,10013,0,-1,0,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,solution_id)
    VALUES
    (10000,10014,0,-1,0,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,solution_id)
    VALUES
    (10000,10015,0,-1,0,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,solution_id)
    VALUES
    (10000,10016,0,-1,0,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,solution_id)
    VALUES
    (10000,10018,0,-1,0,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,solution_id)
    VALUES
    (10000,10018,0,-1,0,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,solution_id)
    VALUES
    (10000,10019,0,-1,0,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,solution_id)
    VALUES
    (10000,10020,0,-1,0,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,solution_id)
    VALUES
    (10000,10021,0,-1,0,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,solution_id)
    VALUES
    (10000,10022,0,-1,0,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,solution_id)
    VALUES
    (10000,51,0,-1,0,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,solution_id)
    VALUES
    (10000,10024,0,-1,-1,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,solution_id)
    VALUES
    (10000,10025,0,-1,0,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,solution_id)
    VALUES
    (10000,10026,0,-1,0,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,solution_id)
    VALUES
    (10000,10027,0,-1,0,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,solution_id)
    VALUES
    (10000,10028,-1,-1,-1,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,solution_id)
    VALUES
    (10000,10029,0,-1,0,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,solution_id)
    VALUES
    (10000,10030,-1,-1,-1,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,solution_id)
    VALUES
    (10000,10031,0,-1,0,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,solution_id)
    VALUES
    (10000,10032,0,-1,0,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,solution_id)
    VALUES
    (10000,10033,0,-1,-1,10000);
/* existing installations: IoTSrv switches datapoints from a dashboard (target_value, iot_datapoint_set) */
UPDATE api_group_permission SET mode_update=-1 WHERE group_id=10000 AND table_id=10033;
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,solution_id)
    VALUES
    (10000,10035,0,-1,0,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,solution_id)
    VALUES
    (10000,10036,0,-1,0,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,solution_id)
    VALUES
    (10000,10034,0,-1,0,10000);



/* Admin */
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,mode_delete,solution_id)
    VALUES
    (10001,10000,-1,-1,-1,-1,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,mode_delete,solution_id)
    VALUES
    (10001,10001,-1,-1,-1,-1,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,mode_delete,solution_id)
    VALUES
    (10001,10002,-1,-1,-1,-1,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,mode_delete,solution_id)
    VALUES
    (10001,10003,-1,-1,-1,-1,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,mode_delete,solution_id)
    VALUES
    (10001,10004,-1,-1,-1,-1,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,mode_delete,solution_id)
    VALUES
    (10001,10005,-1,-1,-1,-1,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,mode_delete,solution_id)
    VALUES
    (10001,10006,-1,-1,-1,-1,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,mode_delete,solution_id)
    VALUES
    (10001,10007,-1,-1,-1,-1,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,mode_delete,solution_id)
    VALUES
    (10001,10008,-1,-1,-1,-1,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,mode_delete,solution_id)
    VALUES
    (10001,10009,-1,-1,-1,-1,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,mode_delete,solution_id)
    VALUES
    (10001,10010,-1,-1,-1,-1,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,mode_delete,solution_id)
    VALUES
    (10001,10011,-1,-1,-1,-1,10000);

INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,mode_delete,solution_id)
    VALUES
    (10001,10012,-1,-1,-1,-1,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,mode_delete,solution_id)
    VALUES
    (10001,10013,-1,-1,-1,-1,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,mode_delete,solution_id)
    VALUES
    (10001,10014,-1,-1,-1,-1,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,mode_delete,solution_id)
    VALUES
    (10001,10015,-1,-1,-1,-1,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,mode_delete,solution_id)
    VALUES
    (10001,10016,-1,-1,-1,-1,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,mode_delete,solution_id)
    VALUES
    (10001,10017,-1,-1,-1,-1,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,mode_delete,solution_id)
    VALUES
    (10001,10018,-1,-1,-1,-1,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,mode_delete,solution_id)
    VALUES
    (10001,10019,-1,-1,-1,-1,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,mode_delete,solution_id)
    VALUES
    (10001,10020,-1,-1,-1,-1,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,mode_delete,solution_id)
    VALUES
    (10001,10021,-1,-1,-1,-1,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,mode_delete,solution_id)
    VALUES
    (10001,10022,-1,-1,-1,-1,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,mode_delete,solution_id)
    VALUES
    (10001,51,-1,-1,-1,-1,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,mode_delete,solution_id)
    VALUES
    (10001,10024,-1,-1,-1,-1,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,mode_delete,solution_id)
    VALUES
    (10001,10025,-1,-1,-1,-1,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,mode_delete,solution_id)
    VALUES
    (10001,10026,-1,-1,-1,-1,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,mode_delete,solution_id)
    VALUES
    (10001,10027,-1,-1,-1,-1,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,mode_delete,solution_id)
    VALUES
    (10001,10028,-1,-1,-1,-1,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,mode_delete,solution_id)
    VALUES
    (10001,10029,-1,-1,-1,-1,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,mode_delete,solution_id)
    VALUES
    (10001,10030,-1,-1,-1,-1,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,mode_delete,solution_id)
    VALUES
    (10001,10031,-1,-1,-1,-1,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,mode_delete,solution_id)
    VALUES
    (10001,10032,-1,-1,-1,-1,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,mode_delete,solution_id)
    VALUES
    (10001,10033,-1,-1,-1,-1,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,mode_delete,solution_id)
    VALUES
    (10001,10035,-1,-1,-1,-1,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,mode_delete,solution_id)
    VALUES
    (10001,10036,-1,-1,-1,-1,10000);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_create,mode_read,mode_update,mode_delete,solution_id)
    VALUES
    (10001,10034,-1,-1,-1,-1,10000);



INSERT IGNORE INTO api_event_handler (id,plugin_module_name,publisher,event,type,sorting,solution_id) 
    VALUES (10000001,'iot_sensor_routing','iot_sensor_data','insert','before',90,10000);

INSERT IGNORE INTO api_event_handler (id,plugin_module_name,publisher,event,type,sorting,solution_id)
    VALUES (10000002,'iot_setlast_value','iot_sensor_data','insert','before',100,10000);

INSERT IGNORE INTO api_event_handler (id,plugin_module_name,publisher,event,type,sorting,solution_id)
    VALUES (10000003,'iot_set_node_status','iot_log','insert','before',100,10000);

INSERT IGNORE INTO api_event_handler (id,plugin_module_name,publisher,event,type,sorting,solution_id)
    VALUES (10000004,'iot_action_display','iot_get_node_display_text','execute','before',100,10000);

INSERT IGNORE INTO api_event_handler (id,plugin_module_name,publisher,event,type,sorting,solution_id)
    VALUES (10000005,'iot_app_start','$app_start','execute','before',100,10000);

INSERT IGNORE INTO api_event_handler (id,plugin_module_name,publisher,event,type,sorting,run_async,solution_id)
    VALUES (10000006,'iot_pl_man_sensor_data','iot_manual_sensor_data','insert','after',100,-1,10000);

-- Smarthome (docs/smarthome-datapoint-rule.md): ersetzt durch iot_datapoint, fuer neue Instanzen nicht mehr angelegt
-- INSERT IGNORE INTO api_event_handler (id,plugin_module_name,publisher,event,type,sorting,run_async,solution_id)
--     VALUES (10000007,'iot_action_gw','iot_action_gw','execute','before',100,0,10000);

-- Smarthome (docs/smarthome-datapoint-rule.md): ersetzt durch iot_datapoint, fuer neue Instanzen nicht mehr angelegt
-- INSERT IGNORE INTO api_event_handler (id,plugin_module_name,publisher,event,type,sorting,run_async,solution_id)
--     VALUES (10000008,'iot_action_shelly_mqtt','iot_action_shelly_mqtt','execute','before',100,0,10000);

-- Smarthome (docs/smarthome-datapoint-rule.md): ersetzt durch iot_datapoint, fuer neue Instanzen nicht mehr angelegt
-- INSERT IGNORE INTO api_event_handler (id,plugin_module_name,publisher,event,type,sorting,run_async,solution_id)
--     VALUES (10000021,'iot_action_dk9mbs_mqtt','iot_action_dk9mbs_mqtt','execute','before',100,0,10000);

-- Smarthome (docs/smarthome-datapoint-rule.md): ersetzt durch iot_datapoint, fuer neue Instanzen nicht mehr angelegt
-- INSERT IGNORE INTO api_event_handler (id,plugin_module_name,publisher,event,type,sorting,run_async,solution_id)
--     VALUES (10000009,'iot_plugin_shelly_sub_switsh_set','iot_shelly','mqtt_message','after',100,0,10000);

-- Smarthome (docs/smarthome-datapoint-rule.md): ersetzt durch iot_datapoint, fuer neue Instanzen nicht mehr angelegt
-- INSERT IGNORE INTO api_event_handler (id,plugin_module_name,publisher,event,type,sorting,run_async,solution_id)
--     VALUES (10000010,'iot_action_device_switch','iot_action_device_switch','execute','before',100,0,10000);

INSERT IGNORE INTO api_event_handler (id,plugin_module_name,publisher,event,type,sorting,run_async,solution_id)
    VALUES (10000011,'iot_plugin_add_portal_params','iot_demo','render_portal_content','before',100,0,10000);

INSERT IGNORE INTO api_event_handler (id,plugin_module_name,publisher,event,type,sorting,solution_id)
    VALUES (10000012,'iot_action_set_last_heard','iot_action_set_last_heard','execute','before',100,10000);

-- Smarthome (docs/smarthome-datapoint-rule.md): ersetzt durch iot_datapoint, fuer neue Instanzen nicht mehr angelegt
-- INSERT IGNORE INTO api_event_handler (id,plugin_module_name,publisher,event,type,sorting,run_async,solution_id)
--     VALUES (10000013,'iot_plugin_dk9mbs_sub_switsh_set','iot_dk9mbs_device_status','mqtt_message','after',100,0,10000);

-- Smarthome: auf bestehenden Instanzen abschalten (geschaltet wird nur noch ueber iot_datapoint, Tuya entfaellt)
UPDATE api_event_handler SET is_enabled=0 WHERE id IN (10000007,10000008,10000009,10000010,10000013,10000021);

INSERT IGNORE INTO api_event_handler (id,plugin_module_name,publisher,event,type,sorting,run_async,solution_id)
    VALUES (10000014,'iot_plugin_set_last_heard','iot_sys_pong','mqtt_message','after',100,0,10000);

INSERT IGNORE INTO api_event_handler(id,plugin_module_name,publisher,event,type,run_async,config,solution_id) 
    VALUES (
        10000015,'api_mqtt_endpoint','iot_sensor_data','insert','after',-1,
        '{"endpoint":"restapi/$instance/solution/iot/event/$publisher/$trigger/$value_sensor_id", "filter": "[\'sensor_id\', \'sensor_value\']"}',
        10000);

INSERT IGNORE INTO api_event_handler (id,plugin_module_name,publisher,event,type,sorting,run_async,solution_id)
    VALUES (10000016,'iot_action_dew_point','iot_action_dew_point','execute','before',100,0,10000);

INSERT IGNORE INTO api_event_handler (id,plugin_module_name,publisher,event,type,sorting,solution_id)
    VALUES (10000017,'iot_plugin_calc_dew_point','iot_sensor_data','insert','before',100,10000);

INSERT IGNORE INTO api_event_handler(id,plugin_module_name,publisher,event,type,run_async,solution_id) 
    VALUES (10000018,'iot_plugin_sensor_watchdog','$timer_every_minute','execute','after',0,10000);

INSERT IGNORE INTO api_event_handler (id,plugin_module_name,publisher,event,type,sorting,run_async,solution_id)
    VALUES (10000019,'iot_plugin_shelly_notify_status','iot_shelly_events','mqtt_message','after',100,0,10000);

INSERT IGNORE INTO api_event_handler (id,plugin_module_name,publisher,event,type,sorting,run_async,solution_id)
    VALUES (10000020,'iot_plugin_shelly_ble_sensor','iot_shelly_ble_events','mqtt_message','after',100,0,10000);

INSERT IGNORE INTO api_event_handler (id,plugin_module_name,publisher,event,type,sorting,run_async,solution_id)
    VALUES (10000050,'iot_sensor_throttle','iot_sensor_data','insert','before',200,0,10000);

INSERT IGNORE INTO api_event_handler (id,plugin_module_name,publisher,event,type,sorting,run_async,solution_id)
    VALUES (10000051,'iot_sensor_throttle','iot_sensor_data','insert','after',200,0,10000);

/* Smarthome (docs/smarthome-datapoint-rule.md, 6.5); 10000057 follows with stage 4 */
INSERT IGNORE INTO api_event_handler (id,plugin_module_name,publisher,event,type,sorting,run_async,solution_id)
    VALUES (10000052,'iot_datapoint_after_update','iot_datapoint','update','after',100,0,10000);

INSERT IGNORE INTO api_event_handler (id,plugin_module_name,publisher,event,type,sorting,run_async,solution_id)
    VALUES (10000053,'iot_rule_execute','iot_rule_execute','execute','before',100,0,10000);

INSERT IGNORE INTO api_event_handler (id,plugin_module_name,publisher,event,type,sorting,run_async,solution_id)
    VALUES (10000054,'iot_rule_validate','iot_rule','insert','before',100,0,10000);

INSERT IGNORE INTO api_event_handler (id,plugin_module_name,publisher,event,type,sorting,run_async,solution_id)
    VALUES (10000055,'iot_rule_validate','iot_rule','update','before',100,0,10000);

INSERT IGNORE INTO api_event_handler (id,plugin_module_name,publisher,event,type,sorting,run_async,solution_id)
    VALUES (10000056,'iot_datapoint_shelly','iot_shelly_events','mqtt_message','after',110,0,10000);

INSERT IGNORE INTO api_event_handler (id,plugin_module_name,publisher,event,type,sorting,run_async,solution_id)
    VALUES (10000059,'iot_plugin_xsense_sensor','iot_xsense','mqtt_message','after',100,0,10000);

INSERT IGNORE INTO api_event_handler (id,plugin_module_name,publisher,event,type,sorting,run_async,solution_id)
    VALUES (10000067,'iot_plugin_shelly_bthome','iot_shelly_bthome','mqtt_message','after',100,0,10000);

/* sorting 200: after switching */
INSERT IGNORE INTO api_event_handler (id,plugin_module_name,publisher,event,type,sorting,run_async,solution_id)
    VALUES (10000068,'iot_plugin_shelly_energy','iot_shelly_events','mqtt_message','after',200,0,10000);

INSERT IGNORE INTO api_event_handler (id,plugin_module_name,publisher,event,type,sorting,run_async,solution_id)
    VALUES (10000069,'iot_energy_counter_channel','iot_energy_counter','insert','before',100,0,10000);
INSERT IGNORE INTO api_event_handler (id,plugin_module_name,publisher,event,type,sorting,run_async,solution_id)
    VALUES (10000070,'iot_energy_counter_channel','iot_energy_counter','update','before',100,0,10000);

INSERT IGNORE INTO api_event_handler (id,plugin_module_name,publisher,event,type,sorting,run_async,solution_id)
    VALUES (10000058,'iot_datapoint_pending_timeout','$timer_every_minute','execute','after',100,0,10000);

INSERT IGNORE INTO api_event_handler (id,plugin_module_name,publisher,event,type,sorting,run_async,solution_id)
    VALUES (10000071,'iot_datapoint_delayed_target','$timer_every_minute','execute','after',90,0,10000);

INSERT IGNORE INTO api_event_handler (id,plugin_module_name,publisher,event,type,sorting,run_async,solution_id)
    VALUES (10000060,'iot_datapoint_channel','iot_datapoint','insert','before',100,0,10000);

INSERT IGNORE INTO api_event_handler (id,plugin_module_name,publisher,event,type,sorting,run_async,solution_id)
    VALUES (10000061,'iot_datapoint_channel','iot_datapoint','update','before',100,0,10000);

INSERT IGNORE INTO api_event_handler (id,plugin_module_name,publisher,event,type,sorting,run_async,solution_id)
    VALUES (10000062,'iot_device_channel_after_update','iot_device_channel','update','after',100,0,10000);

/* Action iot_datapoint_set and MCP tool smarthome_set_datapoint (docs/smarthome-datapoint-rule.md, 6.6) */
INSERT IGNORE INTO api_event_handler (id,plugin_module_name,publisher,event,type,sorting,run_async,solution_id)
    VALUES (10000066,'iot_datapoint_set','iot_datapoint_set','execute','before',100,0,10000);

SET @set_datapoint_description='Schaltet ein echtes Gerät im Haus (Lampe, Steckdose, Relais) über seinen Datenpunkt, value on, off oder toggle. Zum Schalten immer ack=false: ein Befehl geht an das Gerät, ack_state ist danach meist pending, die Bestätigung kommt nach wenigen Sekunden (get_record auf iot_datapoint, ack_state ack oder nack). Verzögert: delayed_target_value mit delay in Minuten, z. B. value=on, delayed_target_value=off, delay=10 für 10 Minuten an, ohne value nur später schalten. Die restapi führt das selbst aus, nicht warten. Ein Aufruf ohne delay löscht den Plan. ack=true schaltet NICHTS: setzt Soll- und Istwert nur in der Datenbank, Regeln laufen wie bei einer Rückmeldung. Nur für Datenpunkte ohne Gerät (device_id, sensor_id, iob_state und action leer) oder wenn der Nutzer ausdrücklich sagt, dass das Gerät schon so steht. Datenpunkte mit query_records auf iot_datapoint (capability = switch) suchen.';
SET @set_datapoint_input='{"type": "object", "properties": {"datapoint_id": {"type": "integer", "description": "id des Datenpunkts (iot_datapoint) mit capability switch"}, "value": {"type": "string", "enum": ["on", "off", "toggle"], "description": "on, off oder toggle (aus dem Istwert berechnet). Darf nur fehlen, wenn delayed_target_value und delay gesetzt sind"}, "ack": {"type": "boolean", "default": false, "description": "false: schalten (Befehl an das Gerät). true: nichts senden, nur als bestätigt eintragen"}, "delayed_target_value": {"type": "string", "enum": ["on", "off"], "description": "Wert, der nach delay Minuten gesetzt wird, nur zusammen mit delay"}, "delay": {"type": "integer", "minimum": 1, "maximum": 525600, "description": "Verzögerung in Minuten für delayed_target_value"}}, "required": ["datapoint_id"], "additionalProperties": false}';
SET @set_datapoint_output='{"type": "object", "properties": {"datapoint_id": {"type": "integer"}, "name": {"type": "string"}, "target_value": {"type": ["string", "null"], "description": "Sollwert"}, "actual_value": {"type": ["string", "null"], "description": "Istwert"}, "ack_state": {"type": ["string", "null"], "description": "ack, pending oder nack"}, "sent": {"type": "boolean", "description": "true: ein Befehl wurde an das Gerät gesendet"}, "delayed_target_value": {"type": ["string", "null"], "description": "geplanter Sollwert"}, "delayed_target_on": {"type": ["string", "null"], "description": "Zeitpunkt, zu dem der geplante Sollwert gesetzt wird"}}, "required": ["datapoint_id", "name", "target_value", "actual_value", "ack_state", "sent", "delayed_target_value", "delayed_target_on"]}';
INSERT IGNORE INTO api_mcp_tool(name,description,action,input_schema,output_schema,is_read_only,is_agent_default,solution_id)
    VALUES ('smarthome_set_datapoint',@set_datapoint_description,'iot_datapoint_set',@set_datapoint_input,@set_datapoint_output,0,0,10000);
/* existing installations: delayed target value */
UPDATE api_mcp_tool SET description=@set_datapoint_description, input_schema=@set_datapoint_input, output_schema=@set_datapoint_output
    WHERE name='smarthome_set_datapoint' AND input_schema NOT LIKE '%delayed_target_value%';

/* State of the datapoints for a dashboard (docs/smarthome-datapoint-rule.md, 6.5), after iot_datapoint_after_update */
INSERT IGNORE INTO api_event_handler (id,plugin_module_name,publisher,event,type,sorting,run_async,solution_id)
    VALUES (10000063,'iot_datapoint_publish_state','iot_datapoint','insert','after',200,0,10000);
INSERT IGNORE INTO api_event_handler (id,plugin_module_name,publisher,event,type,sorting,run_async,solution_id)
    VALUES (10000064,'iot_datapoint_publish_state','iot_datapoint','update','after',200,0,10000);
INSERT IGNORE INTO api_event_handler (id,plugin_module_name,publisher,event,type,sorting,run_async,solution_id)
    VALUES (10000065,'iot_datapoint_publish_state','iot_datapoint','delete','after',200,0,10000);

INSERT IGNORE INTO api_setting (setting,value,description,solution_id)
    VALUES ('iot.datapoint.pending_timeout_sec','30','Smarthome: seconds until a sent target value without confirmation becomes nack',10000);




-- Navigation in drei Apps: IoT Smarthome (10001), IoT Agenten (10002), IoT Einrichtung (10000).
-- Die Zeilen der Lösung werden oben gelöscht und hier neu angelegt.
INSERT IGNORE INTO api_ui_app (id, name,description,home_url,solution_id)
VALUES (
10000,'IoT Einrichtung','Sensoren, Aktoren, Nodes und Routing','/ui/v1.0/data/view/iot_sensor/default?app_id=10000',10000);

INSERT IGNORE INTO api_ui_app (id, name,description,home_url,solution_id)
VALUES (
10001,'IoT Smarthome','Regeln, Datenpunkte, Räume und Etagen','/ui/v1.0/data/view/iot_datapoint/default?app_id=10001',10000);

INSERT IGNORE INTO api_ui_app (id, name,description,home_url,solution_id)
VALUES (
10002,'IoT Agenten','Agenten, Agenten-Rechner und Benachrichtigungen','/ui/v1.0/data/view/iot_agent/default?app_id=10002',10000);

INSERT IGNORE INTO api_ui_app_nav_item(id, app_id,name,url,type_id,solution_id) VALUES (
10000,10000,'Sensoren','/ui/v1.0/data/view/iot_sensor/default',1,10000);

INSERT IGNORE INTO api_ui_app_nav_item(id, app_id,name,url,type_id,solution_id) VALUES (
10001,10000,'Sensor Daten (avg)','/ui/v1.0/data/view/iot_sensor_data/default',1,10000);

INSERT IGNORE INTO api_ui_app_nav_item(id, app_id,name,url,type_id,solution_id) VALUES (
10002,10000,'Nodes','/ui/v1.0/data/view/iot_node/default',1,10000);

INSERT IGNORE INTO api_ui_app_nav_item(id, app_id,name,url,type_id,solution_id) VALUES (
10003,10000,'Logs','/ui/v1.0/data/view/iot_log/default',1,10000);

INSERT IGNORE INTO api_ui_app_nav_item(id, app_id,name,url,type_id,solution_id) VALUES (
10004,10000,'Routing','/ui/v1.0/data/view/iot_sensor_routing/default',1,10000);

INSERT IGNORE INTO api_ui_app_nav_item(id, app_id,name,url,type_id,solution_id) VALUES (
10005,10000,'Locations','/ui/v1.0/data/view/iot_location/default',1,10000);

INSERT IGNORE INTO api_ui_app_nav_item(id, app_id,name,url,type_id,solution_id) VALUES (
10006,10000,'Sensor Typen','/ui/v1.0/data/view/iot_sensor_type/default',1,10000);

INSERT IGNORE INTO api_ui_app_nav_item(id, app_id,name,url,type_id,solution_id) VALUES (
10007,10000,'Zählerstandserfassung','/ui/v1.0/data/view/iot_manual_sensor_data/default',1,10000);

INSERT IGNORE INTO api_ui_app_nav_item(id, app_id,name,url,type_id,solution_id) VALUES (
10008,10000,'Status werte Zählerstandserfassung','/ui/v1.0/data/view/iot_manual_sensor_data_status/default',1,10000);

INSERT IGNORE INTO api_ui_app_nav_item(id, app_id,name,url,type_id,solution_id) VALUES (
10009,10000,'Aktoren','/ui/v1.0/data/view/iot_device/default',1,10000);

INSERT IGNORE INTO api_ui_app_nav_item(id, app_id,name,url,type_id,solution_id) VALUES (
10010,10000,'Kategorien Mapping','/ui/v1.0/data/view/iot_device_categorie_class_mapping/default',1,10000);

INSERT IGNORE INTO api_ui_app_nav_item(id, app_id,name,url,type_id,solution_id) VALUES (
10011,10000,'Device Routing','/ui/v1.0/data/view/iot_device_routing/default',1,10000);

INSERT IGNORE INTO api_ui_app_nav_item(id, app_id,name,url,type_id,solution_id) VALUES (
10012,10000,'Sensor Changes','/ui/v1.0/data/view/iot_sensor_change/default',1,10000);

INSERT IGNORE INTO api_ui_app_nav_item(id, app_id,name,url,type_id,solution_id) VALUES (
10013,10000,'Taupunkt Sensoren','/ui/v1.0/data/view/iot_dew_point_sensor/default',1,10000);

INSERT IGNORE INTO api_ui_app_nav_item(id, app_id,name,url,type_id,solution_id) VALUES (
10014,10002,'Agenten Rechner','/ui/v1.0/data/view/iot_agent_host/default',1,10000);

INSERT IGNORE INTO api_ui_app_nav_item(id, app_id,name,url,type_id,solution_id) VALUES (
10015,10002,'Agenten Konfiguration','/ui/v1.0/data/view/iot_agent_config/default',1,10000);

INSERT IGNORE INTO api_ui_app_nav_item(id, app_id,name,url,type_id,solution_id) VALUES (
10016,10002,'Agenten','/ui/v1.0/data/view/iot_agent/default',1,10000);

INSERT IGNORE INTO api_ui_app_nav_item(id, app_id,name,url,type_id,solution_id) VALUES (
10017,10002,'Agenten Status','/ui/v1.0/data/view/iot_agent_status/default',1,10000);

INSERT IGNORE INTO api_ui_app_nav_item(id, app_id,name,url,type_id,solution_id) VALUES (
10018,10002,'Benachrichtigungen','/ui/v1.0/data/view/iot_notification/default',1,10000);

INSERT IGNORE INTO api_ui_app_nav_item(id, app_id,name,url,type_id,solution_id) VALUES (
10019,10001,'Räume','/ui/v1.0/data/view/iot_room/default',1,10000);

INSERT IGNORE INTO api_ui_app_nav_item(id, app_id,name,url,type_id,solution_id) VALUES (
10020,10001,'Etagen','/ui/v1.0/data/view/iot_floor/default',1,10000);

INSERT IGNORE INTO api_ui_app_nav_item(id, app_id,name,url,type_id,solution_id) VALUES (
10021,10001,'Datenpunkte','/ui/v1.0/data/view/iot_datapoint/default',1,10000);

INSERT IGNORE INTO api_ui_app_nav_item(id, app_id,name,url,type_id,solution_id) VALUES (
10022,10001,'Regeln','/ui/v1.0/data/view/iot_rule/default',1,10000);

INSERT IGNORE INTO api_ui_app_nav_item(id, app_id,name,url,type_id,solution_id) VALUES (
10023,10001,'Fähigkeiten','/ui/v1.0/data/view/iot_datapoint_capability/default',1,10000);

INSERT IGNORE INTO api_ui_app_nav_item(id, app_id,name,url,type_id,solution_id) VALUES (
10024,10001,'Energiezähler','/ui/v1.0/data/view/iot_energy_counter/default',1,10000);


INSERT IGNORE INTO api_mqtt_message_bus (id, topic, regex, alias, solution_id) VALUES (100000001, '+/rpc', '^shelly.*/rpc$', 'iot_shelly/',10000);
UPDATE api_mqtt_message_bus SET regex='^shelly.*-[0-9a-z]{12,}\/rpc$' WHERE id=100000001 AND regex='^shelly.*/rpc$' AND solution_id=10000;

INSERT IGNORE INTO api_mqtt_message_bus (id, topic, regex, alias, solution_id) VALUES (100000002, 'restapi/solution/iot/sys/node/pong', '^restapi/solution/iot/sys/node/pong$', 'iot_sys_pong/',10000);
INSERT IGNORE INTO api_mqtt_message_bus (id, topic, regex, alias, solution_id) VALUES (100000003, 'restapi/solution/iot/dk9mbs/status/rpc', '^restapi/solution/iot/dk9mbs/status/rpc$', 'iot_dk9mbs_device_status/',10000);
INSERT IGNORE INTO api_mqtt_message_bus (id, topic, regex, alias, solution_id) VALUES (100000004, '+/events/rpc', '^shelly.*/events/rpc$', 'iot_shelly_events/',10000);
INSERT IGNORE INTO api_mqtt_message_bus (id, topic, regex, alias, solution_id) VALUES (100000005, 'shelly/ble/gateway/+', '^shelly/ble/gateway/.{17}$', 'iot_shelly_ble_events/',10000);

-- Smarthome (docs/smarthome-datapoint-rule.md): Broker-Profil smarthome (interner Mosquitto).
-- Leer und inaktiv angelegt, Host und Zugangsdaten werden auf der Instanz im UI eingetragen.
INSERT IGNORE INTO api_mqtt_broker (id, name, host, is_enabled, solution_id) VALUES ('smarthome', 'Smarthome (interner Mosquitto)', '', 0, 10000);

-- Smarthome: X-Sense-Rauchmelder (Basis SBS50, Home-Assistant-MQTT), nur Topics der Basis
INSERT IGNORE INTO api_mqtt_message_bus (id, topic, regex, alias, broker_id, solution_id)
    VALUES (100000006, 'homeassistant/binary_sensor/#', '^homeassistant/binary_sensor/SBS50[^/]*/[^/]+/(state|config)$', 'iot_xsense/', 'smarthome', 10000);

-- Smarthome: BTHome-Geräte (Shelly BLU) über das BLE-Script des ioBroker-Shelly-Adapters
INSERT IGNORE INTO api_mqtt_message_bus (id, topic, regex, alias, broker_id, solution_id)
    VALUES (100000007, '+/events/ble', '^[^/]+/events/ble$', 'iot_shelly_bthome/', 'smarthome', 10000);

-- Smarthome: weitere Spuren auf denselben Broker, für Bluetooth und für alles, was warten darf (docs/smarthome-datapoint-rule.md, 3.4).
-- Profile leer und inaktiv, Eintrag inaktiv: erst nach der Einrichtung einschalten.
INSERT IGNORE INTO api_mqtt_broker (id, name, host, is_enabled, solution_id) VALUES ('smarthome_ble', 'Smarthome Bluetooth (interner Mosquitto)', '', 0, 10000);
INSERT IGNORE INTO api_mqtt_broker (id, name, host, is_enabled, solution_id) VALUES ('smarthome_sensor', 'Smarthome Sensoren (interner Mosquitto)', '', 0, 10000);
INSERT IGNORE INTO api_mqtt_message_bus (id, topic, regex, payload_regex, alias, broker_id, is_enabled, solution_id)
    VALUES (100000008, '+/events/rpc', '^shelly.*/events/rpc$', '^(?!.*"method":\\s*"Notify\\w*".*"(output|events)":)(?!(?=.*"method":\\s*"NotifyStatus")(?=.*"counts":)(?!.*"(aenergy|total_act_energy|wifi|eth|sys|ver)":))', 'iot_shelly_events/', 'smarthome_sensor', 0, 10000);

-- Smarthome: Bewegungsmelder (BTHome-Kennung 21, 01 = Bewegung, 00 = keine) und Tür-/Fensterkontakte (2d, 01 = offen,
-- 00 = zu, danach 3f mit dem Drehwinkel) sowie Taster (3a je Taste, nach Kopf und Batterie nichts anderes) laufen in der
-- schnellen Spur smarthome, 100000007 behält alle übrigen
-- Bluetooth-Meldungen (docs/smarthome-datapoint-rule.md, 3.4). Beide Filter gehören zusammen: ohne den bei 100000007
-- liefen diese Meldungen doppelt, ohne 100000009 gingen sie verloren.
INSERT IGNORE INTO api_mqtt_message_bus (id, topic, regex, payload_regex, alias, broker_id, solution_id)
    VALUES (100000009, '+/events/ble', '^[^/]+/events/ble$', '"payload":\\s*"([0-9a-fA-F]*(210[01]|2[dD]0[01]3[fF][0-9a-fA-F]{4})|4[04]00[0-9a-fA-F]{2}(01[0-9a-fA-F]{2})?(3[aA][0-9a-fA-F]{2}){1,8})"', 'iot_shelly_bthome/', 'smarthome', 10000);
-- Die Filter setzt jedes Einspielen neu, aber nur bei Einträgen dieser Lösung (solution_id=10000).
-- Wer einen Eintrag selbst pflegen will, stellt ihn auf die Lösung customizing, dann bleibt er unangetastet.
UPDATE api_mqtt_message_bus SET payload_regex='"payload":\\s*"([0-9a-fA-F]*(210[01]|2[dD]0[01]3[fF][0-9a-fA-F]{4})|4[04]00[0-9a-fA-F]{2}(01[0-9a-fA-F]{2})?(3[aA][0-9a-fA-F]{2}){1,8})"'
    WHERE id=100000009 AND solution_id=10000;
UPDATE api_mqtt_message_bus SET payload_regex='^(?!.*"payload":\\s*"([0-9a-fA-F]*(210[01]"|2[dD]0[01]3[fF][0-9a-fA-F]{4}"|45[0-9a-fA-F]{4}45[0-9a-fA-F]{4}54)|4[04]00[0-9a-fA-F]{2}(01[0-9a-fA-F]{2})?(3[aA][0-9a-fA-F]{2}){1,8}"))'
    WHERE id=100000007 AND solution_id=10000;

-- Smarthome: Meldungen, die niemand auswertet, gar nicht erst annehmen (docs/smarthome-datapoint-rule.md, 3.4):
-- Bluetooth der Heizkörperthermostate (Shelly BLU TRV, 100000005 und oben 100000007) und reine Schaltzähler
-- "counts" der Shellys (100000008).
UPDATE api_mqtt_message_bus SET payload_regex='^(?!.*"temperature":\\s*\\[)'
    WHERE id=100000005 AND solution_id=10000;
UPDATE api_mqtt_message_bus SET payload_regex='^(?!.*"method":\\s*"Notify\\w*".*"(output|events)":)(?!(?=.*"method":\\s*"NotifyStatus")(?=.*"counts":)(?!.*"(aenergy|total_act_energy|wifi|eth|sys|ver)":))'
    WHERE id=100000008 AND solution_id=10000;

-- Smarthome: Shelly-Meldungen kommen vom internen Broker (docs/smarthome-datapoint-rule.md, 3.3)
UPDATE api_mqtt_message_bus SET broker_id='smarthome' WHERE id=100000004 AND solution_id=10000;
-- Thermometer (BLE-Gateway) in die langsame Spur: ein Messwert belegt die Spur mehrere Sekunden, Tastendrücke mussten
-- darauf warten (3.4). Ist das Profil smarthome_sensor nicht eingerichtet, bleibt der Eintrag auf smarthome.
UPDATE api_mqtt_message_bus SET broker_id=IF(EXISTS(SELECT 1 FROM api_mqtt_broker WHERE id='smarthome_sensor' AND is_enabled=-1 AND host<>''), 'smarthome_sensor', 'smarthome')
    WHERE id=100000005 AND solution_id=10000;

-- Beschreibung KI: für welche Geräte ein Eintrag gilt und was er filtert. Wird bei jedem Einspielen überschrieben,
-- außer bei Einträgen der Lösung customizing. Änderungen deshalb hier machen. Braucht eine restapi mit dem Feld description.
UPDATE api_mqtt_message_bus SET description='Gilt für: Shellys mit Schaltausgang. Befehle an die Geräte (Topic <Shelly-ID>/rpc). Der Regex lässt nur Geräte-IDs zu, die mit shelly beginnen und auf mindestens 12 Zeichen aus Ziffern und Kleinbuchstaben enden. Kein Filter auf den Inhalt. Gehört zum alten Plugin iot_plugin_shelly_sub_switsh_set, das nicht mehr registriert wird.' WHERE id=100000001 AND solution_id=10000;
UPDATE api_mqtt_message_bus SET description='Gilt für: selbst gebaute dk9mbs-Sensorknoten. Lebenszeichen der Knoten (Pong). Kein Filter auf den Inhalt. Das Plugin iot_plugin_set_last_heard speichert, wann ein Knoten zuletzt gehört wurde, sowie seine Version und IP-Adresse.' WHERE id=100000002 AND solution_id=10000;
UPDATE api_mqtt_message_bus SET description='Gilt für: selbst gebaute dk9mbs-Geräte. Statusmeldungen der Geräte. Kein Filter auf den Inhalt. Gehört zum alten Plugin iot_plugin_dk9mbs_sub_switsh_set, das nicht mehr registriert wird.' WHERE id=100000003 AND solution_id=10000;
UPDATE api_mqtt_message_bus SET description='Gilt für: Shellys mit Schaltausgang (Relais, Steckdosen), Shellys mit Tastereingang (z. B. i4) und Govee-Lampen über Govee2Mqtt. Schnelle Spur (Topic shelly.../events/rpc) für Schaltzustände und Tastendrücke. Ist der Filter auf den Inhalt gesetzt, lässt er nur Notify-Meldungen durch, die output (Schaltausgang) oder events (z. B. Tastendruck) enthalten. Zählerstände und Antworten laufen dann über 100000008, das Gegenstück mit umgekehrtem Filter. Ohne Filter kommen alle Meldungen hier an, dann muss 100000008 inaktiv sein.' WHERE id=100000004 AND solution_id=10000;
UPDATE api_mqtt_message_bus SET description='Gilt für: Shelly-BLU-Geräte (Bluetooth), deren Meldungen ein Shelly als BLE-Gateway mit eigenem Skript schon dekodiert weitergibt (Topic shelly/ble/gateway/<MAC>). Langsame Spur, wenn das Profil smarthome_sensor eingerichtet ist: Messwerte dürfen warten, Tastendrücke nicht. Der Regex verlangt eine MAC-Adresse mit 17 Zeichen.

AUSGESCHLOSSEN durch den Filter auf den Inhalt: Heizkörperthermostate (Shelly BLU TRV).
- Woran erkannt: temperature ist eine Liste mit zwei Werten, z. B. "temperature": [20, 21.5]. Thermometer senden nur einen Wert, z. B. "temperature": 20.7.
- Was dadurch fehlt: Batterie und die beiden Temperaturen des Thermostats aus dieser Bluetooth-Meldung.
- Warum: Den Geräten ist hier kein Sensor zugeordnet, jede Meldung erzeugte nur den Eintrag Sensor not routed in iot_log. Soll- und Isttemperatur sowie Batterie der Thermostate kommen über einen anderen Weg in die Sensoren TRV_... (Namespace shelly.blutrv).

DURCHGELASSEN: alle anderen Geräte, also Thermometer (H&T), Bewegungsmelder und Tür-/Fensterkontakte. Das Plugin iot_plugin_shelly_ble_sensor wertet davon nur Temperatur und Feuchte aus, geschaltet wird über 100000009.

Thermostate wieder annehmen: Filter leeren, auch bei 100000007 anpassen, danach msgservice neu starten. Änderungen am Filter gehören in die install.sql von IoTSensorNet, jedes Einspielen setzt ihn neu. Soll nur diese Instanz abweichen: Lösung auf customizing stellen, dann ändert das Einspielen den Eintrag nicht mehr.' WHERE id=100000005 AND solution_id=10000;
UPDATE api_mqtt_message_bus SET description='Gilt für: X-Sense-Rauchmelder an der Basis SBS50 (Home-Assistant-MQTT). Der Regex lässt nur die Topics state und config von Geräten zu, deren Kennung mit SBS50 beginnt. Kein Filter auf den Inhalt. Meldet Rauch, Störung, Batterie, Lebensende und Funkverbindung.' WHERE id=100000006 AND solution_id=10000;
UPDATE api_mqtt_message_bus SET description='Gilt für: Shelly-BLU-Geräte (Bluetooth, BTHome), bei denen es nicht eilt: Thermometer (H&T). Langsame Spur für Rohdaten, empfangen von einem Shelly mit BLE-Skript (Topic <Präfix>/events/ble). payload ist hexadezimal.

AUSGESCHLOSSEN durch den Filter auf den Inhalt sind vier Arten von Meldungen:
1. Heizkörperthermostate (Shelly BLU TRV), GANZ VERWORFEN, sie laufen auch über keinen anderen Eintrag.
- Woran erkannt: payload enthält zwei Temperaturen direkt hintereinander und danach die Kennung 54, also 45 mit vier Zeichen, 45 mit vier Zeichen, 54. Beispiel: 44002a0164 45be00 45e900 540134.
- Was dadurch fehlt: Batterie und die beiden Temperaturen des Thermostats aus dieser Bluetooth-Meldung.
- Warum: Den Geräten ist kein Sensor zugeordnet, die Werte wurden bisher verworfen, waren aber der größte Teil aller Bluetooth-Meldungen. Soll- und Isttemperatur sowie Batterie kommen über einen anderen Weg in die Sensoren TRV_... (Namespace shelly.blutrv).
2. Bewegungsmelder, laufen über 100000009. Woran erkannt: payload endet auf 2100 oder 2101.
3. Tür-/Fensterkontakte, laufen über 100000009. Woran erkannt: payload endet auf 2d00 oder 2d01 und danach 3f mit vier Zeichen Drehwinkel.
4. Taster (z. B. BLU Wall Switch 4), laufen über 100000009. Woran erkannt: payload enthält nach Kopf, laufender Nummer und Batterie nur noch Tasten, je Taste 3a mit zwei Zeichen. Beispiel: 4400aa 0164 3a01 3a00 3a00 3a00.

DURCHGELASSEN: alles andere, also Thermometer (Temperatur, Feuchte, Batterie).

Die Teile 2 bis 4 sind das Gegenstück zum Filter von 100000009, beide nur zusammen ändern. Thermostate wieder annehmen: den Teil mit 45 und 54 aus dem Filter entfernen, danach msgservice neu starten. Änderungen am Filter gehören in die install.sql von IoTSensorNet, jedes Einspielen setzt ihn neu. Soll nur diese Instanz abweichen: Lösung auf customizing stellen, dann ändert das Einspielen den Eintrag nicht mehr.' WHERE id=100000007 AND solution_id=10000;
UPDATE api_mqtt_message_bus SET description='Gilt für: alle Shellys, vor allem mit Energiemessung, und Govee-Lampen über Govee2Mqtt. Langsame Spur (Topic shelly.../events/rpc) für Zählerstände, Status und Antworten.

AUSGESCHLOSSEN durch den Filter auf den Inhalt sind zwei Arten von Meldungen:
1. Reine Schaltzähler der Shellys, GANZ VERWORFEN, sie laufen auch über keinen anderen Eintrag.
- Woran erkannt: method ist NotifyStatus und die Meldung enthält counts, aber keinen Zählerstand (aenergy, total_act_energy) und keine Angaben zu wifi, eth, sys oder ver. Beispiel: "switch:0": {"counts": {"on_time": 216061, "switch_on": 300}}.
- Was dadurch fehlt: Einschaltdauer (on_time) und Zahl der Schaltvorgänge (switch_on) je Ausgang.
- Warum: Kein Plugin wertet diese Werte aus, sie kommen aber zu jeder vollen Minute von vielen Ausgängen gleichzeitig.
2. Schaltzustände und Tastendrücke, laufen über 100000004. Woran erkannt: Notify-Meldung mit output oder events.

DURCHGELASSEN: alles andere, also alle Zählerstände (kWh), Leistung, WLAN- und Gerätestatus sowie Antworten auf Befehle. Auch eine Meldung, die counts zusammen mit einem Zählerstand enthält, kommt durch.

Teil 2 ist das Gegenstück zum Filter von 100000004, beide nur zusammen einschalten und ändern. Schaltzähler wieder annehmen: den Teil mit counts aus dem Filter entfernen, danach msgservice neu starten. Änderungen am Filter gehören in die install.sql von IoTSensorNet, jedes Einspielen setzt ihn neu. Soll nur diese Instanz abweichen: Lösung auf customizing stellen, dann ändert das Einspielen den Eintrag nicht mehr.' WHERE id=100000008 AND solution_id=10000;
UPDATE api_mqtt_message_bus SET description='Gilt für: Bewegungsmelder (Shelly BLU Motion), Tür-/Fensterkontakte (Shelly BLU Door/Window) und Taster (z. B. Shelly BLU Wall Switch 4), Bluetooth mit BTHome. Schnelle Spur (Topic <Präfix>/events/ble), damit das Licht nicht auf Messwerte wartet. Der Filter auf den Inhalt lässt nur Meldungen durch, deren payload so endet: 2101 (Bewegung) oder 2100 (keine Bewegung) beim Bewegungsmelder, 2d01 (offen) oder 2d00 (zu) und danach 3f mit vier Zeichen Drehwinkel beim Tür-/Fensterkontakt. Bei Tastern enthält payload nach Kopf, laufender Nummer und Batterie nur noch Tasten, je Taste 3a mit zwei Zeichen, z. B. 3a01 für einmal gedrückt. 21, 2d und 3a sind die BTHome-Kennungen für Bewegung, Fenster und Taste. Alles andere läuft über 100000007, das Gegenstück mit umgekehrtem Filter. Beide nur zusammen ändern.' WHERE id=100000009 AND solution_id=10000;


/* Listviews */
INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
10001,'LISTVIEW','default',10001,'id',10000,'<restapi type="select">
    <table name="iot_sensor" alias="s"/>
    <filter type="or">
        <condition field="description" table_alias="s" value="$$query$$" operator=" like "/>
        <condition field="alias" table_alias="s" value="$$query$$" operator=" like "/>
    </filter>
    <orderby>
        <field name="last_value_on" alias="s" sort="DESC"/>
    </orderby>
    <joins>
        <join type="left" table="iot_sensor_type" alias="st" condition="s.type_id=st.id"/>
        <join type="left" table="iot_room" alias="r" condition="s.room_id=r.id"/>
    </joins>
    <select>
        <field name="id" table_alias="s" alias="id" header="ID"/>
        <field name="name" table_alias="st" header="Type"/>
        <field name="description" table_alias="s" header="Description"/>
        <field name="name" table_alias="r" alias="room_name" header="Raum"/>
        <field name="last_value" table_alias="s" header="Value (current)"/>
        <field name="unit" table_alias="s" header="Unit"/>
        <field name="last_value_on" table_alias="s" header="Last value on"/>
    </select>
</restapi>');

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
10002,'SELECTVIEW','default',10001,'id',10000,'<restapi type="select">
    <table name="iot_sensor" alias="s"/>
    <orderby>
        <field name="description" alias="s" sort="ASC"/>
    </orderby>
    <select>
        <field name="id" table_alias="s" alias="id"/>
        <field name="description" table_alias="s" alias="name"/>
    </select>
</restapi>');

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
10003,'LISTVIEW','default',10002,'id',10000,'<restapi type="select">
    <table name="iot_sensor_routing" alias="r"/>
    <filter type="or">
        <condition field="description" alias="r" value="$$query$$" operator=" like "/>
        <condition field="external_sensor_id" alias="r" value="$$query$$" operator=" like "/>
        <condition field="internal_sensor_id" alias="r" value="$$query$$" operator=" like "/>
    </filter>
    <joins>
        <join type="inner" table="iot_sensor_routing_status" alias="rs" condition="r.status_id=rs.id"/>
        <join type="left" table="iot_sensor" alias="s" condition="r.internal_sensor_id=s.id"/>
    </joins>
    <orderby>
        <field name="external_sensor_id" alias="r" sort="ASC"/>
    </orderby>
    <select>
        <field name="id" table_alias="r" alias="id"/>
        <field name="external_sensor_id" table_alias="r"/>
        <field name="internal_sensor_id" table_alias="r"/>
        <field name="description" table_alias="r" alias="Routing"/>
        <field name="description" table_alias="s" alias="Sensor"/>
        <field name="name" table_alias="rs" alias="status"/>
        <field name="last_value_on" table_alias="r"/>
    </select>
</restapi>');

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
10005,'LISTVIEW','default',10003,'id',10000,'<restapi type="select">
    <table name="iot_sensor_routing_status" alias="rs"/>
    <filter type="or">
        <condition field="name" alias="rs" value="$$query$$" operator=" like "/>
    </filter>
    <orderby>
        <field name="id" alias="rs" sort="ASC"/>
    </orderby>
    <select>
        <field name="id" table_alias="rs" alias="id"/>
        <field name="name" table_alias="rs"/>
    </select>
</restapi>');

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
10006,'SELECTVIEW','default',10003,'id',10000,'<restapi type="select">
    <table name="iot_sensor_routing_status" alias="rs"/>
    <filter type="or">
        <condition field="name" alias="rs" value="$$query$$" operator=" like "/>
    </filter>
    <orderby>
        <field name="id" alias="rs" sort="ASC"/>
    </orderby>
    <select>
        <field name="id" table_alias="rs" alias="id"/>
        <field name="name" table_alias="rs" alias="name"/>
    </select>
</restapi>');


INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
10007,'LISTVIEW','default',10004,'id',10000,'<restapi type="select">
    <table name="iot_log_source" alias="l"/>
    <filter type="or">
        <condition field="name" alias="l" value="$$query$$" operator=" like "/>
    </filter>
    <orderby>
        <field name="name" alias="l" sort="ASC"/>
    </orderby>
    <select>
        <field name="id" table_alias="l" alias="id"/>
        <field name="name" table_alias="l"/>
    </select>
</restapi>');

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
10008,'SELECTVIEW','default',10004,'id',10000,'<restapi type="select">
    <table name="iot_log_source" alias="l"/>
    <filter type="or">
        <condition field="name" alias="l" value="$$query$$" operator=" like "/>
    </filter>
    <orderby>
        <field name="name" alias="l" sort="ASC"/>
    </orderby>
    <select>
        <field name="id" table_alias="l" alias="id"/>
        <field name="name" table_alias="l" alias="name"/>
    </select>
</restapi>');


INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
10009,'LISTVIEW','default',10005,'id',10000,'<restapi type="select">
    <table name="iot_log" alias="l"/>
    <filter type="or">
        <condition field="name" alias="l" value="$$query$$" operator=" like "/>
    </filter>
    <orderby>
        <field name="id" alias="l" sort="DESC"/>
    </orderby>
    <select>
        <field name="id" table_alias="l" alias="id"/>
        <field name="name" table_alias="l"/>
        <field name="message" table_alias="l"/>
        <field name="node_id" table_alias="l"/>
        <field name="node_name" table_alias="l"/>
        <field name="ip_address" table_alias="l"/>
        <field name="created_on" table_alias="l"/>
    </select>
</restapi>');


INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
10011,'LISTVIEW','default',10006,'id',10000,'<restapi type="select">
    <table name="iot_node" alias="n"/>
    <filter type="or">
        <condition field="name" alias="n" value="$$query$$" operator=" like "/>
    </filter>
    <orderby>
        <field name="name" alias="n" sort="ASC"/>
    </orderby>
    <joins>
        <join type="inner" table="iot_node_status" alias="ns" condition="n.status_id=ns.id"/>
        <join type="left" table="iot_location" alias="l" condition="n.location_id=l.id"/>
    </joins>
    <select>
        <field name="id" table_alias="n" alias="id" header="ID"/>
        <field name="name" table_alias="n" alias="test" header="Node Name"/>
        <field name="ip_address" table_alias="n" header="IP"/>
        <field name="last_heard_on" table_alias="n" header="Last heard"/>
        <field name="last_error_code" table_alias="n" header="Last Error"/>
        <field name="version" table_alias="n" header="Version"/>
        <field name="name" table_alias="ns" header="Status"/>
        <field name="name" table_alias="l" alias="location_name" header="Location"/>
        <field name="status_id" table_alias="n" header="StatusID"/>
    </select>
</restapi>');

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
10012,'SELECTVIEW','default',10006,'id',10000,'<restapi type="select">
    <table name="iot_node" alias="n"/>
    <orderby>
        <field name="name" alias="n" sort="ASC"/>
    </orderby>
    <select>
        <field name="id" table_alias="n" alias="id"/>
        <field name="name" table_alias="n"/>
    </select>
</restapi>');


INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
10013,'LISTVIEW','default',10007,'id',10000,'<restapi type="select">
    <table name="iot_node_status" alias="n"/>
    <orderby>
        <field name="name" alias="n" sort="ASC"/>
    </orderby>
    <select>
        <field name="id" table_alias="n" alias="id"/>
        <field name="name" table_alias="n" alias="name"/>
    </select>
</restapi>');

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
10014,'SELECTVIEW','default',10007,'id',10000,'<restapi type="select">
    <table name="iot_node_status" alias="n"/>
    <orderby>
        <field name="name" alias="n" sort="ASC"/>
    </orderby>
    <select>
        <field name="id" table_alias="n" alias="id"/>
        <field name="name" table_alias="n" alias="name"/>
    </select>
</restapi>');

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
10015,'LISTVIEW','default',10008,'id',10000,'<restapi type="select">
    <table name="iot_location" alias="l"/>
    <filter type="or">
        <condition field="name" alias="l" value="$$query$$" operator=" like "/>
    </filter>
    <orderby>
        <field name="name" alias="l" sort="ASC"/>
    </orderby>
    <select>
        <field name="id" table_alias="l" alias="id" header="ID"/>
        <field name="name" table_alias="l" alias="test" header="Location"/>
        <field name="local_gateway_protocol" table_alias="l" header="Protokoll"/>

    </select>
</restapi>');

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
10016,'SELECTVIEW','default',10008,'id',10000,'<restapi type="select">
    <table name="iot_location" alias="l"/>
    <filter type="or">
        <condition field="name" alias="l" value="$$query$$" operator=" like "/>
    </filter>
    <orderby>
        <field name="name" alias="l" sort="ASC"/>
    </orderby>
    <select>
        <field name="id" table_alias="l" alias="id"/>
        <field name="name" table_alias="l" alias="name"/>
    </select>
</restapi>');

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
10017,'LISTVIEW','default',10009,'id',10000,'<restapi type="select">
    <table name="iot_sensor_type" alias="t"/>
    <filter type="or">
        <condition field="name" alias="t" value="$$query$$" operator=" like "/>
    </filter>
    <orderby>
        <field name="name" alias="t" sort="ASC"/>
    </orderby>
    <select>
        <field name="id" table_alias="t" alias="id" header="ID"/>
        <field name="name" table_alias="t" alias="test" header="Name"/>
    </select>
</restapi>');

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
10018,'SELECTVIEW','default',10009,'id',10000,'<restapi type="select">
    <table name="iot_sensor_type" alias="t"/>
    <orderby>
        <field name="name" alias="t" sort="ASC"/>
    </orderby>
    <select>
        <field name="id" table_alias="t" alias="id"/>
        <field name="name" table_alias="t" alias="name"/>
    </select>
</restapi>');

/* avg over sensor */
INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
10019,'LISTVIEW','default',10000,'id',10000,'<restapi type="select">
    <table name="iot_sensor_data" alias="sd"/>
    <filter type="and">
        <condition field="sensor_value" alias="sd" operator="notnull"/>
        <condition field="id" alias="s" operator="notnull"/>
        <filter type="and">
            <condition field="sensor_id" alias="sd" value="$$query$$" operator=" like "/>
        </filter>
    </filter>
    <joins>
        <join type="left" table="iot_sensor" alias="s" condition="sd.sensor_id=s.id"/>
    </joins>
    <select>
        <field name="id" table_alias="s" alias="id" grouping="y" header="ID"/>
        <field name="description" table_alias="s" grouping="y" header="Description"/>
        <field name="sensor_value" table_alias="sd" func="avg" alias="last_value" header="Value (avg)"/>
        <field name="unit" table_alias="s" grouping="y" header="Unit"/>
    </select>
</restapi>');


INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
10020,'LISTVIEW','default',10010,'id',10000,'<restapi type="select">
    <table name="iot_manual_sensor_data" alias="m"/>
    <filter type="or">
        <condition field="name" alias="m" value="$$query$$" operator="$$operator$$"/>
    </filter>
    <joins>
        <join type="inner" table="iot_manual_sensor_data_status" alias="s" condition="s.id=m.status_id"/>
    </joins>
    <orderby>
        <field name="created_on" alias="m" sort="DESC"/>
    </orderby>
    <select>
        <field name="id" table_alias="m" alias="id" header="ID"/>
        <field name="name" table_alias="m" header="Name"/>
        <field name="external_sensor_id" table_alias="m" header="Zähler"/>
        <field name="value" table_alias="m" header="Wert"/>
        <field name="name" alias="status_name" table_alias="s" header="Status"/>
        <field name="error_text" table_alias="m" header="Fehler"/>
        <field name="created_on" table_alias="m" header="Datum"/>
    </select>
</restapi>');


INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
10021,'LISTVIEW','default',10012,'id',10000,'<restapi type="select">
    <table name="iot_device" alias="d"/>
    <filter type="or">
        <condition field="name" alias="d" value="$$query$$" operator="$$operator$$"/>
    </filter>
    <joins>
        <join type="inner" table="iot_device_status" alias="s" condition="s.id=d.status_id"/>
        <join type="left" table="iot_room" alias="r" condition="d.room_id=r.id"/>
    </joins>
    <orderby>
        <field name="created_on" alias="d" sort="DESC"/>
    </orderby>
    <select>
        <field name="id" table_alias="d" alias="id" header="ID"/>
        <field name="name" table_alias="d" header="Name"/>
        <field name="name" table_alias="r" alias="room_name" header="Raum"/>
        <field name="address" table_alias="d" header="Adresse"/>
        <field name="name" alias="status_name" table_alias="s" header="Status"/>
        <field name="class_id" table_alias="d" header="Geräte Klasse"/>
        <field name="last_scan_on" table_alias="d" header="Letzter Netzwerk Scan"/>
    </select>
</restapi>');

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
10022,'LISTVIEW','default',10016,'id',10000,'<restapi type="select">
    <table name="iot_device_categorie_class_mapping" alias="m"/>
    <filter type="or">
        <condition field="category" alias="m" value="$$query$$" operator="$$operator$$"/>
    </filter>
    <orderby>
        <field name="category" alias="m" sort="ASC"/>
    </orderby>
    <select>
        <field name="id" table_alias="m" alias="id" header="ID"/>
        <field name="category" table_alias="m" header="Kategorie"/>
        <field name="class_id" table_alias="m" header="Klasse"/>
        <field name="vendor_id" table_alias="m" header="Hersteller"/>
    </select>
</restapi>');

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
10023,'LISTVIEW','default',10017,'id',10000,'<restapi type="select">
    <table name="iot_device_routing" alias="r"/>
    <filter type="or">
        <condition field="internal_device_id" alias="r" value="$$query$$" operator="$$operator$$"/>
    </filter>
    <orderby>
        <field name="internal_device_id" alias="r" sort="ASC"/>
    </orderby>
    <select>
        <field name="id" table_alias="r" alias="id" header="ID"/>
        <field name="internal_device_id" table_alias="r" header="Intern"/>
        <field name="external_device_id" table_alias="r" header="Extern"/>
        <field name="description" table_alias="r" header="Bemerkung"/>
        <field name="created_on" table_alias="r" header="Erstellt am"/>
    </select>
</restapi>');

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
10024,'LISTVIEW','default',10020,'id',10000,'<restapi type="select">
    <table name="iot_sensor_change" alias="r"/>
    <filter type="or">
        <condition field="sensor_id" alias="r" value="$$query$$" operator="$$operator$$"/>
    </filter>
    <orderby>
        <field name="change_date" alias="r" sort="ASC"/>
    </orderby>
    <select>
        <field name="id" table_alias="r" alias="id" header="ID"/>
        <field name="sensor_id" table_alias="r" header="Sensor"/>
        <field name="change_subject" table_alias="r" header="Subject"/>
        <field name="change_date" table_alias="r" header="Datum"/>
    </select>
</restapi>');

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
10025,'LISTVIEW','default',10000,'id',10000,'<restapi type="select">
    <table name="iot_sensor_data" alias="s"/>
    <filter type="or">
        <condition field="sensor_namespace" table_alias="s" value="$$query$$" operator=" like "/>
    </filter>
    <orderby>
        <field name="id" alias="s" sort="DESC"/>
    </orderby>
    <select>
        <field name="id" table_alias="s" alias="id" header="ID"/>
        <field name="sensor_id" table_alias="st" header="Type"/>
        <field name="sensor_namespace" table_alias="s" header="Description"/>
        <field name="sensor_value" table_alias="s" header="Value (current)"/>
        <field name="created_on" table_alias="s" header="Unit"/>
    </select>
</restapi>');

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml, columns) VALUES (
10026,'LISTVIEW','default',10021,'id',10000,'<restapi type="select">
    <table name="iot_dew_point_sensor" alias="r"/>
    <filter type="or">
        <condition field="temp_sensor_id" alias="r" value="$$query$$" operator="$$operator$$"/>
        <condition field="name" alias="r" value="$$query$$" operator="$$operator$$"/>
    </filter>
    <orderby>
        <field name="id" alias="r" sort="ASC"/>
    </orderby>
</restapi>', '{"id": {},"name": {}}');

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml, columns) VALUES (
10027,'LISTVIEW','default',10022,'id',10000,'<restapi type="select">
    <table name="iot_device_channel" alias="r"/>
    <filter type="or">
        <condition field="name" alias="r" value="$$query$$" operator="$$operator$$"/>
        <condition field="device_id" alias="r" value="$$query$$" operator="$$operator$$"/>
    </filter>
    <orderby>
        <field name="id" alias="r" sort="ASC"/>
    </orderby>
</restapi>', '{"id": {},"device_id":{},"alias":{},"name": {},"channel":{}, "channel_value":{} }');

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml, columns) VALUES (
10028,'LISTVIEW','default',10024,'id',10000,'<restapi type="select">
    <table name="iot_agent_host" alias="h"/>
    <filter type="or">
        <condition field="id" alias="h" value="$$query$$" operator="$$operator$$"/>
        <condition field="description" alias="h" value="$$query$$" operator="$$operator$$"/>
    </filter>
    <orderby>
        <field name="id" alias="h" sort="ASC"/>
    </orderby>
</restapi>', '{"id": {},"description": {},"enabled": {},"last_seen_on": {}}');

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml, columns) VALUES (
10029,'LISTVIEW','default',10025,'id',10000,'<restapi type="select">
    <table name="iot_agent_config" alias="c"/>
    <filter type="or">
        <condition field="host_id" alias="c" value="$$query$$" operator="$$operator$$"/>
        <condition field="agent" alias="c" value="$$query$$" operator="$$operator$$"/>
    </filter>
    <orderby>
        <field name="host_id" alias="c" sort="ASC"/>
        <field name="agent" alias="c" sort="ASC"/>
    </orderby>
</restapi>', '{"id": {},"host_id": {},"agent": {},"enabled": {},"every_minutes": {},"timeout_seconds": {}}');

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml, columns) VALUES (
10030,'LISTVIEW','default',10026,'id',10000,'<restapi type="select">
    <table name="iot_agent_output_type" alias="t"/>
    <filter type="or">
        <condition field="name" alias="t" value="$$query$$" operator="$$operator$$"/>
    </filter>
    <orderby>
        <field name="id" alias="t" sort="ASC"/>
    </orderby>
</restapi>', '{"id": {},"name": {}}');

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml, columns) VALUES (
10031,'LISTVIEW','default',10027,'id',10000,'<restapi type="select">
    <table name="iot_agent" alias="a"/>
    <filter type="or">
        <condition field="id" alias="a" value="$$query$$" operator="$$operator$$"/>
        <condition field="description" alias="a" value="$$query$$" operator="$$operator$$"/>
    </filter>
    <orderby>
        <field name="id" alias="a" sort="ASC"/>
    </orderby>
</restapi>', '{"id": {},"description": {},"output_type_id": {}}');

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml, columns) VALUES (
10032,'LISTVIEW','default',10028,'id',10000,'<restapi type="select">
    <table name="iot_agent_status" alias="s"/>
    <filter type="or">
        <condition field="message" alias="s" value="$$query$$" operator="$$operator$$"/>
    </filter>
    <orderby>
        <field name="config_id" alias="s" sort="ASC"/>
    </orderby>
</restapi>', '{"id": {},"config_id": {},"last_start_on": {},"exit_code": {},"duration_sec": {},"message": {}}');

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml, columns) VALUES (
10033,'LISTVIEW','default',10029,'id',10000,'<restapi type="select">
    <table name="iot_notification_status" alias="s"/>
    <filter type="or">
        <condition field="name" alias="s" value="$$query$$" operator="$$operator$$"/>
    </filter>
    <orderby>
        <field name="id" alias="s" sort="ASC"/>
    </orderby>
</restapi>', '{"id": {},"name": {}}');

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml, columns) VALUES (
10034,'LISTVIEW','default',10030,'id',10000,'<restapi type="select">
    <table name="iot_notification" alias="n"/>
    <filter type="or">
        <condition field="message" alias="n" value="$$query$$" operator="$$operator$$"/>
        <condition field="status_id" alias="n" value="$$query$$" operator="$$operator$$"/>
    </filter>
    <orderby>
        <field name="id" alias="n" sort="DESC"/>
    </orderby>
</restapi>', '{"id": {},"created_on": {},"config_id": {},"status_id": {},"attempts": {},"sent_on": {},"message": {},"last_error": {}}');

/* iot_room */
INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
10035,'LISTVIEW','default',10031,'id',10000,'<restapi type="select">
    <table name="iot_room" alias="r"/>
    <filter type="or">
        <condition field="name" alias="r" value="$$query$$" operator="$$operator$$"/>
    </filter>
    <joins>
        <join type="left" table="iot_floor" alias="f" condition="r.floor_id=f.id"/>
        <join type="left" table="iot_location" alias="l" condition="r.location_id=l.id"/>
    </joins>
    <orderby>
        <field name="name" alias="l" sort="ASC"/>
        <field name="level" alias="f" sort="ASC"/>
        <field name="name" alias="r" sort="ASC"/>
    </orderby>
    <select>
        <field name="id" table_alias="r" alias="id" header="ID"/>
        <field name="name" table_alias="r" alias="name" header="Raum"/>
        <field name="name" table_alias="f" alias="floor_name" header="Etage"/>
        <field name="name" table_alias="l" alias="location_name" header="Standort"/>
    </select>
</restapi>');

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
10036,'SELECTVIEW','default',10031,'id',10000,'<restapi type="select">
    <table name="iot_room" alias="r"/>
    <orderby>
        <field name="name" alias="r" sort="ASC"/>
    </orderby>
    <select>
        <field name="id" table_alias="r" alias="id"/>
        <field name="name" table_alias="r" alias="name"/>
    </select>
</restapi>');

/* iot_floor */
INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
10037,'LISTVIEW','default',10032,'id',10000,'<restapi type="select">
    <table name="iot_floor" alias="f"/>
    <filter type="or">
        <condition field="name" alias="f" value="$$query$$" operator="$$operator$$"/>
    </filter>
    <orderby>
        <field name="level" alias="f" sort="ASC"/>
    </orderby>
    <select>
        <field name="id" table_alias="f" alias="id" header="Kürzel"/>
        <field name="name" table_alias="f" alias="name" header="Bezeichnung"/>
        <field name="level" table_alias="f" alias="level" header="Reihenfolge"/>
    </select>
</restapi>');

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
10038,'SELECTVIEW','default',10032,'id',10000,'<restapi type="select">
    <table name="iot_floor" alias="f"/>
    <orderby>
        <field name="level" alias="f" sort="ASC"/>
    </orderby>
    <select>
        <field name="id" table_alias="f" alias="id"/>
        <field name="name" table_alias="f" alias="name"/>
    </select>
</restapi>');

/* iot_datapoint */
INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
10039,'LISTVIEW','default',10033,'id',10000,'<restapi type="select">
    <table name="iot_datapoint" alias="d"/>
    <filter type="or">
        <condition field="name" alias="d" value="$$query$$" operator="$$operator$$"/>
        <condition field="device_id" alias="d" value="$$query$$" operator="$$operator$$"/>
        <condition field="sensor_id" alias="d" value="$$query$$" operator="$$operator$$"/>
        <condition field="iob_state" alias="d" value="$$query$$" operator="$$operator$$"/>
    </filter>
    <joins>
        <join type="left" table="iot_room" alias="r" condition="d.room_id=r.id"/>
    </joins>
    <orderby>
        <field name="name" alias="r" sort="ASC"/>
        <field name="name" alias="d" sort="ASC"/>
    </orderby>
    <select>
        <field name="id" table_alias="d" alias="id" header="ID"/>
        <field name="name" table_alias="r" alias="room_name" header="Raum"/>
        <field name="name" table_alias="d" alias="name" header="Datenpunkt"/>
        <field name="capability" table_alias="d" alias="capability" header="Fähigkeit"/>
        <field name="target_value" table_alias="d" alias="target_value" header="Soll"/>
        <field name="actual_value" table_alias="d" alias="actual_value" header="Ist"/>
        <field name="ack_state" table_alias="d" alias="ack_state" header="Bestätigung"/>
        <field name="actual_on" table_alias="d" alias="actual_on" header="Ist von"/>
        <field name="is_enabled" table_alias="d" alias="is_enabled" header="Aktiv"/>
    </select>
</restapi>');

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
10040,'SELECTVIEW','default',10033,'id',10000,'<restapi type="select">
    <table name="iot_datapoint" alias="d"/>
    <joins>
        <join type="inner" table="iot_datapoint_capability" alias="c" condition="d.capability=c.id"/>
    </joins>
    <orderby>
        <field name="name" alias="c" sort="ASC"/>
        <field name="name" alias="d" sort="ASC"/>
    </orderby>
    <select>
        <field name="id" table_alias="d" alias="id"/>
        <field name="name" table_alias="c" alias="group_name"/>
        <field name="name" table_alias="d" alias="name"/>
    </select>
</restapi>');

/* existing installations: dropdown of iot_datapoint grouped by capability */
UPDATE api_table_view SET fetch_xml='<restapi type="select">
    <table name="iot_datapoint" alias="d"/>
    <joins>
        <join type="inner" table="iot_datapoint_capability" alias="c" condition="d.capability=c.id"/>
    </joins>
    <orderby>
        <field name="name" alias="c" sort="ASC"/>
        <field name="name" alias="d" sort="ASC"/>
    </orderby>
    <select>
        <field name="id" table_alias="d" alias="id"/>
        <field name="name" table_alias="c" alias="group_name"/>
        <field name="name" table_alias="d" alias="name"/>
    </select>
</restapi>'
    WHERE id=10040 AND fetch_xml NOT LIKE '%group_name%';

/* iot_device_channel: dropdown of iot_datapoint.device_channel_id, grouped by device */
INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
10045,'SELECTVIEW','default',10022,'id',10000,'<restapi type="select">
    <table name="iot_device_channel" alias="c"/>
    <joins>
        <join type="inner" table="iot_device" alias="d" condition="c.device_id=d.id"/>
    </joins>
    <orderby>
        <field name="name" alias="d" sort="ASC"/>
        <field name="device_id" alias="c" sort="ASC"/>
        <field name="channel" alias="c" sort="ASC"/>
    </orderby>
    <select>
        <field name="id" table_alias="c" alias="id"/>
        <field name="name" table_alias="d" alias="group_name"/>
        <field name="id" table_alias="d" alias="group_device"/>
        <field name="channel" table_alias="c" alias="channel" func="concat" string_before="Kanal "/>
        <field name="name" table_alias="c" alias="name"/>
    </select>
</restapi>');

/* existing installations: device id (shows the Shelly model) in the group header */
UPDATE api_table_view SET fetch_xml=REPLACE(fetch_xml,
    '<field name="name" table_alias="d" alias="group_name"/>',
    '<field name="name" table_alias="d" alias="group_name"/>\n        <field name="id" table_alias="d" alias="group_device"/>')
    WHERE id=10045 AND fetch_xml NOT LIKE '%group_device%';

/* iot_rule */
INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
10041,'LISTVIEW','default',10034,'id',10000,'<restapi type="select">
    <table name="iot_rule" alias="r"/>
    <filter type="or">
        <condition field="name" alias="r" value="$$query$$" operator="$$operator$$"/>
        <condition field="name" alias="t" value="$$query$$" operator="$$operator$$"/>
        <condition field="name" alias="a" value="$$query$$" operator="$$operator$$"/>
    </filter>
    <joins>
        <join type="inner" table="iot_datapoint" alias="t" condition="r.trigger_datapoint_id=t.id"/>
        <join type="inner" table="iot_datapoint" alias="a" condition="r.action_datapoint_id=a.id"/>
        <join type="left" table="iot_datapoint" alias="b" condition="r.condition_datapoint_id=b.id"/>
    </joins>
    <orderby>
        <field name="name" alias="t" sort="ASC"/>
        <field name="sorting" alias="r" sort="ASC"/>
    </orderby>
    <select>
        <field name="id" table_alias="r" alias="id" header="ID"/>
        <field name="name" table_alias="r" alias="name" header="Regel"/>
        <field name="name" table_alias="t" alias="trigger_name" header="Auslöser"/>
        <field name="trigger_value" table_alias="r" alias="trigger_value" header="Wert"/>
        <field name="name" table_alias="a" alias="action_name" header="Ziel-Datenpunkt"/>
        <field name="action_value" table_alias="r" alias="action_value" header="Schaltbefehl"/>
        <field name="delayed_action_value" table_alias="r" alias="delayed_action_value" header="Verzögert"/>
        <field name="delay" table_alias="r" alias="delay" header="Verzögerung (min)"/>
        <field name="name" table_alias="b" alias="condition_name" header="Bedingung"/>
        <field name="condition_operator" table_alias="r" alias="condition_operator" header="Vergleich"/>
        <field name="condition_value" table_alias="r" alias="condition_value" header="Bedingungswert"/>
        <field name="sorting" table_alias="r" alias="sorting" header="Reihenfolge"/>
        <field name="is_enabled" table_alias="r" alias="is_enabled" header="Aktiv"/>
    </select>
</restapi>');

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
10042,'SELECTVIEW','default',10034,'id',10000,'<restapi type="select">
    <table name="iot_rule" alias="r"/>
    <orderby>
        <field name="name" alias="r" sort="ASC"/>
    </orderby>
    <select>
        <field name="id" table_alias="r" alias="id"/>
        <field name="name" table_alias="r" alias="name"/>
    </select>
</restapi>');

/* existing installations: new column headers of the rule list */
UPDATE api_table_view SET fetch_xml=REPLACE(REPLACE(fetch_xml,
    'header="Aktion auf"', 'header="Ziel-Datenpunkt"'),
    'header="Aktion"', 'header="Schaltbefehl"')
    WHERE id=10041;

/* existing installations: condition columns of the rule list */
UPDATE api_table_view SET fetch_xml=REPLACE(REPLACE(fetch_xml,
    '        <join type="inner" table="iot_datapoint" alias="a" condition="r.action_datapoint_id=a.id"/>
    </joins>',
    '        <join type="inner" table="iot_datapoint" alias="a" condition="r.action_datapoint_id=a.id"/>
        <join type="left" table="iot_datapoint" alias="b" condition="r.condition_datapoint_id=b.id"/>
    </joins>'),
    '        <field name="action_value" table_alias="r" alias="action_value" header="Schaltbefehl"/>',
    '        <field name="action_value" table_alias="r" alias="action_value" header="Schaltbefehl"/>
        <field name="name" table_alias="b" alias="condition_name" header="Bedingung"/>
        <field name="condition_operator" table_alias="r" alias="condition_operator" header="Vergleich"/>
        <field name="condition_value" table_alias="r" alias="condition_value" header="Bedingungswert"/>')
    WHERE id=10041 AND fetch_xml NOT LIKE '%condition_name%';

/* existing installations: delay columns of the rule list */
UPDATE api_table_view SET fetch_xml=REPLACE(fetch_xml,
    '        <field name="action_value" table_alias="r" alias="action_value" header="Schaltbefehl"/>
',
    '        <field name="action_value" table_alias="r" alias="action_value" header="Schaltbefehl"/>
        <field name="delayed_action_value" table_alias="r" alias="delayed_action_value" header="Verzögert"/>
        <field name="delay" table_alias="r" alias="delay" header="Verzögerung (min)"/>
')
    WHERE id=10041 AND fetch_xml NOT LIKE '%delayed_action_value%';

/* iot_datapoint_capability */
INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
10043,'LISTVIEW','default',10035,'id',10000,'<restapi type="select">
    <table name="iot_datapoint_capability" alias="c"/>
    <filter type="or">
        <condition field="name" alias="c" value="$$query$$" operator="$$operator$$"/>
    </filter>
    <orderby>
        <field name="id" alias="c" sort="ASC"/>
    </orderby>
    <select>
        <field name="id" table_alias="c" alias="id" header="Kürzel"/>
        <field name="name" table_alias="c" alias="name" header="Bezeichnung"/>
        <field name="is_enabled" table_alias="c" alias="is_enabled" header="Aktiv"/>
    </select>
</restapi>');

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
10044,'SELECTVIEW','default',10035,'id',10000,'<restapi type="select">
    <table name="iot_datapoint_capability" alias="c"/>
    <orderby>
        <field name="id" alias="c" sort="ASC"/>
    </orderby>
    <select>
        <field name="id" table_alias="c" alias="id"/>
        <field name="name" table_alias="c" alias="name"/>
    </select>
</restapi>');


/* iot_energy_counter */
INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
10046,'LISTVIEW','default',10036,'id',10000,'<restapi type="select">
    <table name="iot_energy_counter" alias="c"/>
    <filter type="or">
        <condition field="name" alias="d" value="$$query$$" operator="$$operator$$"/>
        <condition field="sensor_id" alias="c" value="$$query$$" operator="$$operator$$"/>
    </filter>
    <joins>
        <join type="inner" table="iot_device" alias="d" condition="c.device_id=d.id"/>
    </joins>
    <orderby>
        <field name="name" alias="d" sort="ASC"/>
        <field name="channel" alias="c" sort="ASC"/>
    </orderby>
    <select>
        <field name="id" table_alias="c" alias="id" header="ID"/>
        <field name="name" table_alias="d" alias="device_name" header="Gerät"/>
        <field name="channel" table_alias="c" alias="channel" header="Kanal"/>
        <field name="sensor_id" table_alias="c" alias="sensor_id" header="Sensor"/>
        <field name="last_total" table_alias="c" alias="last_total" header="Zählerstand (Wh)"/>
        <field name="hour_wh" table_alias="c" alias="hour_wh" header="Laufende Stunde (Wh)"/>
        <field name="last_on" table_alias="c" alias="last_on" header="Letzte Meldung"/>
        <field name="is_enabled" table_alias="c" alias="is_enabled" header="Aktiv"/>
    </select>
</restapi>');


/* hint if the restapi does not know the dropdown with search yet (@control_search, see above), no output otherwise */
SELECT 'Die restapi kennt Control 21 (Dropdown mit Suche) noch nicht, es wurden normale Dropdowns angelegt. Bitte die restapi aktualisieren und IoTSensorNet danach noch einmal installieren.' AS 'ACHTUNG'
    FROM DUAL WHERE @control_search=2;
