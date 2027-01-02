"""★ 2027-01-02 시장 투자자 수급 LS 병행(ls_market_flow) — K·N·U 세 갈래 저장 · 네이버 대조 · 리나 연결. 진짜 LS·DB 안 씀."""
import os
import sqlite3
import sys
import tempfile
import unittest

_B = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_B, "intelligence"))
import ls_market_flow as M  # noqa: E402

VAL = {"K": (11490, -2431, -9284), "N": (4531, -2425, -1959), "U": (16021, -4856, -11242)}


class FakeLS:
    def tr(self, path, tr_cd, body, cont_key="", cont=False):
        b = body["t1665InBlock"]
        assert path == "/stock/chart" and tr_cd == "t1665"
        p, f, i = VAL[b["exchgubun"]]
        return {"t1665OutBlock1": [{"date": "20261230", "sa_08": p, "sa_17": f, "sa_18": i, "sa_06": 10}]}, ""


class Flow(unittest.TestCase):
    def setUp(self):
        d = tempfile.mkdtemp()
        self.db, self.nv = os.path.join(d, "m.db"), os.path.join(d, "nv.db")
        c = sqlite3.connect(self.nv)
        c.execute("CREATE TABLE market_investor (date TEXT, market TEXT, personal REAL, foreign_ REAL, institution REAL)")
        c.execute("INSERT INTO market_investor VALUES ('2026-12-30','KOSPI',11489,-2398,-9305)"); c.commit(); c.close()

    def test_run_and_compare(self):
        self.assertEqual(M.run("2026-12-30", ls=FakeLS(), db=self.db)["rows"], 6)            # 2시장 × K·N·U
        c = sqlite3.connect(self.db)
        u = c.execute("SELECT personal, foreign_, institution, pension FROM market_investor WHERE market='KOSPI' AND exch='U'").fetchone()
        c.close()
        self.assertEqual(u, (16021.0, -4856.0, -11242.0, 10.0))
        cm = {x["market"]: x for x in M.compare("2026-12-30", db=self.db, naver_db=self.nv)}
        self.assertEqual(cm["KOSPI"]["naver_vs_lsK_foreign"], 33); self.assertEqual(cm["KOSPI"]["nxt_foreign"], -2425.0)
        self.assertIsNone(cm["KOSDAQ"]["naver_vs_lsK_foreign"])                           # 네이버 줄 없으면 None

    def test_lina_wired(self):
        src = open(os.path.join(_B, "lina_bot", "lina_bot.py"), encoding="utf-8").read()
        self.assertIn("ls_market_flow.run", src)


if __name__ == "__main__":
    unittest.main()
