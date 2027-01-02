"""★ 2027-01-02 🚇 터널 점검표(scripts/tunnel_check.py) — 시장 대비 %p·관문 신호등·과열 꼬리표·해제 관찰·고무공 바로/대기. 진짜 DB 안 씀."""
import json
import os
import sqlite3
import sys
import tempfile
import unittest

_B = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_B, "scripts"))
import tunnel_check as T  # noqa: E402

DAYS = ["2027-01-04", "2027-01-05", "2027-01-06", "2027-01-07", "2027-01-08", "2027-01-11", "2027-01-12"]


class TC(unittest.TestCase):
    def setUp(self):
        d = tempfile.mkdtemp()
        self.tdb, self.udb, self.ddb = (os.path.join(d, n) for n in ("t.db", "u.db", "d.db"))
        c = sqlite3.connect(self.tdb)
        c.execute("CREATE TABLE tunnel_log (ts TEXT, day TEXT, bot TEXT, engine TEXT, code TEXT, name TEXT, price REAL, action TEXT, "
                  "why TEXT, factors TEXT, amount INTEGER, mode TEXT, bought_qty INTEGER, bought_price REAL)")
        c.execute("CREATE TABLE follow (day TEXT, bot TEXT, code TEXT, action TEXT, price REAL, close0 REAL, d1 REAL, d5 REAL, d10 REAL, "
                  "PRIMARY KEY(day, bot, code, action))")
        rows = []
        for i in range(10):                      # 통과 10건 D+5 +2% · 과열 skip 10건 D+5 -3% (+꼬리표 통과 1건)
            rows.append(("2027-01-04 10:00:00", "2027-01-04", "sbot", "e", f"1{i:05d}", f"통과{i}", 1000, "buy", "", "{}", 0, "", 1, 1000))
            rows.append(("2027-01-04 10:01:00", "2027-01-04", "sbot", "e", f"2{i:05d}", f"과열{i}", 1000, "skip", "과열 20일선 +18%", "{}", 0, "", 0, 0))
        rows.append(("2027-01-04 10:02:00", "2027-01-04", "sbot_shadow", "e", "300000", "꼬리", 1000, "buy", "",
                     json.dumps({"overheat_watch": True}), 0, "", 0, 0))
        c.executemany("INSERT INTO tunnel_log VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
        f = [("2027-01-04", "sbot", f"1{i:05d}", "buy", 1000, 0, 1, 2, 3) for i in range(10)]
        f += [("2027-01-04", "sbot", f"2{i:05d}", "skip", 1000, 0, -1, -3, -4) for i in range(10)]
        f.append(("2027-01-04", "sbot_shadow", "300000", "buy", 1000, 0, 0, 5, 6))
        c.executemany("INSERT INTO follow VALUES (?,?,?,?,?,?,?,?,?)", f)
        c.commit()
        c.close()
        u = sqlite3.connect(self.udb)
        u.execute("CREATE TABLE ticks (ts TEXT, sym TEXT, price REAL, quote_ts TEXT)")
        u.execute("CREATE TABLE release_obs (date TEXT, at TEXT, from_lv TEXT, to_lv TEXT, alert_at TEXT, kospi_rb REAL, kosdaq_rb REAL, "
                  "nq10 REAL, kospi_px REAL, PRIMARY KEY(date, from_lv))")
        for i, d in enumerate(DAYS):             # 시장: 하루 +0.2%씩 → 5거래일 약 +1%
            for s in T.BENCH:
                u.execute("INSERT INTO ticks VALUES (?,?,?,?)", (f"{d} 15:20", s, 100 * (1.002 ** i), ""))
        u.execute("INSERT INTO ticks VALUES (?,?,?,?)", ("2027-01-05 11:00", "069500", 99, ""))
        u.execute("INSERT INTO release_obs VALUES ('2027-01-05','11:00','방어','보통','10:00',0.8,0.9,0.1,99)")
        u.commit()
        u.close()
        dd = sqlite3.connect(self.ddb)
        dd.execute("CREATE TABLE candidate_log (id INTEGER PRIMARY KEY, ts TEXT, code TEXT, stock_name TEXT, source_tier TEXT, price REAL, "
                   "change_rate REAL, ask_bid_ratio REAL, bought INTEGER, skip_reason TEXT, raw_market_data TEXT, raw_hoga_data TEXT)")
        dd.execute("CREATE TABLE trades (id INTEGER PRIMARY KEY, code TEXT, stock_name TEXT, buy_price REAL, buy_time TEXT, sell_price REAL, "
                   "sell_time TEXT, qty INTEGER, profit_rate REAL, sell_reason TEXT, buy_tag TEXT, hold_days INTEGER)")
        dd.execute("INSERT INTO candidate_log (ts,code,stock_name,source_tier,bought) VALUES ('2027-01-05 10:00','400000','공A','swing_rubber',1)")
        dd.execute("INSERT INTO candidate_log (ts,code,stock_name,source_tier,bought) VALUES ('2027-01-05 11:00','400001','공B','swing_rubber_wait',1)")
        dd.execute("INSERT INTO trades (code,stock_name,buy_price,buy_time,sell_time,qty,profit_rate) VALUES "
                   "('400000','공A',1,'2027-01-05 10:00','2027-01-07',1,4.0)")
        dd.commit()
        dd.close()
        self.md = T.build("2027-01-15", db=self.tdb, us_db=self.udb, daybot_db=self.ddb)

    def test_bench(self):
        cl = T.bench_closes(self.udb)
        self.assertAlmostEqual(T.bench_ret("2027-01-04", 5, cl), 1.0, places=1)
        self.assertIsNone(T.bench_ret("2027-01-12", 5, cl))

    def test_light(self):
        self.assertTrue(T._light(3, 5, 0).startswith("⚪"))
        self.assertTrue(T._light(10, 3, 1).startswith("⚠️"))
        self.assertTrue(T._light(10, -3, 1).startswith("✅"))
        self.assertTrue(T._light(10, 1.5, 1).startswith("➖"))

    def test_report(self):
        md = self.md
        self.assertIn("실제 **20**", md)
        self.assertIn("+1.00%p", md)                  # 통과 D+5 +2% − 시장 +1% ≈ +1.0%p
        self.assertIn("✅ 제 역할", md)                # 과열 skip -3% − 시장 = -4%p < 통과
        self.assertIn("과열로 막은 것: **10건**", md)
        self.assertIn("꼬리표(막지 않고 통과)한 것: 1건", md)
        self.assertIn("2027-01-05 | 11:00 | 방어", md)   # 해제 관찰 99 → 15:20 100.2 = 오름
        self.assertIn("1번 중 **1번 올랐음**", md)
        self.assertIn("| 바로 삼 | 1 | 1 | +4.00%", md)
        self.assertIn("| 대기 뒤 삼 | 1 | 0 |", md)


if __name__ == "__main__":
    unittest.main()
