from paths import DATA_ROOT
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

SOURCE = (DATA_ROOT / "wechat" / "runtime" / "source").resolve()
if not (SOURCE / "core").is_dir():
    raise unittest.SkipTest("optional local we-mp-rss source is absent")
sys.path.insert(0, str(SOURCE))

from core.db import DB
from core.wx.base import WxGather
from core.wx.model.api import MpsApi


class BoundedFrequencyLimitTests(unittest.TestCase):
    def test_frequency_limit_is_one_request_zero_sleep_no_callback_or_export(self):
        engine = MpsApi.__new__(MpsApi)
        engine.session = SimpleNamespace(get=Mock(return_value=SimpleNamespace(
            json=lambda: {"base_resp": {"ret": 200013}}, cookies=[])))
        engine.token = "test-only"
        engine.cookies = ""
        engine.headers = {}
        engine.Gather_Content = False
        engine._cookies = []
        engine.stop_on_frequency_limit = True
        callback = Mock()
        sleep = Mock()
        with patch.object(WxGather, "Start"), patch.object(WxGather, "Over"), \
             patch.object(WxGather, "Item_Over") as item_over, \
             patch.object(MpsApi, "fix_header", return_value={}), \
             patch.object(DB, "add_article") as add_article, \
             patch("core.wx.model.api.time.sleep", sleep):
            engine.get_Articles("account", "feed", "name", CallBack=callback,
                                start_page=0, MaxPage=1, interval=0, Gather_Content=False)
        self.assertEqual(engine.session.get.call_count, 1)
        self.assertEqual(sleep.call_count, 0)
        self.assertTrue(engine.frequency_limited)
        callback.assert_not_called()
        add_article.assert_not_called()
        item_over.assert_not_called()
        self.assertEqual(engine.articles, [])
        self.assertEqual(engine.all_count(), 0)


if __name__ == "__main__":
    unittest.main()
