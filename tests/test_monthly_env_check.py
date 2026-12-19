"""test_monthly_env_check.py — 📅 월간 시장 환경 점검 스크립트(scripts/monthly_env_check.py) 임시 DB 테스트."""
import os
import sqlite3
import sys
import tempfile
import unittest

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_ROOT, "scripts"))

import monthly_env_check as M  # noqa: E402


def _make_sample_base(td: str):
    os.makedirs(os.path.join(td, "lina_bot"), exist_ok=True)
    os.makedirs(os.path.join(td, "intelligence"), exist_ok=True)

    # kr_theme_finance.db
    c = sqlite3.connect(os.path.join(td, "lina_bot", "kr_theme_finance.db"))
    c.execute("CREATE TABLE kr_stock_master (code TEXT, name TEXT, market TEXT)")
    c.execute("INSERT INTO kr_stock_master VALUES ('005930','삼성전자','KOSPI')")
    c.execute("CREATE TABLE kr_stock_daily_data (stock_name TEXT, date TEXT, open_price REAL, high_price REAL, low_price REAL, close_price REAL)")
    c.executemany("INSERT INTO kr_stock_daily_data VALUES (?,?,?,?,?,?)", [
        # 전월(11월): 차분한 장
        ("삼성전자", "2026-11-26", 100, 102, 99, 100),
        ("삼성전자", "2026-11-27", 103, 105, 102, 104),   # 갭+3% 양봉
        # 당월(12월): 변동성 급증 + 갭↑ 음봉
        ("삼성전자", "2026-12-01", 104, 105, 103, 104),
        ("삼성전자", "2026-12-02", 110, 114, 102, 105),   # 갭+5.8% 음봉 & 큰 변동폭
        ("삼성전자", "2026-12-03", 105, 112, 104, 108),
        ("삼성전자", "2026-12-04", 108, 109, 107, 108),
        ("삼성전자", "2026-12-07", 108, 110, 106, 109),
        ("삼성전자", "2026-12-08", 109, 111, 107, 110),
        ("삼성전자", "2026-12-09", 110, 112, 108, 111),
    ])
    c.commit(); c.close()

    # three_month_leader_log.db
    c = sqlite3.connect(os.path.join(td, "lina_bot", "three_month_leader_log.db"))
    c.execute("CREATE TABLE market_regime (date TEXT, breadth REAL, n INTEGER)")
    c.executemany("INSERT INTO market_regime VALUES (?,?,?)", [
        ("2026-12-02", 60.0, 100), ("2026-12-03", 40.0, 100), ("2026-12-04", 25.0, 100),
    ])
    c.execute("CREATE TABLE market_index (date TEXT, idx TEXT, chg REAL)")
    c.executemany("INSERT INTO market_index VALUES (?,?,?)", [
        ("2026-12-02", "KOSPI", 1.2), ("2026-12-03", "KOSPI", -1.5),
    ])
    c.commit(); c.close()

    # money_weather.db
    c = sqlite3.connect(os.path.join(td, "intelligence", "money_weather.db"))
    c.execute("CREATE TABLE board_daily (date TEXT, layer TEXT, state TEXT)")
    c.executemany("INSERT INTO board_daily VALUES (?,?,?)", [
        ("2026-12-02", "stock_total", "보통"),
        ("2026-12-03", "stock_total", "방어"),
    ])
    c.execute("CREATE TABLE sector_board (date TEXT, grp TEXT, leader TEXT)")
    c.executemany("INSERT INTO sector_board VALUES (?,?,?)", [
        ("2026-12-02", "반도체", "삼성전자"),
        ("2026-12-03", "반도체", "삼성전자"),
        ("2026-12-04", "반도체", "SK하이닉스"),
    ])
    c.commit(); c.close()

    # news_ledger.db
    c = sqlite3.connect(os.path.join(td, "intelligence", "news_ledger.db"))
    c.execute("CREATE TABLE manual_feature (date TEXT, name TEXT, code TEXT)")
    c.execute("INSERT INTO manual_feature VALUES ('2026-12-02','삼성전자','005930')")
    c.commit(); c.close()

    # mk_cards.db
    c = sqlite3.connect(os.path.join(td, "intelligence", "mk_cards.db"))
    c.execute("CREATE TABLE cards (date TEXT, stock TEXT, code TEXT, kind TEXT)")
    c.execute("INSERT INTO cards VALUES ('2026-12-02','삼성전자','005930','추천')")
    c.commit(); c.close()

    # kiwoom_flow.db
    c = sqlite3.connect(os.path.join(td, "intelligence", "kiwoom_flow.db"))
    c.execute("CREATE TABLE flow (date TEXT, code TEXT, frgn INTEGER, inst INTEGER)")
    c.executemany("INSERT INTO flow VALUES (?,?,?,?)", [
        ("2026-12-02", "005930", 100, -50), ("2026-12-03", "005930", 50, 20),
    ])
    c.commit(); c.close()

    # sbot_trade_history.db
    c = sqlite3.connect(os.path.join(td, "sbot_trade_history.db"))
    c.execute("""CREATE TABLE trades (
        code TEXT, stock_name TEXT, buy_price REAL, buy_time TEXT,
        sell_price REAL, sell_time TEXT, qty INTEGER, profit_rate REAL,
        sell_reason TEXT, hold_days INTEGER
    )""")
    c.executemany("INSERT INTO trades VALUES (?,?,?,?,?,?,?,?,?,?)", [
        ("005930", "삼성전자", 104, "2026-12-01 09:30", 108, "2026-12-03 10:00", 1, 3.85, "익절", None),
        ("005930", "삼성전자", 104, "2026-12-01 09:30", 92, "2026-12-03 10:00", 1, -11.5, "손절", 2),
        ("005930", "삼성전자", 104, "2026-12-01 09:30", 104, "2026-12-03 10:00", 1, 0.0, "리나로 이관", 2),
    ])
    c.commit(); c.close()


class TestMonthlyEnvCheck(unittest.TestCase):
    def test_collect_and_alert_and_markdown(self):
        with tempfile.TemporaryDirectory() as td:
            _make_sample_base(td)
            prev = M.collect_month(td, "2026-11")
            cur = M.collect_month(td, "2026-12")

            self.assertEqual(prev["speed"]["gap_bear_pct"], 0.0)
            self.assertEqual(cur["speed"]["gap_bear_pct"], 100.0)
            self.assertEqual(cur["sector"]["avg_tenure_days"], 1.5)
            self.assertEqual(cur["sector"]["switches"], 1)
            self.assertEqual(cur["regime"]["weather_hit_pct"], 100.0)
            self.assertEqual(cur["flow"]["frgn_pos_pct"], 100.0)
            self.assertEqual(cur["info"]["feature"]["n"], 1)
            self.assertEqual(cur["info"]["card"]["n"], 1)
            # 리나 이관 1건 제외 → 2건만 집계
            self.assertEqual(cur["sbot"]["n"], 2)
            self.assertEqual(cur["sbot"]["deep_loss_n"], 1)
            self.assertEqual(cur["sbot"]["avg_hold_days"], 2.0)

            alerts = M._check_alerts(cur, prev)
            self.assertTrue(any("음봉 마감 비율" in a for a in alerts))
            md = M.render_markdown(cur, prev)
            self.assertIn("급변 경보 후보 감지", md)
            self.assertIn("2026-12 vs 2026-11", md)


if __name__ == "__main__":
    unittest.main()
