"""★ 12-17 키움 통합 수급 장부 + 🧲 수급 연속성 — 받은 줄 읽기·저장(덮어쓰기)·과거 채우기 끝날짜 옮기기·연속 일수·돌아선 날 문구."""
import os
import sys
import tempfile
import unittest

_B = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_B, "intelligence"))
import kiwoom_flow as F  # noqa: E402

# 엠케이전자 [0258] 통합(대장 12-16 화면) — 최근이 앞
RAW = [{"dt": "20261216", "close_pric": "+10840", "orgn_daly_nettrde_qty": "-1361", "for_daly_nettrde_qty": "-647", "limit_exh_rt": "+5.5"},
       {"dt": "20261215", "close_pric": "+10520", "orgn_daly_nettrde_qty": "-52505", "for_daly_nettrde_qty": "-30668", "limit_exh_rt": "+5.4"},
       {"dt": "20261214", "close_pric": "+10390", "orgn_daly_nettrde_qty": "+241", "for_daly_nettrde_qty": "+58212", "limit_exh_rt": "+5.6"},
       {"dt": "20261211", "close_pric": "-10200", "orgn_daly_nettrde_qty": "-98968", "for_daly_nettrde_qty": "+12847", "limit_exh_rt": "+5.3"},
       {"dt": "20261210", "close_pric": "+10650", "orgn_daly_nettrde_qty": "-200", "for_daly_nettrde_qty": "+8264", "limit_exh_rt": "+5.3"},
       {"dt": "20261209", "close_pric": "+10600", "orgn_daly_nettrde_qty": "-2491", "for_daly_nettrde_qty": "+55280", "limit_exh_rt": "+5.2"},
       {"dt": "20261208", "close_pric": "+10730", "orgn_daly_nettrde_qty": "-3411", "for_daly_nettrde_qty": "+31042", "limit_exh_rt": "+5.1"},
       {"dt": "20261207", "close_pric": "+10410", "orgn_daly_nettrde_qty": "-3054", "for_daly_nettrde_qty": "+1824", "limit_exh_rt": "+5.0"},
       {"dt": "20261204", "close_pric": "-9900", "orgn_daly_nettrde_qty": "-4733", "for_daly_nettrde_qty": "-10839", "limit_exh_rt": "+5.0"}]


class T(unittest.TestCase):
    def setUp(self):
        self.db = os.path.join(tempfile.mkdtemp(), "f.db")

    def test_parse_save(self):
        rows = F.parse(RAW)
        self.assertEqual(rows[1], ("2026-12-15", 10520.0, -52505, -30668, 5.4))
        self.assertEqual(rows[3][1], 10200.0)                          # 종가 부호(-)는 등락 표시라 뗌
        self.assertEqual(F.save("033160", rows, self.db), 9)
        F.save("033160", [("2026-12-15", 10520.0, -52505, -30000, 5.4)], self.db)   # 정정 덮어쓰기
        self.assertEqual(F.stats("033160", "2026-12-15", self.db)["frgn_today"], -30000)

    def test_streak_and_turn(self):
        F.save("033160", F.parse(RAW[1:]), self.db)                   # 12-15 기준: 7일 매수 뒤 첫 매도
        s = F.stats("033160", db=self.db)
        self.assertEqual((s["frgn_streak"], s["inst_streak"]), (-1, -1))
        self.assertEqual(s["turn"]["days"], 6)                         # 12-07~14(이 표본은 6거래일)
        self.assertEqual(s["turn"]["built"], 58212 + 12847 + 8264 + 55280 + 31042 + 1824)
        ln = F.line(s)
        self.assertIn("외국인 6일 연속 매수 뒤 12-15 처음 매도(-3.1만주)", ln)
        self.assertIn("키움 통합", ln)
        self.assertEqual(F.line({"n": 0}), "")
        self.assertEqual(F._streak([3, 2, -1, 5]), 2)
        self.assertEqual(F._streak([-3, -2, 0]), -2)
        self.assertEqual(F._streak([0, 1]), 0)

    def test_backfill_moves_end(self):                                # 100일씩 끝 날짜 앞으로
        calls = []

        def fake(code, start, end, token):
            calls.append(end)
            e = end
            import datetime
            d = datetime.date(int(e[:4]), int(e[4:6]), int(e[6:]))
            return [((d - datetime.timedelta(days=i)).isoformat(), 100.0, 1, 1, 1.0) for i in range(100)]
        import datetime
        since = (datetime.date.today() - datetime.timedelta(days=199)).isoformat()   # ★ 12-18 오늘 기준(고정 날짜면 날이 지나며 3번째 호출이 생김 — 아라 발견)
        n = F.backfill(["A"], since=since, db=self.db, token="x", fetch_fn=fake, sleep=lambda s: None)
        self.assertEqual(n, 200)                                       # 100일씩 2번이면 오늘-199일까지 닿음
        self.assertEqual(len(calls), 2)
        self.assertLess(calls[1], calls[0])

    def test_run_daily_counts_fail(self):
        def bad(code, s, e, t):
            raise RuntimeError("x")
        r = F.run_daily(["A", "B"], db=self.db, token="x", fetch_fn=bad, sleep=lambda s: None)
        self.assertEqual((r["rows"], r["fail"]), (0, 2))


class Wide(unittest.TestCase):
    def test_universe_wide(self):             # ★ 12-25 관심 대상 + 시총 1,000억↑, 겹치면 한 번
        import types
        saved = {k: sys.modules.get(k) for k in ("broker_view", "low_pbr_watch")}
        sys.modules["broker_view"] = types.SimpleNamespace(universe=lambda: ["A", "B"])
        sys.modules["low_pbr_watch"] = types.SimpleNamespace(mcap_codes=lambda m: ["B", "C"])
        try:
            self.assertEqual(F.universe_wide(), ["A", "B", "C"])
        finally:
            for k, v in saved.items():
                if v is None:
                    sys.modules.pop(k, None)
                else:
                    sys.modules[k] = v


class ZeroFrgn1229(unittest.TestCase):
    """★ 12-29 그날 외국인 0 비율 — 아침 보강으로 채워졌는지 로그용."""
    def test_ratio(self):
        import tempfile, os, datetime
        db = os.path.join(tempfile.mkdtemp(), "f.db")
        c = F._conn(db)
        y = (datetime.date.today() - datetime.timedelta(days=1)).isoformat()
        c.executemany("INSERT INTO flow VALUES (?,?,?,?,?,?,?)",
                      [(y, "000001", 1, 1, 0, 0, "x"), (y, "000002", 1, 1, 5, 0, "x")])
        c.commit(); c.close()
        self.assertEqual(F.zero_frgn_ratio(db), f"{y} 1/2")


if __name__ == "__main__":
    unittest.main()
