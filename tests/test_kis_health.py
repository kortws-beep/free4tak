"""한투 서버 연결 감시 — 5분 넘게 안 되면 한 번 알림, 돌아오면 복구 알림 (2026-12-06)."""
import datetime
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "core"))
import kis_health as K  # noqa: E402

K.LOG = os.devnull


class T(unittest.TestCase):
    def test_alert_once_and_recover(self):
        state = {"ok": False}
        w = K.Watch(probe=lambda: state["ok"], control=lambda: True)
        t0 = datetime.datetime(2026, 12, 8, 14, 27)
        msgs = [w.check(t0 + datetime.timedelta(minutes=m)) for m in range(0, 8)]
        self.assertEqual(sum(1 for m in msgs if m), 1)                    # 5분째 한 번만
        self.assertIn("14:27부터 5분째", msgs[5]); self.assertIn("한투 서버 쪽", msgs[5])
        state["ok"] = True
        self.assertIn("복구", w.check(t0 + datetime.timedelta(minutes=9)))
        self.assertEqual(w.check(t0 + datetime.timedelta(minutes=10)), "")

    def test_short_blip_silent(self):
        state = {"ok": False}
        w = K.Watch(probe=lambda: state["ok"], control=lambda: False)
        t0 = datetime.datetime(2026, 12, 8, 10, 0)
        self.assertEqual(w.check(t0), "")
        state["ok"] = True
        self.assertEqual(w.check(t0 + datetime.timedelta(minutes=2)), "")   # 5분 안 돌아오면 조용

    def test_our_internet(self):
        w = K.Watch(probe=lambda: False, control=lambda: False, alert_min=0)
        self.assertIn("우리 서버 인터넷", w.check(datetime.datetime(2026, 12, 8, 9, 0)))


if __name__ == "__main__":
    unittest.main()
