"""★ 12-29 한국 지수 LS 보강 — 야후가 멈춘 날 채움·맨 앞 하루 등락은 기존 값 유지(임시 DB·가짜 LS)."""
import os
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "intelligence"))
import money_weather as M  # noqa: E402


class FakeLS:
    def tr(self, path, tr_cd, body, cont_key="", cont=False):
        up = body["t1514InBlock"]["upcode"]
        base = 5000 if up == "001" else 700
        return {"t1514OutBlock1": [{"date": "20261229", "jisu": str(base * 1.02)}, {"date": "20261228", "jisu": str(base * 1.0)},
                                   {"date": "20261224", "jisu": str(base * 1.01)}]}, ""


class T(unittest.TestCase):
    def test_fill(self):
        db = os.path.join(tempfile.mkdtemp(), "mw.db")
        c = sqlite3.connect(db)
        c.execute("CREATE TABLE global_daily (date TEXT, symbol TEXT, name TEXT, area TEXT, open REAL, high REAL, low REAL, close REAL, "
                  "chg REAL, provider TEXT, updated_at TEXT, PRIMARY KEY(date, symbol))")
        c.execute("INSERT INTO global_daily VALUES ('2026-12-24','^KS11','코스피','한국 주식',0,0,0,5050,0.44,'Yahoo','x')")
        c.commit(); c.close()
        self.assertEqual(M.fill_kr_from_ls(ls=FakeLS(), db=db), 6)
        c = sqlite3.connect(db)
        rows = dict(((d, s), (cl, ch, p)) for d, s, cl, ch, p in c.execute("SELECT date, symbol, close, chg, provider FROM global_daily"))
        self.assertAlmostEqual(rows[("2026-12-24", "^KS11")][1], 0.44)            # 맨 앞 하루 등락은 야후 값 유지
        self.assertEqual(rows[("2026-12-29", "^KS11")][2], "LS증권(t1514)")
        self.assertAlmostEqual(rows[("2026-12-29", "^KS11")][1], 2.0, places=3)
        self.assertIn(("2026-12-28", "^KQ11"), rows)


if __name__ == "__main__":
    unittest.main()
