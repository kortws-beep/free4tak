"""test_candidate_pool_cards.py — 안건 2: 유튜브 화면 카드 전환(3회↑·교차·상장필터·성과제외·폴백) 임시 DB 테스트."""
import os
import sqlite3
import sys
import tempfile
import unittest

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_ROOT, "core"))

import candidate_pool as CP  # noqa: E402


def _make_theme_db(path: str):
    c = sqlite3.connect(path)
    c.execute("CREATE TABLE kr_stock_master (code TEXT, name TEXT, market TEXT)")
    c.executemany("INSERT INTO kr_stock_master VALUES (?,?,?)", [
        ("005930", "삼성전자", "KOSPI"),
        ("000660", "SK하이닉스", "KOSPI"),
        ("035420", "NAVER", "KOSPI"),
        ("058470", "리노공업", "KOSDAQ"),
        ("084370", "유진테크", "KOSDAQ"),
        ("456160", "지투지바이오", "KOSDAQ"),
    ])
    c.execute("CREATE TABLE kr_stock_daily_data (date TEXT, stock_name TEXT, close_price REAL)")
    c.executemany("INSERT INTO kr_stock_daily_data VALUES (?,?,?)", [
        ("2026-12-10", "삼성전자", 100000), ("2026-12-18", "삼성전자", 105000),   # +5% 통과
        ("2026-12-10", "SK하이닉스", 200000), ("2026-12-18", "SK하이닉스", 210000),
        ("2026-12-10", "리노공업", 50000), ("2026-12-18", "리노공업", 60000),     # +20% → 15%↑ 제외
        ("2026-12-10", "유진테크", 70000), ("2026-12-18", "유진테크", 73000),
    ])
    c.commit()
    c.close()


def _make_cards_db(path: str):
    c = sqlite3.connect(path)
    c.execute("""CREATE TABLE cards (
        date TEXT, channel TEXT, stock TEXT, code TEXT, kind TEXT,
        buy INTEGER, target INTEGER, stop INTEGER, expert TEXT,
        first_seen TEXT, last_seen TEXT, frames INTEGER, raw TEXT, created_at TEXT
    )""")
    rows = [
        # 삼성전자: 매경 3회 추천 → 통과
        ("2026-12-10", "매경", "삼성전자", "005930", "추천"),
        ("2026-12-12", "매경", "삼성전자", "005930", "추천"),
        ("2026-12-15", "매경", "삼성전자", "005930", "추천"),
        # SK하이닉스: 매경 1 + MTN 1 = 2회지만 두 방송 교차 → 통과
        ("2026-12-10", "매경", "SK하이닉스", "000660", "추천"),
        ("2026-12-14", "MTN", "SK하이닉스", "000660", "추천"),
        # NAVER: 매경 2회만 (3회 미만·교차 아님) → 제외
        ("2026-12-11", "매경", "NAVER", "035420", "추천"),
        ("2026-12-13", "매경", "NAVER", "035420", "추천"),
        # 지투지바이오: 추천 1 + 성과 3 (성과 자랑은 제외) → 1회뿐이라 제외
        ("2026-12-11", "매경", "지투지바이오", "456160", "추천"),
        ("2026-12-12", "매경", "지투지바이오", "456160", "성과"),
        ("2026-12-13", "매경", "지투지바이오", "456160", "성과"),
        ("2026-12-14", "매경", "지투지바이오", "456160", "성과"),
        # 미래에셋자산운용(비상장): 4회 추천이어도 마스터 없음 → 제외
        ("2026-12-10", "매경", "미래에셋자산운용", "", "추천"),
        ("2026-12-11", "MTN", "미래에셋자산운용", "", "추천"),
        ("2026-12-12", "매경", "미래에셋자산운용", "", "추천"),
        ("2026-12-13", "MTN", "미래에셋자산운용", "", "추천"),
        # 리노공업: 3회 추천이지만 +20% 급등 → 15% 필터로 제외
        ("2026-12-10", "매경", "리노공업", "058470", "추천"),
        ("2026-12-11", "매경", "리노공업", "058470", "추천"),
        ("2026-12-12", "매경", "리노공업", "058470", "추천"),
        # 유진테크(084370): 괄호 코드 붙은 3회 → 정규화 후 통과
        ("2026-12-10", "매경", "유진테크(084370)", "084370", "추천"),
        ("2026-12-12", "매경", "유진테크", "084370", "추천"),
        ("2026-12-15", "매경", "유진테크", "084370", "추천"),
    ]
    for dt, ch, st, cd, kd in rows:
        c.execute("INSERT INTO cards VALUES (?,?,?,?,?,0,0,0,'','','',1,'','')", (dt, ch, st, cd, kd))
    c.commit()
    c.close()


def _make_youtube_db(path: str):
    c = sqlite3.connect(path)
    c.execute("CREATE TABLE youtube_picks (stock_name TEXT, pick_date TEXT, channel TEXT, expert TEXT)")
    import datetime as _d                          # ★ 12-31 날짜를 오늘 기준으로(고정 12-10·12-15는 12-31에 기간 밖으로 밀려 실패)
    t = _d.date.today()
    c.executemany("INSERT INTO youtube_picks VALUES (?,?,?,?)", [
        ("삼성전자", (t - _d.timedelta(days=5)).isoformat(), "매경", "전문가A"),
        ("삼성전자", (t - _d.timedelta(days=2)).isoformat(), "MTN", "전문가B"),
    ])
    c.commit()
    c.close()


class TestCandidatePoolCards(unittest.TestCase):
    def test_cards_filter_rules(self):
        with tempfile.TemporaryDirectory() as td:
            tdb = os.path.join(td, "theme.db")
            cdb = os.path.join(td, "mk_cards.db")
            ydb = os.path.join(td, "yt.db")
            _make_theme_db(tdb)
            _make_cards_db(cdb)
            _make_youtube_db(ydb)

            names = CP.get_youtube_watchlist_names(cards_db=cdb, youtube_db=ydb, theme_db=tdb, use_cache=False)
            self.assertEqual(names, {"삼성전자", "SK하이닉스", "유진테크"})
            self.assertEqual(CP.get_youtube_source_tag(), "카드")

    def test_fallback_when_cards_db_missing_or_empty(self):
        with tempfile.TemporaryDirectory() as td:
            tdb = os.path.join(td, "theme.db")
            ydb = os.path.join(td, "yt.db")
            missing = os.path.join(td, "no_cards.db")
            _make_theme_db(tdb)
            _make_youtube_db(ydb)
            import datetime as _d                      # ★ 12-31 받아쓰기 첫 추천일(오늘-5일) 종가도 오늘 기준으로 넣음
            t = _d.date.today()
            cc = sqlite3.connect(tdb)
            cc.executemany("INSERT INTO kr_stock_daily_data VALUES (?,?,?)",
                           [((t - _d.timedelta(days=5)).isoformat(), "삼성전자", 100000),
                            (t.isoformat(), "삼성전자", 105000)])
            cc.commit(); cc.close()

            names = CP.get_youtube_watchlist_names(cards_db=missing, youtube_db=ydb, theme_db=tdb, use_cache=False)
            self.assertEqual(names, {"삼성전자"})
            self.assertEqual(CP.get_youtube_source_tag(), "받아쓰기")


if __name__ == "__main__":
    unittest.main()
