"""12-12 뉴스 장부(한투 뉴스 제목·날씨판 뉴스 보관) + 날씨판 뉴스 층 잘림·월요일 창·시각순 정렬."""
import datetime
import sqlite3
import unittest

from _helpers import use_temp_cwd

_tmp = use_temp_cwd()
import news_ledger as L  # noqa: E402
import news_weather as W  # noqa: E402


def item(srno, dt, tm, title="t", code="005930", name="삼성전자"):
    return {"cntt_usiq_srno": srno, "data_dt": dt, "data_tm": tm, "dorg": "인포스탁", "news_ofer_entp_code": "7",
            "news_lrdv_code": "", "hts_pbnt_titl_cntt": title, "iscd1": code, "kor_isnm1": name}


class FakeKis:
    """최신순으로 (dt, tm) 이하 40건씩 주는 가짜 한투."""
    def __init__(self, rows):
        self.rows = sorted(rows, key=lambda o: (o["data_dt"], o["data_tm"], o["cntt_usiq_srno"]), reverse=True)
        self.calls = 0

    def __call__(self, dt, tm):
        self.calls += 1
        return [o for o in self.rows if (o["data_dt"], o["data_tm"]) <= (dt, tm)][:40]


class KisNews(unittest.TestCase):
    def test_paging_and_stop_at_seen(self):
        rows = [item(f"s{i:04d}", "20261211" if i >= 50 else "20261210", f"{10 + i // 10:02d}{i % 60:02d}00") for i in range(100)]
        fake = FakeKis(rows)
        now = datetime.datetime(2026, 12, 12, 0, 30)
        self.assertEqual(L.collect_kis(fetch=fake, now=now, db="k.db"), 100)      # 날짜 넘어가며 끝까지
        c = sqlite3.connect("k.db")
        self.assertEqual(c.execute("SELECT codes, names FROM kis_news WHERE srno='s0001'").fetchone(), ("005930", "삼성전자"))
        rows.append(item("s9999", "20261212", "002000", "새 기사"))
        fake2 = FakeKis(rows)
        self.assertEqual(L.collect_kis(fetch=fake2, now=now, db="k.db"), 1)       # 새 것만, 이미 받은 것 만나면 멈춤
        self.assertEqual(fake2.calls, 1)
        self.assertEqual(L.stock_history("005930", 3, db="k.db")[0][3], "새 기사")

    def test_empty(self):
        self.assertEqual(L.collect_kis(fetch=lambda dt, tm: [], db="e.db"), 0)


class WeatherNews(unittest.TestCase):
    def test_save_weather_items(self):
        items = [("12-11 06:00", "a", "", "네이버뉴스(증시)"), ("12-11 06:01", "b", "", "[특징주](feature_news)")]
        self.assertEqual(L.save_weather_items("2026-12-11", 1, items, 1, db="w.db"), 2)
        self.assertEqual(L.save_weather_items("2026-12-11", 1, items, 1, db="w.db"), 0)      # 08:55 다시 돌아도 중복 없음
        self.assertEqual(sqlite3.connect("w.db").execute("SELECT title, used FROM weather_news ORDER BY ts").fetchall(),
                         [("a", 1), ("b", 0)])

    def test_monday_window_starts_friday(self):
        s, e = W.window(1, datetime.datetime(2026, 12, 14, 7, 10))          # 월요일
        self.assertEqual((s, e), (datetime.datetime(2026, 12, 11, 12, 0), datetime.datetime(2026, 12, 14, 7, 0)))
        s, _ = W.window(1, datetime.datetime(2026, 12, 15, 7, 10))          # 화요일은 그대로 전날
        self.assertEqual(s, datetime.datetime(2026, 12, 14, 12, 0))

    def test_sort_mixes_sources_and_year_wrap(self):
        start = datetime.datetime(2026, 12, 31, 12, 0)
        items = [("01-01 06:00", "새해", "", "네이버뉴스(증시)"), ("12-31 13:00", "특징", "", "[특징주](feature_news)"),
                 ("12-31 12:30", "증시", "", "네이버뉴스(증시)")]
        self.assertEqual([t for _, t, _, _ in W.sort_items(items, start)], ["증시", "특징", "새해"])

    def test_cap_large_enough(self):
        self.assertGreaterEqual(W.MAX_ITEMS, 700)          # 하루 600~670건이 다 들어가게


class StockNewsScreen(unittest.TestCase):          # ★ 12-13 대시보드 '📰 종목' — 종목 찾기·이력·키워드
    def setUp(self):
        import os
        import tempfile
        d = tempfile.mkdtemp()
        self.m, self.s = os.path.join(d, "m.db"), os.path.join(d, "s.db")
        m = sqlite3.connect(self.m)
        m.execute("CREATE TABLE kr_stock_master (code TEXT, name TEXT, market TEXT, updated_at TEXT)")
        m.executemany("INSERT INTO kr_stock_master VALUES (?,?,'','')", [("003160", "디아이"), ("092200", "디아이씨"), ("000150", "두산")])
        m.commit(); m.close()
        self.old = L.MASTER_DB
        L.MASTER_DB = self.m
        c = L._db(self.s)
        c.execute("INSERT INTO kis_news VALUES ('n1','20261213','101500','매일경제','7','','두산, 이번엔 유리기판','000150','두산','x')")
        c.execute("INSERT INTO manual_feature VALUES (1,'2021-01-15','정규장','디아이','003160',100,10.08,'삼성전자 검사장비 공급계약',NULL,'대장 수기')")
        c.execute("INSERT INTO manual_feature VALUES (2,'2025-02-17','정규장','켐트로닉스',NULL,50,5.0,'유리기판 시제품 납품',NULL,'대장 수기')")
        c.commit(); c.close()

    def tearDown(self):
        L.MASTER_DB = self.old

    def test_resolve(self):
        self.assertEqual(L.resolve("디아이")[0], ("003160", "디아이"))          # 정확한 이름 먼저
        self.assertEqual(L.resolve("3160")[0][0], "003160")
        self.assertEqual(L.resolve(""), [])

    def test_history_and_keyword(self):
        h = L.history("003160", "디아이", db=self.s)
        self.assertEqual((h[0]["src"], h[0]["pct"]), ("대장 수기", 10.08))
        k = L.keyword("유리기판", db=self.s)
        self.assertEqual([x["kind"] for x in k], ["news", "manual"])           # 최신 먼저
        self.assertEqual(k[1]["stocks"][0][1], "켐트로닉스")
        self.assertEqual(k[0]["stocks"], [["000150", "두산"]])                    # 뉴스는 종목별 [코드, 이름]
        self.assertEqual(L.keyword("유", db=self.s), [])                       # 2글자 미만은 안 찾음

    def test_old_name_and_no_truncation(self):         # ★ 12-13 아라: 옛 사명 · 인기 종목에서 수기가 밀려 잘리지 않게
        m = sqlite3.connect(self.m)
        m.execute("INSERT INTO kr_stock_master VALUES ('034020','두산에너빌리티','','')"); m.commit(); m.close()
        c = L._db(self.s)
        c.execute("INSERT INTO manual_feature VALUES (3,'2020-08-01','정규장','두산중공업',NULL,1,7.0,'원전 수주',NULL,'대장 수기')")
        c.execute("INSERT INTO manual_theme VALUES (3,'원전','','x')")
        c.executemany("INSERT INTO kis_news VALUES (?,?,?,?,?,?,?,?,?,?)",
                      [(f"m{i}", "20261212", f"{i:06d}", "연합뉴스", "6", "", f"기사{i}", "034020", "두산에너빌리티", "x") for i in range(30)])
        c.commit(); c.close()
        self.assertEqual(L.resolve("두산중공업")[0], ("034020", "두산에너빌리티"))
        h = L.history("034020", "두산에너빌리티", news_limit=10, db=self.s)
        self.assertEqual(sum(1 for x in h if x["kind"] == "news"), 10)
        old = [x for x in h if x["kind"] == "manual"]
        self.assertEqual((len(old), old[0]["themes"], old[0]["src"]), (1, ["원전"], "대장 수기(두산중공업)"))


if __name__ == "__main__":
    unittest.main()
