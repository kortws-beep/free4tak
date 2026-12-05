"""키키 시스템 감시 — 봇 로그 에러 2분 이어지면 재시작 사유, 쿨다운 (2026-12-06 리나→키키 이관)."""
import datetime
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "interface"))
import kiki_system as K  # noqa: E402


class T(unittest.TestCase):
    def test_logwatch(self):
        d = tempfile.mkdtemp()
        p = os.path.join(d, "x.log")
        open(p, "w").write("start\n")
        w = K.LogWatch({"sbot": "x.log"}, base=d)
        t = datetime.datetime(2026, 12, 8, 10, 0)
        self.assertEqual(w.read_new("sbot"), "")                       # 처음엔 끝부터
        open(p, "a").write("토큰 발급 실패\n")
        self.assertEqual(w.judge("sbot", w.read_new("sbot"), t), "")    # 1번째
        open(p, "a").write("토큰 발급 실패\n")
        self.assertIn("토큰", w.judge("sbot", w.read_new("sbot"), t))   # 2분 연속 → 재시작
        w.restarted("sbot", t)
        open(p, "a").write("토큰 발급 실패\n")
        self.assertEqual(w.judge("sbot", w.read_new("sbot"), t + datetime.timedelta(minutes=2)), "")   # 5분 쿨다운

    def test_bots(self):
        self.assertEqual(set(K.WATCHDOG_BOTS), {"sbot", "daybot", "sector"})   # sbo2·cbot 빠짐, daybot 들어감

    def test_weekend(self):
        self.assertFalse(K.is_trading_day(datetime.datetime(2026, 12, 6, 10, 0)))


if __name__ == "__main__":
    unittest.main()
