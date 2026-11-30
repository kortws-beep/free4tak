"""12-01 세이브 알림 — D-Bus 출력 해석, 중복 하나로, 세이브 자체 리포트 분류, 역추적 저장(가짜 검색)."""
import datetime
import os
import sqlite3
import unittest

from _helpers import use_temp_cwd

_td = use_temp_cwd()
import save_alerts as A  # noqa: E402

DB = os.path.join(_td.name, "a.db")
MON = '''method call time=1 sender=:1.128 -> destination=org.freedesktop.Notifications serial=350 path=/org/freedesktop/Notifications; interface=org.freedesktop.Notifications; member=Notify
   string "Google Chrome"
   uint32 0
   string "file:///tmp/logo.png"
   string "SAVE PICK - 종합 뉴스"
   string "www.saveticker.com

(카더라) SK하이닉스, 미국 D램 공장 12월 착공 추진"
   array [
      string "default"
   ]'''.splitlines()


class Alerts(unittest.TestCase):
    def test_parse_and_save(self):
        got = A.parse_monitor(MON + MON)
        self.assertEqual(len(got), 2)
        self.assertEqual(got[0][1], "SAVE PICK - 종합 뉴스")
        now = datetime.datetime(2026, 12, 1, 21, 7)
        ids = [A.save_alert(*g, db=DB, now=now) for g in got]
        self.assertEqual(sum(1 for i in ids if i), 1)                       # 30초 안 같은 알림은 하나
        r = sqlite3.connect(DB).execute("SELECT headline, kind, rumor, traced FROM alerts").fetchone()
        self.assertEqual(r, ("(카더라) SK하이닉스, 미국 D램 공장 12월 착공 추진", "뉴스", 1, 0))
        self.assertIsNone(A.save_alert("Google Chrome", "메일", "새 메일", db=DB, now=now))   # 세이브 아님
        self.assertIsNotNone(A.save_alert("Google Chrome", "SAVE PICK - 종합 뉴스",
                                          "www.saveticker.com\n\nSAVE 장 전 리포트｜26년 12월 1일 (화)", db=DB, now=now))
        self.assertEqual(A._clean_query("(카더라) SK하이닉스, 미국 D램 공장 12월 착공 추진"), "SK하이닉스, 미국 D램 공장 12월 착공 추진")

    def test_trace(self):
        A.save_alert("Google Chrome", "SAVE PICK", "www.saveticker.com\n\n엔비디아 수출 규제 준수 프로그램", db=DB + "2")
        fake = (("google", lambda q: [{"outlet": "SBS", "title": "엔비디아 칩 추적 강화", "url": "u", "published": "p", "summary": ""}]),)
        self.assertEqual(A.trace_pending(db=DB + "2", search=fake), 1)
        c = sqlite3.connect(DB + "2")
        self.assertEqual(c.execute("SELECT outlet, title FROM sources").fetchall(), [("SBS", "엔비디아 칩 추적 강화")])
        self.assertEqual(c.execute("SELECT traced FROM alerts").fetchone()[0], 1)


if __name__ == "__main__":
    unittest.main()
