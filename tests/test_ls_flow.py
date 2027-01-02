"""★ 2027-01-02 20:10 수급 LS 이관 전 병행 수집(ls_flow) — t1717 gubun=0 순매수 칸 짝·덮어쓰기·키움 대조·리나 연결. 진짜 LS·DB 안 씀."""
import os
import sqlite3
import sys
import tempfile
import unittest

_B = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_B, "intelligence"))
sys.path.insert(0, os.path.join(_B, "core"))
import ls_flow as L  # noqa: E402


class FakeLS:
    def __init__(self, inst=100.0):
        self.inst, self.calls = inst, []

    def tr(self, path, tr_cd, body, cont_key="", cont=False):
        b = body["t1717InBlock"]
        assert path == "/stock/frgr-itt" and tr_cd == "t1717" and b["gubun"] == "0" and b["exchgubun"] in ("U", "K")
        self.calls.append((b["shcode"], b["exchgubun"]))
        inst_now = self.inst if b["exchgubun"] == "U" else self.inst - 7          # K = KRX만(NXT 몫 빠짐)
        row = lambda d, inst: {"date": d, "close": "1000", "volume": "50", "tjj0018_vol": str(inst), "tjj0016_vol": "30",
                               "tjj0009_vol": "20", "tjj0006_vol": "-5", "tjj0000_vol": "7", "tjj0007_vol": "1"}
        return {"t1717OutBlock": [row("20261230", inst_now), row("20261229", 40)]}, ""


class Flow(unittest.TestCase):
    def setUp(self):
        d = tempfile.mkdtemp()
        self.db, self.kw = os.path.join(d, "ls.db"), os.path.join(d, "kw.db")
        c = sqlite3.connect(self.kw)
        c.execute("CREATE TABLE flow (date TEXT, code TEXT, close REAL, inst INT, frgn INT, frgn_limit_rt REAL, updated_at TEXT)")
        c.executemany("INSERT INTO flow VALUES (?,?,?,?,?,NULL,'')", [("2026-12-30", "A", 1000, 100, 20), ("2026-12-30", "B", 1000, 99, 0)])
        c.commit(); c.close()

    def test_fields_and_overwrite(self):
        r = L.run_daily(["A", "B"], day="2026-12-30", ls=FakeLS(), db=self.db)
        self.assertEqual((r["codes"], r["rows"], r["rows_k"], r["fail"]), (2, 4, 4, 0))
        c = sqlite3.connect(self.db)
        self.assertEqual(c.execute("SELECT inst, frgn_total, frgn_reg, pension, samo, etc_corp FROM flow WHERE date='2026-12-30' AND code='A'").fetchone(),
                         (100.0, 30.0, 20.0, -5.0, 7.0, 1.0))
        self.assertEqual(c.execute("SELECT inst FROM flow_k WHERE date='2026-12-30' AND code='A'").fetchone()[0], 93.0)   # ★ K 따로
        c.close()
        L.run_daily(["A"], day="2026-12-30", ls=FakeLS(inst=111), db=self.db)      # 다음 날 다시 받으면 덮어씀
        c = sqlite3.connect(self.db)
        self.assertEqual(c.execute("SELECT inst FROM flow WHERE date='2026-12-30' AND code='A'").fetchone()[0], 111.0)
        c.close()

    def test_compare(self):
        L.run_daily(["A", "B"], day="2026-12-30", ls=FakeLS(), db=self.db)
        m = L.compare("2026-12-30", db=self.db, kw_db=self.kw)
        self.assertEqual((m["n"], m["inst_same"], m["frgn_reg_same"], m["frgn_total_same"], m["kw_frgn_zero"]), (2, 50.0, 50.0, 0.0, 50.0))
        self.assertEqual(L.prev_trading_day("2026-12-31", db=self.db), "2026-12-30")

    def test_lina_wired(self):
        src = open(os.path.join(_B, "lina_bot", "lina_bot.py"), encoding="utf-8").read()
        self.assertIn("ls_flow.run_daily, kiwoom_flow.universe_wide(), today", src); self.assertIn('hhmm >= "1800"', src)


if __name__ == "__main__":
    unittest.main()
