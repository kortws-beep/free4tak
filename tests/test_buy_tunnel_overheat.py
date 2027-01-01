"""★ 2027-01-01 매수 터널 4-b 과열(전날 종가 기준) — 20일선 이격 +15%↑ · 5일 +20%↑ · 전날 회전율 10%↑ → skip, 자사주 예외,
5일 +15~20%는 꼬리표만, 자료 없으면 통과. 진짜 DB 안 씀(임시 폴더)."""
import datetime
import os
import sqlite3
import sys
import unittest

_B = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _B)
from test_buy_tunnel import Base, T, DAY  # noqa: E402


class Overheat(Base):
    def setUp(self):
        super().setUp()
        c = sqlite3.connect(self.p["daily"])
        c.execute("DROP TABLE kr_stock_daily_data")
        c.execute("CREATE TABLE kr_stock_daily_data (date TEXT, stock_name TEXT, close_price REAL, high_price REAL, trade_value REAL)")
        c.commit(); c.close()
        self.p["mcap"] = os.path.join(os.path.dirname(self.p["daily"]), "mcap.db")
        m = sqlite3.connect(self.p["mcap"]); m.execute("CREATE TABLE mcap (week TEXT, code TEXT, name TEXT, mcap_eok REAL)")
        m.execute("INSERT INTO mcap VALUES ('2026-12-21', '000010', '배', 1000)"); m.commit(); m.close()   # 시총 1,000억

    def series(self, closes, tv_last=1e9, name="배"):
        """closes = 오래된 → 전날 순 20개. 전날 거래대금 tv_last(원)."""
        c = sqlite3.connect(self.p["daily"])
        d0 = datetime.date(2026, 12, 5)             # 20일 → 12-24에 끝(시험 기준일 12-28과 4일 — 묵은 자료 가드 안 걸리게)
        for i, cl in enumerate(closes):
            d = (d0 + datetime.timedelta(days=i)).isoformat()
            c.execute("INSERT INTO kr_stock_daily_data VALUES (?,?,?,?,?)", (d, name, cl, cl, tv_last if i == len(closes) - 1 else 1e9))
        c.execute("INSERT INTO kr_stock_daily_data VALUES (?,?,?,?,?)", (DAY, name, 99999, 99999, 9e15))   # 오늘 줄은 안 봐야
        c.commit(); c.close()

    def j2(self, price, **kw):
        return self.j(price=price, quote={"prev_close": price, "volume": 500_000, "ask_rsqn": 3000, "bid_rsqn": 1000}, **kw)

    def test_ma20_disp_skip(self):
        self.series([10000] * 19 + [12500])                     # 전날 종가가 20일 평균보다 +19% 남짓
        r = self.j2(12500)
        self.assertEqual(r["action"], "skip"); self.assertIn("과열(전날) 20일선", r["why"][0])
        self.assertGreaterEqual(r["factors"]["overheat"]["prev_ma20_disp"], 15)

    def test_ret5_skip_and_watch(self):
        self.series([10000] * 14 + [10000, 10300, 10700, 11100, 11600, 12100])   # 5일 +21%, 20일선 +13%대
        r = self.j2(12100)
        self.assertEqual(r["action"], "skip"); self.assertIn("5일 +", r["why"][0])

    def test_watch_only_15_to_20(self):
        self.series([10000] * 14 + [10000, 10200, 10500, 10800, 11100, 11600])   # 5일 +16%, 20일선 +12.6%
        r = self.j2(11600)
        self.assertNotEqual(r["action"], "skip")
        self.assertTrue(r["factors"].get("overheat_watch"))

    def test_turnover_skip(self):
        self.series([10000] * 20, tv_last=120e8)                 # 전날 거래대금 120억 ÷ 시총 1,000억 = 12%
        r = self.j2(10000)
        self.assertEqual(r["action"], "skip"); self.assertIn("회전율 12.0%", r["why"][0])

    def test_buyback_exempt(self):
        self.series([10000] * 19 + [12500])
        r = self.j2(12500, engine="buyback")
        self.assertNotIn("과열(전날)", " ".join(r["why"]))
        self.assertIsInstance(r["factors"]["overheat"], dict)   # 값은 기록

    def test_no_data_passes(self):
        r = self.j2(10000)                                       # 일봉 없음 → fail-open
        self.assertEqual(r["factors"]["overheat"], "미수집")
        self.assertNotIn("과열(전날)", " ".join(r["why"]))

    def test_new_listing_short_history(self):            # ★ 아라 사후 검토 ① 상장 8일차 — 20일선은 못 봐도 5일·회전율은 봄
        c = sqlite3.connect(self.p["daily"])
        for i, cl in enumerate([10000, 10500, 11000, 11500, 12000, 12500, 13000, 13500]):
            c.execute("INSERT INTO kr_stock_daily_data VALUES (?,?,?,?,?)", (f"2026-12-{16 + i:02d}", "배", cl, cl, 1e9))
        c.commit(); c.close()
        r = self.j2(13500)
        self.assertEqual(r["action"], "skip"); self.assertIn("5일 +", r["why"][0])
        self.assertNotIn("prev_ma20_disp", r["factors"]["overheat"])

    def test_stale_data_ignored(self):                   # ★ 아라 사후 검토 ③ 마지막 일봉이 10일↑ 묵음 → 안 믿고 통과
        c = sqlite3.connect(self.p["daily"])
        for i in range(20):
            c.execute("INSERT INTO kr_stock_daily_data VALUES (?,?,?,?,?)", (f"2026-11-{i + 1:02d}", "배", 10000 if i < 19 else 13000, 0, 1e9))
        c.commit(); c.close()
        r = self.j2(13000)
        self.assertEqual(r["factors"]["overheat"], "미수집"); self.assertNotIn("과열(전날)", " ".join(r["why"]))

    def test_calm_passes(self):
        self.series([10000 + i * 10 for i in range(20)])
        r = self.j2(10190)
        self.assertEqual(r["action"], "buy"); self.assertFalse(r["factors"].get("overheat_watch"))


if __name__ == "__main__":
    unittest.main()
