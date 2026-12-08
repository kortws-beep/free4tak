"""계좌 체결 장부 — 주체 판정(봇·리나·대장)과 선입선출 실현 손익 (2026-12-06, 대장)."""
import datetime
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "core"))
import account_ledger as A  # noqa: E402


def F(dt, tmd, side, code, qty, price, odno):
    return dict(ord_dt=dt, ord_tmd=tmd, odno=odno, side=side, code=code, name=code, qty=qty, price=price, amount=qty * price)


class T(unittest.TestCase):
    def test_attribute(self):
        t = datetime.datetime(2026, 12, 4, 9, 5, 0)
        bot = [("buy", "A", t - datetime.timedelta(minutes=2), "swing")]
        lina = [("sell", "B", t + datetime.timedelta(minutes=1), "리나 자동 매도")]
        self.assertEqual(A.attribute(F("20261204", "090500", "buy", "A", 1, 1, "1"), bot, lina)[0], "bot")
        self.assertEqual(A.attribute(F("20261204", "090500", "sell", "B", 1, 1, "2"), bot, lina)[0], "lina")
        self.assertEqual(A.attribute(F("20261204", "090500", "sell", "A", 1, 1, "3"), bot, lina)[0], "manual")   # 방향 다름
        self.assertEqual(A.attribute(F("20261204", "120000", "buy", "A", 1, 1, "4"), bot, lina)[0], "manual")    # 시각 멂
        # ★ 12-08 한 봇 기록은 한 체결에만(SK스퀘어 — 봇 1주 뒤 10분 뒤 대장 1주)
        used = set()
        self.assertEqual(A.attribute(F("20261204", "090500", "buy", "A", 1, 1, "5"), bot, lina, used)[0], "bot")
        self.assertEqual(A.attribute(F("20261204", "091000", "buy", "A", 1, 1, "6"), bot, lina, used)[0], "manual")

    def test_fifo(self):
        db = os.path.join(tempfile.mkdtemp(), "l.db")
        c = A._conn(db)
        rows = [("daybot", "20261201", "090000", "1", "buy", "A", "A", 10, 100, 1000, "bot", "", ""),
                ("daybot", "20261202", "090000", "2", "buy", "A", "A", 10, 120, 1200, "manual", "", ""),
                ("daybot", "20261203", "090000", "3", "sell", "A", "A", 15, 130, 1950, "lina", "", ""),
                ("daybot", "20261203", "100000", "4", "sell", "B", "B", 5, 50, 250, "manual", "", "")]
        c.executemany("INSERT INTO fills VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
        c.commit()
        r = A.realized("daybot", db)
        self.assertEqual([(x["buy_actor"], x["sell_actor"], x["qty"], x["pnl"]) for x in r],
                         [("bot", "lina", 10, 300), ("manual", "lina", 5, 50), ("before", "manual", 5, None)])
        self.assertEqual(A.month_by_actor("daybot", "2026-12", db), {"bot": 300, "manual": 50})
        self.assertIn("봇→리나", A.report("daybot", "2026-12", db))


if __name__ == "__main__":
    unittest.main()
