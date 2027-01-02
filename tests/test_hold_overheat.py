"""★ 2027-01-02 🔥 보유 과열 경보(hold_overheat) — 단계 판정·알림 문구(새로/어제도)·자료 없으면 0·CARE 연결. 진짜 DB 안 씀."""
import datetime
import os
import sqlite3
import sys
import tempfile
import unittest

_B = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_B, "intelligence"))
import hold_overheat as H  # noqa: E402

DAY = "2027-01-04"


class Oh(unittest.TestCase):
    def setUp(self):
        d = tempfile.mkdtemp()
        self.db, self.daily, self.mcap = (os.path.join(d, f) for f in ("a.db", "d.db", "m.db"))
        c = sqlite3.connect(self.daily)
        c.execute("CREATE TABLE kr_stock_daily_data (date TEXT, stock_name TEXT, open_price REAL, high_price REAL, low_price REAL, "
                  "close_price REAL, volume REAL, trade_value REAL)")
        c.commit(); c.close()
        m = sqlite3.connect(self.mcap); m.execute("CREATE TABLE mcap (week TEXT, code TEXT, name TEXT, mcap_eok REAL)")
        for cd in ("A", "B", "C"):
            m.execute("INSERT INTO mcap VALUES ('2026-12-28', ?, ?, 1000)", (cd, cd))
        m.commit(); m.close()

    def put(self, name, closes, tv_last, vol_last=1e6, day=DAY, o=None):
        c = sqlite3.connect(self.daily)
        base = datetime.date.fromisoformat(day) - datetime.timedelta(days=len(closes) - 1)
        for i, cl in enumerate(closes):
            last = i == len(closes) - 1
            d = (base + datetime.timedelta(days=i)).isoformat()
            c.execute("INSERT INTO kr_stock_daily_data VALUES (?,?,?,?,?,?,?,?)",
                      (d, name, o if (last and o) else cl, cl, cl, cl, vol_last if last else 1e6, tv_last if last else 1e9))
        c.commit(); c.close()

    def st(self, code, name):
        return H.stage(code, name, DAY, self.daily, self.mcap)

    def test_stage3_ret20_turnover(self):
        self.put("A", [10000 + i * 160 for i in range(20)] + [13500], tv_last=250e8)   # 20일 +35%(천천히) × 회전율 25% — 당일은 +3%대
        s = self.st("A", "A"); self.assertEqual(s["stage"], 3); self.assertIn("회전율 25.0%", s["why"][0])

    def test_stage2_disp_volume(self):
        self.put("B", [10000 + i * 110 for i in range(20)] + [12300], tv_last=50e8, vol_last=6e6)   # 20일 +23%·이격 +12%대 → 2단계 조건(이격20·20일30) 못 채움
        s = self.st("B", "B"); self.assertLess(s["stage"], 2)
        self.put("C", [10000] * 15 + [10000, 10500, 11000, 11500, 12000, 13200], tv_last=120e8)   # 20일 +32% × 회전율 12%
        self.assertEqual(self.st("C", "C")["stage"], 2)

    def test_no_data_today(self):
        self.put("A", [10000] * 21, tv_last=1e9, day="2027-01-01")        # 그날 일봉 없음
        self.assertEqual(self.st("A", "A")["stage"], 0)

    def test_run_msg_new_and_repeat(self):
        self.put("A", [10000 + i * 160 for i in range(20)] + [13500], tv_last=250e8)
        r = H.run([("A", "A", -5.0), ("Z", "없는종목", 1.0)], DAY, self.db, self.daily, self.mcap)
        self.assertEqual(r["n"], 1); self.assertIn("🔴 **A**(A) 3단계 · 평가 -5.0%", r["msg"]); self.assertIn("자동 매도 X", r["msg"])
        # 다음 날도 과열이면 '어제도' 줄로
        c = sqlite3.connect(self.daily)
        c.execute("INSERT INTO kr_stock_daily_data VALUES ('2027-01-05','A',13800,13800,13800,13800,1e6,250e8)"); c.commit(); c.close()
        r2 = H.run([("A", "A", -1.0)], "2027-01-05", self.db, self.daily, self.mcap)
        self.assertIn("어제도 과열", r2["msg"])
        self.assertEqual(H.latest(self.db)["A"][0], 3)

    def test_quiet_returns_empty(self):
        self.put("A", [10000 + i for i in range(21)], tv_last=1e8)
        self.assertEqual(H.run([("A", "A", 0)], DAY, self.db, self.daily, self.mcap)["msg"], "")

    def test_wired(self):
        lina = open(os.path.join(_B, "lina_bot", "lina_bot.py"), encoding="utf-8").read()
        dash = open(os.path.join(_B, "interface", "dashboard.py"), encoding="utf-8").read()
        care = open(os.path.join(_B, "interface", "kiwoom_care_view.py"), encoding="utf-8").read()
        self.assertIn("hold_overheat.run, hold, today", lina); self.assertIn('hhmm >= "2105"', lina)
        self.assertIn("hold_overheat.latest()", dash); self.assertIn("🔥 과열", care)


if __name__ == "__main__":
    unittest.main()
