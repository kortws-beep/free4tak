"""12-14 대장 '로봇_휴머노이드가 HTS엔 있는데 못 읽어 옴' — 빈 그룹은 한 번 더, 그래도 비면 직전 저장본, 대장이 지운 그룹은 빠짐."""
import json
import os
import tempfile
import unittest

from _helpers import use_temp_cwd

_tmp = use_temp_cwd()
import sector_watch  # noqa: E402
import kr_heatmap    # noqa: E402


class FakeApi:
    def __init__(self, groups, stocks, fail_times):
        self.groups, self.stocks, self.fail = groups, stocks, dict(fail_times)
        self.calls = []

    def get_watchlist_groups(self, uid):
        return self.groups

    def get_watchlist_stocks(self, code, uid):
        self.calls.append(code)
        if self.fail.get(code, 0) > 0:
            self.fail[code] -= 1
            return []
        return self.stocks.get(code, [])


class T(unittest.TestCase):
    def setUp(self):
        sector_watch.time = __import__("time")
        self._sleep = __import__("time").sleep
        __import__("time").sleep = lambda s: None

    def tearDown(self):
        __import__("time").sleep = self._sleep

    def test_retry_once(self):
        api = FakeApi({"01": "반도체", "02": "로봇_휴머노이드"}, {"01": [("005930", "삼성전자")], "02": [("277810", "레인보우로보틱스")]},
                      {"02": 1})
        failed = []
        g = sector_watch.load_groups(api, "x", failed)
        self.assertEqual(g["로봇_휴머노이드"], [("277810", "레인보우로보틱스")])
        self.assertEqual(failed, [])

    def test_fallback_to_saved_but_drop_deleted(self):
        d = tempfile.mkdtemp()
        kr_heatmap.GROUP_CACHE = os.path.join(d, "g.json")
        json.dump({"t": 0, "groups": {"반도체": [["005930", "삼성전자"]], "로봇_휴머노이드": [["277810", "레인보우로보틱스"]],
                                      "지운그룹": [["000001", "옛종목"]]}}, open(kr_heatmap.GROUP_CACHE, "w"))
        api = FakeApi({"01": "반도체", "02": "로봇_휴머노이드"}, {"01": [("005930", "삼성전자")]}, {"02": 5})
        sector_watch.hts_id = lambda: "x"
        g = kr_heatmap.load_groups(api_factory=lambda: api, now=10_000)
        self.assertEqual(g["로봇_휴머노이드"], [("277810", "레인보우로보틱스")])     # 못 읽음 → 저장본
        self.assertNotIn("지운그룹", g)                                               # 목록에 없는 그룹은 빠짐


if __name__ == "__main__":
    unittest.main()
