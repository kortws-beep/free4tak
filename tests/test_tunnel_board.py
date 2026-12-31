"""★ 12-31 대항전 '🚇 매수 터널' 탭(tunnel_board) — 실제·👻 그림자 판정, 판정별·관문별 그 뒤 성적. 진짜 DB 안 씀(임시 폴더)."""
import datetime
import os
import sqlite3
import sys
import tempfile
import unittest

_B = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_B, "interface"))
sys.path.insert(0, os.path.join(_B, "core"))
import tunnel_board as TB  # noqa: E402

TODAY = datetime.date(2027, 1, 6)


def make_db(path):
    c = sqlite3.connect(path)
    c.execute("CREATE TABLE tunnel_log (ts TEXT, day TEXT, bot TEXT, engine TEXT, code TEXT, name TEXT, price REAL, action TEXT, why TEXT, "
              "factors TEXT, amount INT, mode TEXT, bought_qty INT, bought_price REAL)")
    c.execute("CREATE TABLE follow (day TEXT, bot TEXT, code TEXT, action TEXT, price REAL, close0 REAL, d1 REAL, d5 REAL, d10 REAL)")
    L = [("2027-01-04 10:05:00", "2027-01-04", "daybot", "swing", "000010", "배", 10000, "wait", "잔량비 0.50 < 1", "{}", 0, "on", None),
         ("2027-01-04 10:40:00", "2027-01-04", "daybot", "swing", "000010", "배", 10100, "buy", "", "{}", 0, "on", 10),
         ("2027-01-04 10:10:00", "2027-01-04", "sbot_shadow", "momentum", "000020", "밥", 5000, "skip", "과열 전일 대비 +7.1%",
          '{"shadow_slot": "일반 칸 6/6"}', 0, "shadow", None),
         ("2027-01-04 10:12:00", "2027-01-04", "sbot_shadow", "momentum", "000030", "국", 8000, "buy", "", '{"shadow_slot": "일반 칸 6/6"}',
          0, "shadow", None),
         ("2027-01-05 11:00:00", "2027-01-05", "sbot_shadow", "sub", "000040", "떡", 3000, "skip", "과열 전일 대비 +5.4%", "{}", 0, "shadow", None),
         ("2026-12-20 10:00:00", "2026-12-20", "daybot", "swing", "000099", "옛", 1000, "buy", "", "{}", 0, "on", 1)]   # 터널 시작 전 — 빠져야
    c.executemany("INSERT INTO tunnel_log VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,NULL)", L)
    c.executemany("INSERT INTO follow VALUES (?,?,?,?,?,?,?,?,?)",
                  [("2027-01-04", "daybot", "000010", "buy", 10100, 1.0, 2.0, 4.0, None),
                   ("2027-01-04", "sbot_shadow", "000020", "skip", 5000, -1.0, -2.0, -6.0, None),
                   ("2027-01-04", "sbot_shadow", "000030", "buy", 8000, 0.5, 1.0, 3.0, None),
                   ("2027-01-05", "sbot_shadow", "000040", "skip", 3000, 0.0, 1.0, None, None)])
    c.commit(); c.close()


class Board(unittest.TestCase):
    def setUp(self):
        self.db = os.path.join(tempfile.mkdtemp(), "bt.db")
        make_db(self.db)

    def test_items_final_and_shadow(self):
        b = TB.board("all", today=TODAY, db=self.db)
        self.assertEqual(b["counts"], {"real": 1, "shadow": 3, "days": 2})
        it = {x["code"]: x for x in b["items"]}
        self.assertNotIn("000099", it)                                   # 12-28 전은 안 셈
        self.assertEqual(it["000010"]["action"], "buy"); self.assertTrue(it["000010"]["bought"]); self.assertTrue(it["000010"]["waited"])
        self.assertEqual(it["000010"]["n"], 2); self.assertEqual(it["000010"]["d5"], 4.0)
        self.assertTrue(it["000020"]["shadow"]); self.assertEqual(it["000020"]["bot"], "sbot"); self.assertEqual(it["000020"]["slot"], "일반 칸 6/6")
        self.assertEqual(it["000020"]["d5"], -6.0)

    def test_grade_and_gates(self):
        b = TB.board("all", today=TODAY, db=self.db)
        g = {(x["shadow"], x["action"]): x for x in b["grade"]}
        self.assertEqual(g[(False, "buy")]["bought"], 1)
        self.assertEqual(g[(True, "skip")]["n"], 2); self.assertEqual(g[(True, "skip")]["d5"], -6.0); self.assertEqual(g[(True, "skip")]["n5"], 1)
        self.assertEqual(g[(True, "skip")]["up5"], 0)
        gates = [x for x in b["gates"] if x["shadow"]]
        self.assertEqual(len(gates), 1); self.assertEqual(gates[0]["gate"], "과열 전일 대비"); self.assertEqual(gates[0]["n"], 2)

    def test_period(self):
        self.assertEqual(TB.board("day", today=TODAY, db=self.db)["items"], [])
        self.assertEqual(TB.board("week", today=TODAY, db=self.db)["since"], "2027-01-04")
        self.assertEqual(len(TB.board("week", today=TODAY, db=self.db)["items"]), 4)

    def test_missing_db(self):
        b = TB.board("all", today=TODAY, db="/nonexistent/bt.db")
        self.assertTrue(b["ok"]); self.assertEqual(b["items"], [])


class Page(unittest.TestCase):
    def test_engines_page_has_tunnel_view(self):
        import bot_overview
        h = bot_overview.engines_html()
        for s in ("🚇 매수 터널", "id=\"p3t\"", "api/tunnel?p=", "setV(ev);", "👻 그림자"):
            self.assertIn(s, h)

    def test_api_route(self):
        import dashboard
        orig = TB.DB
        try:
            d = tempfile.mkdtemp(); TB.DB = os.path.join(d, "bt.db"); make_db(TB.DB)
            j = dashboard.app.test_client().get("/api/tunnel?p=all").get_json()
            self.assertTrue(j["ok"]); self.assertIn("grade", j)
        finally:
            TB.DB = orig


if __name__ == "__main__":
    unittest.main()
