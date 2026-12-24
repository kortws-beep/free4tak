"""★ 12-25 2차 ⑤-가 테마 장부 v1(intelligence/theme_daily.py) — 일봉으로 키움 테마 전부 한 줄, 강·약 저장, 대장주·특징주·이유. 임시 폴더."""
import json
import os
import sqlite3
import sys
import tempfile
import unittest

_B = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_B, "intelligence"))
sys.path.insert(0, os.path.join(_B, "scripts"))
import theme_daily as T  # noqa: E402

DAY, PREV = "2026-12-24", "2026-12-23"


class Ledger(unittest.TestCase):
    def setUp(self):
        self.base = tempfile.mkdtemp()
        for d in ("intelligence", "lina_bot"):
            os.makedirs(os.path.join(self.base, d))
        c = sqlite3.connect(os.path.join(self.base, "intelligence", "sector_engine.db"))
        c.execute("CREATE TABLE kiwoom_theme_member (theme_nm TEXT, code TEXT, updated_at TEXT)")
        for th, codes in (("반도체장비", "000001 000002 000006"), ("바이오", "000003 000004"), ("혼자", "000005")):
            for cd in codes.split():
                c.execute("INSERT INTO kiwoom_theme_member VALUES (?,?,'t')", (th, cd))
        c.commit(); c.close()
        c = sqlite3.connect(os.path.join(self.base, "lina_bot", "kr_theme_finance.db"))
        c.execute("CREATE TABLE kr_stock_master (code TEXT, name TEXT, market TEXT)")
        c.execute("CREATE TABLE kr_stock_daily_data (date TEXT, stock_name TEXT, close_price REAL, trade_value REAL)")
        for cd, nm, p0, p1 in (("000001", "가", 100, 110), ("000002", "나", 100, 102), ("000006", "분할", 500, 100),
                               ("000003", "다", 100, 95), ("000004", "라", 100, 97), ("000005", "마", 100, 130)):
            c.execute("INSERT INTO kr_stock_master VALUES (?,?,'KOSDAQ')", (cd, nm))
            c.execute("INSERT INTO kr_stock_daily_data VALUES (?,?,?,1e9)", (PREV, nm, p0))
            c.execute("INSERT INTO kr_stock_daily_data VALUES (?,?,?,1e9)", (DAY, nm, p1))
        c.commit(); c.close()
        c = sqlite3.connect(os.path.join(self.base, "intelligence", "news_ledger.db"))
        c.execute("CREATE TABLE manual_feature (date TEXT, code TEXT)")
        c.execute("CREATE TABLE theme_issue (date TEXT, session TEXT, theme TEXT, direction TEXT, head TEXT)")
        c.execute("INSERT INTO manual_feature VALUES (?, '000001')", (DAY,))
        c.commit(); c.close()
        with open(os.path.join(self.base, "intelligence", "kr_heatmap_groups.json"), "w") as f:
            json.dump({"groups": {}}, f)
        self.db = os.path.join(self.base, "led.db")

    def test_rows(self):
        r = T.ledger(DAY, self.base)
        self.assertEqual([x["kiwoom"] for x in r], ["반도체장비", "바이오"])         # 1종목 테마(혼자)는 뺌
        a = r[0]
        self.assertEqual((a["flu_rt"], a["rising"], a["leader"], a["feat_cnt"], a["amt_b"]), (6.0, "2/2", "가", 1, 20))
        self.assertEqual(r[1]["flu_rt"], -4.0)                                         # 분할(-80%)은 평균에서 빠짐(아라 #34②)

    def test_save_sides_and_overwrite(self):
        self.assertEqual(T.save(DAY, self.base, self.db), 2)
        self.assertEqual(T.save(DAY, self.base, self.db), 2)                           # 같은 날 덮어씀
        c = sqlite3.connect(self.db)
        rows = c.execute("SELECT side, rank, kiwoom FROM theme_daily ORDER BY side, rank").fetchall()
        self.assertEqual(rows, [("강", 1, "반도체장비"), ("강", 2, "바이오")])          # 15개 안이면 다 '강'
        self.assertEqual(T.save("2026-12-25", self.base, self.db), 0)                  # 일봉 없는 날(휴장) 0

    def test_dedupe(self):
        rows = [{"canon": "A"}, {"canon": "A"}, {"canon": "B"}]
        self.assertEqual(len(T._dedupe(rows)), 2)


if __name__ == "__main__":
    unittest.main()
