"""test_theme_dict.py — 🧭 테마 이름 사전 초안(scripts/theme_dict.py) 임시 DB 단위 테스트."""
import json
import os
import sqlite3
import sys
import tempfile
import unittest

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_ROOT, "scripts"))

import theme_dict as T  # noqa: E402


def _make_sample_base(td: str):
    intel = os.path.join(td, "intelligence")
    os.makedirs(intel, exist_ok=True)

    # sector_monitor.db
    c = sqlite3.connect(os.path.join(intel, "sector_monitor.db"))
    c.execute("CREATE TABLE stock_momentum (ts TEXT, code TEXT, theme_cd TEXT, theme_nm TEXT)")
    c.execute("CREATE TABLE sector_flow (ts TEXT, theme_cd TEXT, theme_nm TEXT, flu_rt REAL, rising_num INTEGER, total_num INTEGER, trde_amt REAL)")
    c.executemany("INSERT INTO stock_momentum VALUES (?,?,?,?)", [
        ("2026-12-20 10:00:00", "005930", "1", "반도체장비"),
        ("2026-12-20 10:00:00", "000660", "1", "반도체장비"),
        ("2026-12-20 10:00:00", "042700", "1", "반도체장비"),
        ("2026-12-20 10:00:00", "111111", "2", "단독테마"),
        ("2026-12-20 10:00:00", "222222", "2", "단독테마"),
    ])
    c.execute("INSERT INTO sector_flow VALUES ('2026-12-01 15:30','1','반도체장비',3.5,3,3,120.0)")
    c.commit()
    c.close()

    # sector_engine.db
    c = sqlite3.connect(os.path.join(intel, "sector_engine.db"))
    c.execute("CREATE TABLE infostock_theme (code TEXT, name TEXT, updated_at TEXT)")
    c.execute("CREATE TABLE infostock_member (theme_code TEXT, stk_cd TEXT, updated_at TEXT)")
    c.executemany("INSERT INTO infostock_theme VALUES (?,?,?)", [
        ("101", "반도체 장비", "2026-12-14"),
        ("102", "보안주(정보)", "2026-12-14"),
        ("103", "수소에너지(수소차/연료전지 등)", "2026-12-14"),
    ])
    c.executemany("INSERT INTO infostock_member VALUES (?,?,?)", [
        ("101", "005930", "2026-12-14"),
        ("101", "000660", "2026-12-14"),
        ("101", "099999", "2026-12-14"),
        ("102", "356680", "2026-12-14"),
        ("103", "336260", "2026-12-14"),
    ])
    c.commit()
    c.close()

    # kr_heatmap_groups.json
    with open(os.path.join(intel, "kr_heatmap_groups.json"), "w", encoding="utf-8") as f:
        json.dump({"groups": {"반도체": [["005930", "삼성전자"], ["000660", "SK하이닉스"]]}}, f, ensure_ascii=False)

    # news_ledger.db
    c = sqlite3.connect(os.path.join(intel, "news_ledger.db"))
    c.execute("CREATE TABLE theme_issue (date TEXT, session TEXT, theme TEXT, direction TEXT, head TEXT)")
    c.execute("CREATE TABLE manual_feature (date TEXT, code TEXT)")
    c.execute("INSERT INTO manual_feature VALUES ('2026-12-01','005930')")
    c.executemany("INSERT INTO theme_issue VALUES (?,?,?,?,?)", [
        ("2026-12-01", "오전장", "반도체 장비/ 수소에너지(수소차/연료전지 등)", "상승", "테스트 상승"),
        ("2026-12-02", "오후장", "보안주/ 알수없는테마", "하락", "보안 하락"),
    ])
    c.commit()
    c.close()


class TestThemeDict(unittest.TestCase):
    def test_build_and_issue_matching(self):
        with tempfile.TemporaryDirectory() as td:
            _make_sample_base(td)
            d = T.build_dictionary(td, days=30)
            self.assertEqual(d["meta"]["info_same"], 1)
            self.assertEqual(d["meta"]["info_none"], 1)
            self.assertEqual(d["meta"]["group_same"], 1)

            ir = T.analyze_theme_issues(td, d["infostock_names"], d["info_to_canon"], month="2026-12")
            self.assertEqual(ir["issues_n"], 2)
            self.assertEqual(ir["total_frags"], 4)
            self.assertEqual(ir["matched_frags"], 3)
            self.assertEqual(ir["unmatched"], [{"frag": "알수없는테마", "count": 1}])

            md = T.render_markdown(d, ir, digest=T.daily_theme_digest(td, day="2026-12-01", d=d))
            self.assertIn("테마 이름 사전 초안", md)
            self.assertIn("반도체 장비", md)
            self.assertIn("알수없는테마", md)
            self.assertIn("하루 테마 한 줄 요약", md)

    def test_prefers_kiwoom_theme_member_when_present(self):
        with tempfile.TemporaryDirectory() as td:
            _make_sample_base(td)
            c = sqlite3.connect(os.path.join(td, "intelligence", "sector_engine.db"))
            c.execute("CREATE TABLE kiwoom_theme_member (theme_cd TEXT, theme_nm TEXT, code TEXT, name TEXT, updated_at TEXT)")
            c.executemany("INSERT INTO kiwoom_theme_member VALUES (?,?,?,?,?)", [
                ("1", "반도체장비", "005930", "삼성전자", "2026-12-22T00:33:00"),
                ("1", "반도체장비", "000660", "SK하이닉스", "2026-12-22T00:33:00"),
                ("1", "반도체장비", "099999", "추가종목", "2026-12-22T00:33:00"),
            ])
            c.commit()
            c.close()
            d = T.build_dictionary(td, days=30)
            self.assertIn("kiwoom_theme_member", d["meta"]["cutoff"])
            self.assertEqual(d["meta"]["kiwoom_n"], 1)
            self.assertEqual(d["meta"]["info_same"], 1)


if __name__ == "__main__":
    unittest.main()
