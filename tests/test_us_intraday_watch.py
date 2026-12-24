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
                    mw_db=os.path.join(os.path.dirname(db), "mw.db"), state_now=lambda: "보통", live=False)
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

    def test_release_observation(self):          # ★ 12-25 2차 ①: 걸린 뒤 저점 +0.7%↑ 두 지수 & 선물 10분 안 빠짐 → 기록만
        db = os.path.join(tempfile.mkdtemp(), "u.db")
        c = U._conn(db)
        day = "2026-12-28"
        c.execute("INSERT INTO alerts VALUES (?, '10:00', '방어', 'A', '')", (day,))
        for hm, k2, k1, nq in (("10:00", 100.0, 100.0, 100.0), ("10:05", 99.0, 99.0, 100.0), ("10:10", 99.5, 99.5, 100.0)):
            for s, p in (("069500", k2), ("229200", k1), ("NQ=F", nq)):
                c.execute("INSERT INTO ticks VALUES (?,?,?,?)", (f"{day} {hm}", s, p, f"{day} {hm}"))
        c.commit()
        w = U.Watch(db, fetch_us=lambda: {}, fetch_k=lambda: {}, mw_db=os.path.join(os.path.dirname(db), "mw.db"),
                    state_now=lambda: "방어", live=False)
        now = datetime.datetime(2026, 12, 28, 10, 15)
        ts = now.strftime("%Y-%m-%d %H:%M")
        q = {"069500": (99.6, ts), "229200": (99.8, ts), "NQ=F": (100.1, ts)}
        self.assertEqual(w._release_watch(c, day, now, q), [])                       # 코스피200 +0.6%뿐 → 아직
        q["069500"] = (99.8, ts)
        m = w._release_watch(c, day, now, q)
        self.assertTrue(m and "풀었을 것" in m[0] and "보통" in m[0])
        self.assertEqual(w._release_watch(c, day, now, q), [])                       # 하루 레벨별 한 번
        self.assertIn("풀었을 것", U.report(day, db))
        c.execute("DELETE FROM release_obs")
        q["NQ=F"] = (99.9, ts)
        self.assertEqual(w._release_watch(c, day, now, q), [])                       # 선물 10분 하락 → 안 풂
        # ★ 아라 #34①: 쉼 → 방어 풀었을 것 뒤엔 그 시각부터 방어 → 보통도
        c.execute("INSERT INTO alerts VALUES (?, '10:05', '쉼', 'A', '')", (day,))
        q["NQ=F"] = (100.1, ts)
        self.assertIn("'쉼' → '방어'", w._release_watch(c, day, now, q)[0])
        for s, p in (("069500", 99.8), ("229200", 99.8), ("NQ=F", 100.1)):
            c.execute("INSERT INTO ticks VALUES (?,?,?,?)", (f"{day} 10:15", s, p, f"{day} 10:15"))
        later = datetime.datetime(2026, 12, 28, 10, 30)
        ts2 = later.strftime("%Y-%m-%d %H:%M")
        q2 = {"069500": (100.6, ts2), "229200": (100.6, ts2), "NQ=F": (100.2, ts2)}
        self.assertIn("'방어' → '보통", w._release_watch(c, day, later, q2)[0])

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
        self.assertIn(("A", "방어"), U.brake_hits(kr=-2.1))                     # ★ 12-19 안건 17: 방어 -2.0 / 쉼 -3.0
        self.assertNotIn(("A", "방어"), U.brake_hits(kr=-1.3))                  # 예전 -1.2는 이제 안 걸림
        self.assertIn(("A", "쉼"), U.brake_hits(kr=-3.1))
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
                    state_now=lambda: "보통(대장 해제)", live=False)
        out = []
        for m, p in ((30, 100.0), (31, 97.9), (32, 97.9), (33, 97.8), (34, 97.8)):   # ★ 12-19 A 기준 -2.0(안건 17)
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
        w = U.Watch(os.path.join(d, "u.db"), fetch_us=lambda: {}, fetch_k=k, mw_db=os.path.join(d, "mw.db"), state_now=lambda: "보통", live=False)
        got = []
        for m, p in ((30, 100.0), (31, 97.8), (32, 97.5), (33, 96.9), (34, 96.9), (35, 96.9)):   # ★ 12-19 -2.0/-3.0
            px["069500"] = p
            self.now = datetime.datetime(2026, 12, 14, 10, m)
            got.append("".join(x for x in w.tick(self.now) if "수신" not in x))
        self.assertIn("'방어'였을", got[3])                                  # -2.2 → -2.5 → -3.1: 3분째 방어
        self.assertIn("'쉼'이었을", got[5])                                  # 쉼 3분 연속(33·34·35)
        w.streak = {("A", "방어"): 2}
        w.streak_day = "2026-12-14"
        px["069500"] = 100.0
        self.now = datetime.datetime(2026, 12, 15, 9, 16)
        w.tick(self.now)
        self.assertEqual(w.streak, {})                                       # 다음 날 첫 판정에서 어제 것 지움



class Live(unittest.TestCase):                        # ★ 12-19 안건 17 실전 — 진짜 상태 파일 안 건드림(임시 파일)
    def setUp(self):
        import json
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "core"))
        import weather_control as WC
        self.WC, self.d = WC, tempfile.mkdtemp()
        self.old = dict(WC.STATE_FILES)
        WC.STATE_FILES.clear()
        WC.STATE_FILES.update({b: os.path.join(self.d, f"{b}.json") for b in ("sbot", "daybot")})
        self.day = datetime.date(2026, 12, 21)
        for f in WC.STATE_FILES.values():
            json.dump({"weather": {"date": self.day.isoformat(), "state": "보통", "label": "🟡 보통"}}, open(f, "w"))

    def tearDown(self):
        self.WC.STATE_FILES.clear()
        self.WC.STATE_FILES.update(self.old)

    def st(self, b="sbot"):
        import json
        return json.load(open(self.WC.STATE_FILES[b]))

    def test_lower_only_and_rest_pauses(self):
        now = datetime.datetime(2026, 12, 21, 10, 0)
        r = self.WC.apply_intraday("방어", "A", now)
        self.assertEqual([(b, a, c) for b, a, c, _ in r], [("sbot", "보통", "방어"), ("daybot", "보통", "방어")])
        self.assertEqual(self.WC.apply_intraday("방어", "A", now)[0][2], "방어")      # 같은 레벨 — 그대로
        self.WC.apply_intraday("쉼", "A", now)
        s = self.st()
        self.assertEqual((s["weather"]["state"], s["paused"], s["pause_reason"]), ("쉼", True, "weather_rest"))
        self.assertEqual(self.WC.apply_intraday("방어", "A", now)[0][2], "쉼")        # 올리지 않음

    def test_override_cooldown_and_rerelease(self):
        board = {"date": self.day.isoformat(), "stock_total": (40, "🟠 방어")}
        import unittest.mock as um
        with um.patch.object(self.WC, "log_override"), um.patch("datetime.datetime", wraps=datetime.datetime) as dt:
            dt.now.return_value = datetime.datetime(2026, 12, 21, 10, 0)
            self.WC.apply(board, override="보통")                                   # 대장 해제 10:00
        r = self.WC.apply_intraday("방어", "A", datetime.datetime(2026, 12, 21, 10, 20))
        self.assertIn("쿨다운", r[0][3])                                            # 20분 — 안 내림
        r = self.WC.apply_intraday("방어", "A", datetime.datetime(2026, 12, 21, 10, 31))
        self.assertEqual(r[0][2], "방어")
        self.assertIn("대장 해제를 뚫고", r[0][3])
        with um.patch.object(self.WC, "log_override"):
            self.WC.apply(board, override="보통")                                   # 대장 다시 해제
        self.assertTrue(self.st()["weather"].get("no_intraday"))
        r = self.WC.apply_intraday("쉼", "A", datetime.datetime(2026, 12, 21, 14, 0))
        self.assertIn("오늘은 더 안 내림", r[0][3])

    def test_watch_live_message(self):
        d = tempfile.mkdtemp()
        px = {"069500": 100.0}
        got = []
        w = U.Watch(os.path.join(d, "u.db"), fetch_us=lambda: {}, fetch_k=lambda: {s: (p, self.now.strftime("%Y-%m-%d %H:%M")) for s, p in px.items()},
                    mw_db=os.path.join(d, "mw.db"), state_now=lambda: "보통", live=True,
                    apply_fn=lambda lv, why, now: got.append(lv) or [("sbot", "보통", lv, "x")])
        out = []
        for m, p in ((30, 100.0), (31, 97.9), (32, 97.9), (33, 97.8)):
            px["069500"] = p
            self.now = datetime.datetime(2026, 12, 21, 10, m)
            out += [x for x in w.tick(self.now) if "수신" not in x]
        self.assertEqual(got, ["방어"])
        self.assertIn("장중 날씨 실전", out[0])
        self.assertIn("로 내림", out[0])
        import sqlite3
        self.assertEqual(sqlite3.connect(os.path.join(d, "mw.db")).execute("SELECT mode FROM intraday_weather").fetchone()[0], "실전")

    def test_partial_cooldown_does_not_skip_after_cooldown(self):
        """한 봇이 이미 '방어'고 다른 봇만 해제 쿨다운 중이면 sent를 찍지 않고 쿨다운 뒤 내린다."""
        import json
        json.dump({"weather": {"date": self.day.isoformat(), "state": "방어", "label": "🟠 방어"}},
                  open(self.WC.STATE_FILES["sbot"], "w"))
        json.dump({"weather": {"date": self.day.isoformat(), "state": "보통", "label": "🟡 보통",
                               "override": True, "override_at": "1015"}},
                  open(self.WC.STATE_FILES["daybot"], "w"))
        d = tempfile.mkdtemp()
        px = {"069500": 100.0}
        got = []
        w = U.Watch(os.path.join(d, "u.db"), fetch_us=lambda: {},
                    fetch_k=lambda: {s: (p, self.now.strftime("%Y-%m-%d %H:%M")) for s, p in px.items()},
                    mw_db=os.path.join(d, "mw.db"), state_now=lambda: "보통", live=True,
                    apply_fn=lambda lv, why, now: got.append((now.strftime("%H:%M"), lv)) or [("daybot", "보통", lv, "x")])
        for hh, mm, p in ((10, 20, 100.0), (10, 21, 97.9), (10, 22, 97.9), (10, 23, 97.8)):
            px["069500"] = p
            self.now = datetime.datetime(2026, 12, 21, hh, mm)
            w.tick(self.now)
        self.assertEqual(got, [])                                                   # 쿨다운 중엔 보류(sent 안 찍음)
        self.now = datetime.datetime(2026, 12, 21, 10, 46)
        w.tick(self.now)
        self.assertEqual(got, [("10:46", "방어")])                                  # 쿨다운 끝나자마자 적용


if __name__ == "__main__":
    unittest.main()
