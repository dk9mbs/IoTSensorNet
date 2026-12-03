import unittest

from config import CONFIG
from core.plugin import Plugin
from services.plugin_api import PluginApi
from core.appinfo import AppInfo
from core.fetchxmlparser import FetchXmlParser, escape_xml_value
from core.meta import read_table_meta, read_table_view_meta
from services.database import DatabaseServices

#
# Acceptance tests for docs/iot-room.md (iot_room, iot_floor, room_id).
# Needs a database with the current install.sql and the metadata cache
# (tools/metadata.py).
#

PREFIX="test_iot_room"
LOCATION_A=f"{PREFIX}_loc_a"
LOCATION_B=f"{PREFIX}_loc_b"
FLOOR=f"{PREFIX}_fl"[:20]
SENSOR=f"{PREFIX}_sensor"
DEVICE=f"{PREFIX}_device"

class TestIotRoom(unittest.TestCase):
    def setUp(self):
        AppInfo.init(__name__, CONFIG['default'])
        Plugin.register_api(PluginApi)
        session_id=AppInfo.login("root","password")
        self.context=AppInfo.create_context(session_id)

        self._cleanup()
        self.location_a=self._insert("iot_location", name=LOCATION_A)
        self.location_b=self._insert("iot_location", name=LOCATION_B)

    def tearDown(self):
        self._cleanup()
        AppInfo.save_context(self.context, True)
        AppInfo.logoff(self.context)

    def _exec(self, xml, fetch_mode=-1):
        return DatabaseServices.exec(FetchXmlParser(xml, self.context), self.context, fetch_mode=fetch_mode, run_as_system=True)

    def _fields(self, fields):
        return "".join(f'<field name="{k}" value="{escape_xml_value(v)}"/>' for k,v in fields.items())

    def _insert(self, table, **fields):
        rs=self._exec(f"""<restapi type="insert"><table name="{table}"/>
            <fields>{self._fields(fields)}</fields></restapi>""", fetch_mode=0)
        return rs.get_inserted_id()

    def _update(self, table, id, **fields):
        self._exec(f"""<restapi type="update"><table name="{table}"/>
            <fields>{self._fields(fields)}</fields>
            <filter><condition field="id" value="{escape_xml_value(id)}"/></filter></restapi>""")

    def _delete(self, table, field, value, operator="="):
        self._exec(f"""<restapi type="delete"><table name="{table}"/>
            <filter><condition field="{field}" value="{escape_xml_value(value)}" operator="{operator}"/></filter></restapi>""")

    def _get(self, table, id):
        rs=self._exec(f"""<restapi type="select"><table name="{table}"/>
            <filter><condition field="id" value="{escape_xml_value(id)}"/></filter></restapi>""", fetch_mode=1)
        return rs.get_result()

    def _view(self, alias, type, query="%", operator="like"):
        meta=read_table_meta(self.context, alias=alias)
        view=read_table_view_meta(self.context, meta['id'], 'default', type)
        fetch=view['fetch_xml'].replace("$$query$$", query).replace("$$operator$$", operator)
        return self._exec(fetch, fetch_mode=0).get_result()

    def _vendor_id(self):
        rs=self._exec("""<restapi type="select"><table name="iot_device_vendor"/></restapi>""", fetch_mode=1)
        return rs.get_result()['id']

    def _cleanup(self):
        self._delete("iot_device", "id", DEVICE)
        self._delete("iot_sensor", "id", SENSOR)
        self._delete("iot_room", "name", f"{PREFIX}%", "like")
        self._delete("iot_floor", "id", FLOOR)
        self._delete("iot_location", "name", f"{PREFIX}%", "like")

    def _room(self, name="Kueche", location_id=None, floor_id="EG"):
        if location_id==None:
            location_id=self.location_a
        return self._insert("iot_room", name=f"{PREFIX}_{name}", location_id=location_id, floor_id=floor_id)

    # 2. floors with start values, sorted by level
    def test_floors(self):
        ids=[f['id'] for f in self._view("iot_floor", "LISTVIEW") if f['id'] in ('KG','EG','OG','DG','AUSSEN')]
        self.assertEqual(ids, ['KG','EG','OG','DG','AUSSEN'])

        ids=[f['id'] for f in self._view("iot_floor", "SELECTVIEW") if f['id'] in ('KG','EG','OG','DG','AUSSEN')]
        self.assertEqual(ids, ['KG','EG','OG','DG','AUSSEN'])

    # 3. create and change rooms, name unique per location
    def test_room_create_update_unique(self):
        room_id=self._room()
        room=self._get("iot_room", room_id)
        self.assertEqual(int(room['location_id']), self.location_a)
        self.assertEqual(room['floor_id'], "EG")
        self.assertEqual(room['__floor_id@name'], "Erdgeschoss")
        self.assertEqual(room['__location_id@name'], LOCATION_A)

        self._update("iot_room", room_id, floor_id="OG")
        self.assertEqual(self._get("iot_room", room_id)['floor_id'], "OG")

        self._update("iot_room", room_id, floor_id="")
        self.assertEqual(self._get("iot_room", room_id)['floor_id'], "")

        with self.assertRaises(Exception):
            self._room()

        # same name at another location is allowed
        self.assertIsNotNone(self._room(location_id=self.location_b))

    def test_room_views(self):
        room_id=self._room(floor_id="DG")
        rows=[r for r in self._view("iot_room", "LISTVIEW", f"{PREFIX}%") if r['id']==room_id]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['floor_name'], "Dachgeschoss")
        self.assertEqual(rows[0]['location_name'], LOCATION_A)

        ids=[r['id'] for r in self._view("iot_room", "SELECTVIEW")]
        self.assertIn(room_id, ids)

    # 4. + 8. room on sensor and device, optional, __room_id@name
    def test_sensor_and_device_room(self):
        room_id=self._room()

        self._insert("iot_sensor", id=SENSOR, alias=SENSOR, description=SENSOR)
        self.assertEqual(self._get("iot_sensor", SENSOR)['room_id'], "")

        self._update("iot_sensor", SENSOR, room_id=room_id)
        sensor=self._get("iot_sensor", SENSOR)
        self.assertEqual(int(sensor['room_id']), room_id)
        self.assertEqual(sensor['__room_id@name'], f"{PREFIX}_Kueche")

        self._insert("iot_device", id=DEVICE, name=DEVICE, address="0.0.0.0", vendor_id=self._vendor_id())
        self.assertEqual(self._get("iot_device", DEVICE)['room_id'], "")

        self._update("iot_device", DEVICE, room_id=room_id)
        self.assertEqual(self._get("iot_device", DEVICE)['__room_id@name'], f"{PREFIX}_Kueche")

        rows=[r for r in self._view("iot_sensor", "LISTVIEW", SENSOR) if r['id']==SENSOR]
        self.assertEqual(rows[0]['room_name'], f"{PREFIX}_Kueche")

        rows=[r for r in self._view("iot_device", "LISTVIEW", DEVICE) if r['id']==DEVICE]
        self.assertEqual(rows[0]['room_name'], f"{PREFIX}_Kueche")

        # room can be removed again
        self._update("iot_sensor", SENSOR, room_id="")
        self.assertEqual(self._get("iot_sensor", SENSOR)['room_id'], "")

    # 5. room in use cannot be deleted
    def test_delete_room_in_use(self):
        room_id=self._room()
        self._insert("iot_sensor", id=SENSOR, alias=SENSOR, description=SENSOR, room_id=room_id)

        with self.assertRaises(Exception):
            self._delete("iot_room", "id", room_id)

        self.assertIsNotNone(self._get("iot_room", room_id))

        self._delete("iot_sensor", "id", SENSOR)
        self._insert("iot_device", id=DEVICE, name=DEVICE, address="0.0.0.0", vendor_id=self._vendor_id(), room_id=room_id)

        with self.assertRaises(Exception):
            self._delete("iot_room", "id", room_id)

        self._delete("iot_device", "id", DEVICE)
        self._delete("iot_room", "id", room_id)
        self.assertIsNone(self._get("iot_room", room_id))

    # 6. floor in use cannot be deleted
    def test_delete_floor_in_use(self):
        self._insert("iot_floor", id=FLOOR, name=FLOOR, level=50)
        room_id=self._room(floor_id=FLOOR)

        with self.assertRaises(Exception):
            self._delete("iot_floor", "id", FLOOR)

        self._delete("iot_room", "id", room_id)
        self._delete("iot_floor", "id", FLOOR)
        self.assertIsNone(self._get("iot_floor", FLOOR))

    # 7. device location stays, any room location allowed
    def test_device_room_of_other_location(self):
        room_id=self._room(location_id=self.location_b)
        self._insert("iot_device", id=DEVICE, name=DEVICE, address="0.0.0.0", vendor_id=self._vendor_id(), location_id=self.location_a)

        self._update("iot_device", DEVICE, room_id=room_id)
        device=self._get("iot_device", DEVICE)
        self.assertEqual(int(device['room_id']), room_id)
        self.assertEqual(int(device['location_id']), self.location_a)

if __name__ == '__main__':
    unittest.main()
