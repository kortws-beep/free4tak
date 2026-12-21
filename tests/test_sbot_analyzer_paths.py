"""★ 12-16 아라 안건 12 — sbot 분석기 거래 DB 경로(빈 data/ 파일 아님)·3일 뉴스 감성 날짜 형식(YYYYMMDD)."""
import os
import re
import sqlite3
import unittest

_B = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = open(os.path.join(_B, "core", "sbot_analyzer.py"), encoding="utf-8").read()


class T(unittest.TestCase):
    def test_trade_db_path(self):
        self.assertNotIn('"data",          "sbot_trade_history.db"', SRC)
        self.assertIn('SBOT_TRADE_DB   = os.path.join(_BASE, "sbot_trade_history.db")', SRC)

    def test_three_day_window_format(self):
        self.assertIn("strftime('%Y%m%d', 'now', 'localtime', '-3 days')", SRC)
        c = sqlite3.connect(":memory:")
        c.execute("CREATE TABLE n (date TEXT)")
        c.executemany("INSERT INTO n VALUES (?)", [("20260528",), ("20991231",)])
        q = re.search(r"WHERE date >= (strftime\([^)]*\))", SRC).group(1)
        self.assertEqual(c.execute(f"SELECT COUNT(*) FROM n WHERE date >= {q}").fetchone()[0], 1)   # 옛날 줄은 빠짐



class Item12And7(unittest.TestCase):                  # ★ 12-21 안건 12 + 7 (대장 12-19 OK) — 글만 봄(무거운 import 없이)
    def test_settings(self):
        self.assertIn('MAX_TOKENS = 2000', SRC)                               # 5.5 생각 토큰 — 300이면 다 잘림
        self.assertEqual(SRC.count("max_tokens=MAX_TOKENS"), 2)
        self.assertIn('SCORE_SHIFT = 12', SRC)
        self.assertIn('"claude-haiku-5-5"', SRC)
        self.assertNotIn("from consensus import", SRC)                        # 컨센서스 가점 제거
        self.assertNotIn('"- 신규 추천(new) 종목: +7점', SRC)                # new +7은 코드 한 곳(apply_new_bonus)
        self.assertIn('"0900" <= now_t <= "2000"', SRC)                       # 15:30~18:00 캐시 공백 없음


if __name__ == "__main__":
    unittest.main()
