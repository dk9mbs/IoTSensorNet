import unittest

from core.database import CommandBuilderFactory
from core.database import FetchXmlParser
from config import CONFIG
from core.appinfo import AppInfo
from core.plugin import Plugin, call_plugin
from core.context import ContextProxy
from services.plugin_api import PluginApi


class TestPluginExecution(unittest.TestCase):
    def setUp(self):
        AppInfo.init(__name__, CONFIG['default'])
        Plugin.register_api(PluginApi)
        session_id=AppInfo.login("root","password")
        self.context=AppInfo.create_context(session_id)

    def test_execution(self):
        from iot_common import set_node_last_heard
        api=Plugin.create_api(self.context, ContextProxy(self.context), {}, __name__)
        set_node_last_heard(api, "test")


    def tearDown(self):
        AppInfo.save_context(self.context, True)
        AppInfo.logoff(self.context)

if __name__ == '__main__':
    unittest.main()
