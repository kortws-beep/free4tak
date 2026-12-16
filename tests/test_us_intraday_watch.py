"""장중 미국·아시아 흐름 관찰 — 기준·확인·멈춘 시세·하루 한 번 알림 (2026-12-06)."""
import datetime
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "intelligence"))
import us_intraday_watch as U  # noqa: E402


class T(unittest.TestCase):
    def test_judge(self):
        self.assertEqual(U.judge({"QQQ": -1.2, "NQ=F": -1.0}, True)[0], "방어")
        self.assertEqual(U.judge({"QQQ": -2.3, "NQ=F": -2.0}, True)[0], "쉼")
        self.assertEqual(U.judge({"QQQ": -1.5, "NQ=F": -0.1}, True)[0], "")        # 선물이 확인 안 해 줌(얇은 야간 튐)
        self.assertEqual(U.judge({"QQQ": -0.5, "NQ=F": -1.2}, False)[0], "방어")    # QQQ 멈춤 → 선물로
        self.assertEqual(U.judge({}, True)[0], "")

    def test_fresh(self):
        now = datetime.datetime(2026, 12, 7, 10, 0)
        self.assertTrue(U.fresh("2026-12-07 09:55", now))
        self.assertFalse(U.fresh("2026-12-07 09:30", now))

    def test_tick_once_per_level(self):
        db = os.path.join(tempfile.mkdtemp(), "u.db")
        px = {"QQQ": 100.0, "NQ=F": 100.0}

        def us():
            return {s: (p, self.now.strftime("%Y-%m-%d %H:%M")) for s, p in px.items()}
        w = U.Watch(db, fetch_us=us, fetch_k=lambda: {"069500": (10000.0, "")},
                    mw_db=os.path.join(os.path.dirname(db), "mw.db"), state_now=lambda: "보통")
        self.now = datetime.datetime(2026, 12, 7, 9, 1)          # ★ 12-15 09:00은 개장 전 값이라 기준에서 뺌 → 09:01부터
        self.assertEqual(w.tick(self.now), [])                               # 기준점
        px.update(QQQ=98.8, **{"NQ=F": 98.9})
        self.now = datetime.datetime(2026, 12, 7, 10, 0)
        m = w.tick(self.now)
        self.assertTrue(any("수신" in x for x in m) and any("'방어'" in x for x in m))
        self.now = datetime.datetime(2026, 12, 7, 10, 1)
        self.assertEqual(w.tick(self.now), [])                               # 같은 레벨 두 번 안 보냄
        px.update(QQQ=97.5, **{"NQ=F": 97.8})
        self.now = datetime.datetime(2026, 12, 7, 10, 2)
        self.assertTrue(any("'쉼'이었을" in x for x in w.tick(self.now)))
        self.assertIn("쉼", U.report("2026-12-07", db))
        self.assertEqual(w.tick(datetime.datetime(2026, 12, 7, 15, 40)), [])  # 장 끝

    def test_stale_baseline(self):
        db = os.path.join(tempfile.mkdtemp(), "u.db")
        c = U._conn(db)
        c.execute("INSERT INTO ticks VALUES ('2026-12-07 09:00','QQQ',647.0,'2026-12-05 09:59')")   # 멈춘 금요일 값
        c.execute("INSERT INTO ticks VALUES ('2026-12-07 10:01','QQQ',650.0,'2026-12-07 10:01')")
        self.assertAlmostEqual(U.ret_from_open(c, "QQQ", "2026-12-07", 643.5), -1.0)

    def test_0900_excluded_from_base(self):           # ★ 12-15 12-14 KODEX200 09:00 78,885(전날 종가) → 09:01 80,170
        db = os.path.join(tempfile.mkdtemp(), "u.db")
        c = U._conn(db)
        c.execute("INSERT INTO ticks VALUES ('2026-12-14 09:00','069500',78885,'2026-12-14 09:00')")
        c.execute("INSERT INTO ticks VALUES ('2026-12-14 09:01','069500',80170,'2026-12-14 09:01')")
        c.execute("INSERT INTO ticks VALUES ('2026-12-14 10:06','069500',80745,'2026-12-14 10:06')")
        self.assertAlmostEqual(U.ret_from_open(c, "069500", "2026-12-14", 80170), 0.0)
        self.assertAlmostEqual(U.ret_from_high(c, "069500", "2026-12-14", 79665), (79665 / 80745 - 1) * 100)

    def test_brake_hits(self):
        self.assertIn(("A", "방어"), U.brake_hits(kr=-1.3))
        self.assertIn(("A", "쉼"), U.brake_hits(kr=-2.1))
        self.assertEqual(U.brake_hits(qqq=-1.0, nq=-0.1), [])                 # 선물이 확인 안 해 줌
        self.assertIn(("B", "방어"), U.brake_hits(qqq=-1.0, nq=-0.5))
        self.assertIn(("B", "방어"), U.brake_hits(nq=-0.9))                    # QQQ 없으면 선물로
        self.assertIn(("C", "방어"), U.brake_hits(kr=-1.1, qqq=-0.45))
        self.assertEqual(U.brake_hits(kr=-0.5, qqq=-0.2, nq=-0.2), [])

    def test_brake_sustain_and_record(self):          # A는 3분 연속이어야, 하루 레벨별 한 번, money_weather 기록
        d = tempfile.mkdtemp()
        px = {"069500": 100.0}

        def k():
            return {s: (p, self.now.strftime("%Y-%m-%d %H:%M")) for s, p in px.items()}
        w = U.Watch(os.path.join(d, "u.db"), fetch_us=lambda: {}, fetch_k=k, mw_db=os.path.join(d, "mw.db"),
                    state_now=lambda: "보통(대장 해제)")
        out = []
        for m, p in ((30, 100.0), (31, 98.7), (32, 98.7), (33, 98.6), (34, 98.6)):
            px["069500"] = p
            self.now = datetime.datetime(2026, 12, 14, 10, m)
            out.append([x for x in w.tick(self.now) if "수신" not in x])
        self.assertEqual([len(x) for x in out], [0, 0, 0, 1, 0])             # 31·32·33 세 번째에 한 번
        self.assertIn("'방어'였을 것", out[3][0])
        self.assertIn("실전이었다면: 보통 → 방어로 내림", out[3][0])
        self.assertIn("실전이어도 그대로", U.effect_line("쉼", "방어"))       # ★ 12-16 쉼인 날 '방어였을 것'은 올림이 아님
        self.assertIn("실전이어도 그대로", U.effect_line("방어", "방어"))
        self.assertEqual(U.effect_line("", "방어"), "")
        import sqlite3
        r = sqlite3.connect(os.path.join(d, "mw.db")).execute("SELECT trigger_type, prev_state, new_state, mode FROM intraday_weather").fetchall()
        self.assertEqual(r, [("A", "보통(대장 해제)", "방어", "관찰")])
        self.assertEqual(w.tick(datetime.datetime(2026, 12, 14, 9, 10)), [])  # 09:15 전엔 판정 안 함(기록만)

    def test_brake_rest_keeps_def_streak(self):       # ★ 12-15 아라 검토: 방어→쉼으로 더 빠질 때 연속 분이 끊기지 않게 · 날짜 바뀌면 초기화
        self.assertIn(("A", "방어"), U.brake_hits(kr=-2.1))
        d = tempfile.mkdtemp()
        px = {"069500": 100.0}

        def k():
            return {s: (p, self.now.strftime("%Y-%m-%d %H:%M")) for s, p in px.items()}
        w = U.Watch(os.path.join(d, "u.db"), fetch_us=lambda: {}, fetch_k=k, mw_db=os.path.join(d, "mw.db"), state_now=lambda: "보통")
        got = []
        for m, p in ((30, 100.0), (31, 98.6), (32, 98.3), (33, 97.9), (34, 97.9), (35, 97.9)):
            px["069500"] = p
            self.now = datetime.datetime(2026, 12, 14, 10, m)
            got.append("".join(x for x in w.tick(self.now) if "수신" not in x))
        self.assertIn("'방어'였을", got[3])                                  # -1.4 → -1.7 → -2.1: 3분째 방어
        self.assertIn("'쉼'이었을", got[5])                                  # 쉼 3분 연속(33·34·35)
        w.streak = {("A", "방어"): 2}
        w.streak_day = "2026-12-14"
        px["069500"] = 100.0
        self.now = datetime.datetime(2026, 12, 15, 9, 16)
        w.tick(self.now)
        self.assertEqual(w.streak, {})                                       # 다음 날 첫 판정에서 어제 것 지움


if __name__ == "__main__":
    unittest.main()
