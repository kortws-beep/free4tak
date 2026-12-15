"""★ 12-15 🧾 종목 객관 평가서 — 증권사 요약(최신 1건·상향/하향·몰림)·믿을 이유/조심할 이유·한 방향 판정·③ 목표가 한투로."""
import os
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "intelligence"))
import broker_view as B  # noqa: E402
import stock_report as R  # noqa: E402
import fair_value as F  # noqa: E402


def db_with(rows, est=None):
    p = os.path.join(tempfile.mkdtemp(), "b.db")
    c = B._conn(p)
    for d, br, op, tg in rows:
        c.execute("INSERT INTO opinion VALUES (?,?,?,?,?,?,?,?)", (d, "000001", br, op, op, tg, 10000, "x"))
    if est:
        c.execute("INSERT INTO estimate VALUES ('2026-12-15','000001','',NULL,NULL,NULL,?,?,'2026.12E','2027.12E')", est)
    c.commit(); c.close()
    return p


class T(unittest.TestCase):
    def test_summary_latest_and_crowded(self):
        rows = [("2026-09-20", "A", "BUY", 10000), ("2026-10-20", "A", "BUY", 11000),        # 직전 달 상향(A)
                ("2026-09-25", "B", "BUY", 10000), ("2026-10-25", "B", "BUY", 12000),        # 직전 달 상향(B)
                ("2026-11-25", "A", "BUY", 12000), ("2026-12-01", "B", "BUY", 13000),        # 한 달 안 상향 둘
                ("2026-12-05", "C", "HOLD", 9000)]
        s = B.summary("000001", "2026-12-15", db_with(rows, (100.0, 150.0)))
        self.assertEqual((s["n"], s["buy"], s["hold"], s["avg"], s["hi"], s["lo"]), (3, 2, 1, 11333, 13000, 9000))
        self.assertEqual((s["up30"], s["dn30"], s["up_prev"], s["crowded"]), (2, 0, 2, True))
        self.assertEqual(s["latest_broker"], "C")
        self.assertEqual(s["op_next_e"], 150.0)
        self.assertEqual(B.summary("999999", "2026-12-15", db_with([]))["n"], 0)

    def test_up_not_hidden_by_keep(self):                 # ★ 12-15 아라: 30일 안 상향 뒤 '유지' 리포트가 상향을 덮으면 안 됨
        rows = [("2026-10-01", "A", "BUY", 10000), ("2026-12-01", "A", "BUY", 12000), ("2026-12-10", "A", "BUY", 12000),
                ("2026-10-02", "B", "Underperform", 9000), ("2026-12-11", "B", "NotRated", 9000)]
        s = B.summary("000001", "2026-12-15", db_with(rows))
        self.assertEqual((s["up30"], s["dn30"]), (1, 0))                  # A 상향(10000→12000)이 12-10 '유지'에 안 덮임 · B는 NotRated(순위 없음)라 상향 아님
        self.assertEqual((s["sell"], s["unrated"]), (0, 1))

    def test_build_reasons_and_agree(self):
        bv = {"n": 5, "buy": 5, "hold": 0, "sell": 0, "avg": 15000, "lo": 12000, "hi": 18000, "up30": 0, "dn30": 0,
              "crowded": False, "op_this_e": 100.0, "op_next_e": 160.0, "next_label": "2027.12E"}
        fv = {"price": 10000, "rel_op": 30.0, "rel_srim": 25.0, "op_yoy": 150.0}
        r = R.build("000001", fv, bv)
        self.assertTrue(r["agree"].startswith("✅"))
        self.assertTrue(any("증권사 5곳" in x for x in r["good"]))
        self.assertTrue(any("2027 영업이익 추정 +60%" in x for x in r["good"]))
        self.assertTrue(any("꼭지 아닐 수 있음" in x for x in r["info"]))           # 급증이지만 내년 더 큼
        r = R.build("000001", {"price": 10000, "rel_op": -30.0, "rel_srim": 10.0},
                    {**bv, "avg": 16000, "crowded": True, "up30": 3, "op_next_e": 80.0})
        self.assertTrue(r["agree"].startswith("⚠️ 엇갈림"))
        self.assertTrue(any("이미 늦었을 수 있음" in x for x in r["warn"]))
        self.assertTrue(any("피크아웃" in x for x in r["warn"]))
        r = R.build("000002", {"price": 5000, "rel_op": -40.0}, {"n": 0})
        self.assertTrue(any("증권사 평가 없음" in x for x in r["info"]))
        for w in ("대장", "보유", "리나"):
            self.assertNotIn(w, str(r) + str(R.build("000001", fv, bv)))

    def test_fair_value_uses_broker_target(self):
        p = F.use_broker_target("000001", {"target": 99999}, "2026-12-15",
                                db_with([("2026-12-01", "A", "BUY", 12000), ("2026-12-05", "B", "BUY", 14000)]))
        self.assertEqual((p["target"], p["cons_src"], p["cons_date"]), (13000, "한투 2곳", "2026-12-05"))
        p = F.use_broker_target("000001", {"target": 99999}, "2026-12-15", db_with([]))
        self.assertEqual((p["target"], p["cons_src"]), (99999, "네이버"))


if __name__ == "__main__":
    unittest.main()
