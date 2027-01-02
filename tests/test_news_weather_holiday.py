"""★ 2027-01-02 날씨판 뉴스 층 — 세이브 속보 재료 · 휴일 흐름 이어 읽기 · 휴일 저녁(3차) 창 · 키키 휴장일 판정. 진짜 DB·AI 안 씀."""
import datetime
import os
import sqlite3
import sys
import tempfile
import unittest
from unittest import mock

_B = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_B, "intelligence"))
import news_weather as N  # noqa: E402


class T(unittest.TestCase):
    def setUp(self):
        d = tempfile.mkdtemp()
        self.sdb, self.mdb = os.path.join(d, "s.db"), os.path.join(d, "m.db")
        c = sqlite3.connect(self.sdb)
        c.execute("CREATE TABLE alerts (id INTEGER PRIMARY KEY, ts TEXT, app TEXT, summary TEXT, body TEXT, headline TEXT, kind TEXT, "
                  "rumor INTEGER, traced INTEGER, trace_note TEXT, tries INTEGER, last_try TEXT)")
        c.executemany("INSERT INTO alerts (ts, headline, kind) VALUES (?,?,?)", [
            ("2027-01-02T09:50:00", "미군, 대규모 작전 돌입", "뉴스"),
            ("2027-01-02T09:50:20", "미군, 대규모 작전 돌입", "뉴스"),           # 같은 제목 두 번 → 하나
            ("2027-01-02T10:13:00", "(카더라) 정보당국 포착", "뉴스"),
            ("2027-01-01T08:25:00", "SAVE 마감 리포트", "세이브 자체"),           # 리포트 알림은 뺌
            ("2027-01-05T09:00:00", "창 밖", "뉴스")])
        c.commit()
        c.close()
        m = sqlite3.connect(self.mdb)
        m.execute("CREATE TABLE news_board (date TEXT, phase INTEGER, win TEXT, score INTEGER, summary TEXT, detail TEXT, n INTEGER, "
                  "sources TEXT, model TEXT, created_at TEXT, PRIMARY KEY(date, phase))")
        m.executemany("INSERT INTO news_board (date, phase, score, summary) VALUES (?,?,?,?)", [
            ("2026-12-30", 1, 0, "장 날(빼야 함)"), ("2026-12-31", 1, -1, "휴장 아침"), ("2027-01-02", 3, -2, "이란 공격 재개"),
            ("2027-01-04", 1, -2, "오늘(빼야 함)")])
        m.commit()
        m.close()

    def test_save_news(self):
        s, e = datetime.datetime(2026, 12, 30, 12), datetime.datetime(2027, 1, 4, 7)
        x = N.save_news(s, e, db=self.sdb)
        self.assertEqual([t for _ts, t, _d, _s in x], ["미군, 대규모 작전 돌입", "(카더라) 정보당국 포착"])
        self.assertEqual(x[0][0], "01-02 09:50")
        self.assertEqual(x[0][3], "세이브 속보")
        self.assertEqual(N.save_news(s, e, db="/없는/경로.db"), [])

    def test_holiday_flow(self):
        with mock.patch("saveticker_files.last_kr_day", return_value=datetime.date(2026, 12, 30)):
            f = N.holiday_flow(datetime.date(2027, 1, 4), db=self.mdb)
        self.assertIn("12-31 아침 -1: 휴장 아침", f)
        self.assertIn("01-02 저녁 -2: 이란 공격 재개", f)
        self.assertNotIn("장 날", f)
        self.assertNotIn("오늘(빼야 함)", f)
        with mock.patch("saveticker_files.last_kr_day", return_value=datetime.date(2027, 1, 4)):
            self.assertEqual(N.holiday_flow(datetime.date(2027, 1, 5), db=self.mdb), "")     # 평소엔 없음

    def test_window3(self):
        s, e = N.window(3, datetime.datetime(2027, 1, 2, 20, 0, 30))
        self.assertEqual((s, e), (datetime.datetime(2027, 1, 2, 7), datetime.datetime(2027, 1, 2, 20, 0)))

    def test_kiki_wired(self):
        src = open(os.path.join(_B, "interface", "kiki.py"), encoding="utf-8").read()
        self.assertIn("news_weather.run, 3", src)
        self.assertIn("_kr_closed(now.date())", src)
        self.assertIn("today_score(today, 3)", src)          # 재시작해도 하루 한 번
        nw = open(os.path.join(_B, "intelligence", "news_weather.py"), encoding="utf-8").read()
        self.assertIn("save_news(start, end)", nw)
        self.assertIn("holiday_flow(now.date())", nw)


if __name__ == "__main__":
    unittest.main()
