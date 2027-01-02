"""★ 2027-01-02 섹터 테마 키움 ↔ LS 대조(ls_theme_cmp) — 포함률 짝표 · 10분마다 상위 겹침 · 자료 없으면 빈 값. 진짜 DB 안 씀."""
import os
import sqlite3
import sys
import tempfile
import unittest

_B = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_B, "intelligence"))
import ls_theme_cmp as C  # noqa: E402

DAY = "2027-01-04"


class Cmp(unittest.TestCase):
    def setUp(self):
        d = tempfile.mkdtemp()
        self.ls, self.kw = os.path.join(d, "ls.db"), os.path.join(d, "kw.db")
        k = sqlite3.connect(self.kw)
        k.execute("CREATE TABLE stock_momentum (ts TEXT, code TEXT, theme_cd TEXT, theme_nm TEXT)")
        k.execute("CREATE TABLE sector_flow (ts TEXT, theme_nm TEXT, flu_rt REAL)")
        for nm, codes in (("방산", "000001 000002 000003 000004"), ("원전", "000010 000011 000012"), ("밈", "000099")):
            for cd in codes.split():
                k.execute("INSERT INTO stock_momentum VALUES (?,?,?,?)", (f"{DAY} 10:00:00", cd, "", nm))
        for ts in (f"{DAY} 10:00", f"{DAY} 10:10", f"{DAY} 10:05"):
            k.executemany("INSERT INTO sector_flow VALUES (?,?,?)", [(ts, "방산", 5), (ts, "원전", 3), (ts, "밈", 1)])
        k.commit(); k.close()
        c = C._conn(self.ls)
        c.executemany("INSERT INTO ls_members VALUES (?,?,?,'')", [("L1", "방위산업", s) for s in ("000001", "000002", "000003", "000009")]
                      + [("L2", "원자력발전", s) for s in ("000010", "000011", "000012")] + [("L3", "기타", "000099")])
        c.commit(); c.close()

    def test_map(self):
        r = C.build_map(self.ls, self.kw, since="2027-01-01")
        self.assertEqual(r["mapped"], 2)                              # 밈(1종목)은 3종목↑ 겹침 못 채워 짝 없음
        c = sqlite3.connect(self.ls)
        self.assertEqual(dict(c.execute("SELECT kw_name, ls_code FROM theme_map")), {"방산": "L1", "원전": "L2"})
        c.close()

    def test_no_ls_flow_yet(self):
        self.assertEqual(C.compare(DAY, self.ls, self.kw), {})       # 1-4 전엔 LS 테마 흐름 표가 없음

    def test_compare(self):
        C.build_map(self.ls, self.kw, since="2027-01-01")
        c = sqlite3.connect(self.ls)
        c.execute("CREATE TABLE theme_flow (ts TEXT, tmcode TEXT, tmname TEXT, avgdiff REAL, uprate REAL, upcnt INT, totcnt INT, diff_vol REAL, chgdiff REAL)")
        for ts in (f"{DAY} 10:00", f"{DAY} 10:10", f"{DAY} 10:05"):
            c.executemany("INSERT INTO theme_flow (ts, tmcode, avgdiff) VALUES (?,?,?)", [(ts, "L2", 6), (ts, "L1", 4), (ts, "L3", 2)])
        c.commit(); c.close()
        r = C.compare(DAY, self.ls, self.kw, top=3)
        self.assertEqual(r["slots"], 2)                               # 10분 칸만(10:05 뺌)
        self.assertEqual(r["kw_top1_in_ls5"], 100.0)                  # 키움 1위 방산이 LS 상위 안
        self.assertAlmostEqual(r["top3_overlap"], 66.7, places=1)     # 방산·원전 겹침(밈은 짝 없음)

    def test_lina_wired(self):
        src = open(os.path.join(_B, "lina_bot", "lina_bot.py"), encoding="utf-8").read()
        self.assertIn("ls_theme_cmp.compare, today", src)


if __name__ == "__main__":
    unittest.main()
