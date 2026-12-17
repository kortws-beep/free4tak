"""★ 12-17 대장 '키움 성적 자동으로' — ka10074 합계·ka10170 종목별을 장부에(대장 메모 보존), 신용 상환 권고 1/3~1/2."""
import os
import sqlite3
import sys
import tempfile
import unittest

_B = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_B, "intelligence"))
import kiwoom_ledger as L  # noqa: E402

T74 = {"dt_rlzt_pl": [{"dt": "20261217", "buy_amt": "9938500", "sell_amt": "9666100", "tdy_sel_pl": "218740",
                       "tdy_trde_cmsn": "2940", "tdy_trde_tax": "19330"}]}
T170 = {"tdy_trde_diary": [
    {"stk_nm": "*아주IB투자", "buy_avg_pric": "0", "buy_qty": "0", "sel_avg_pric": "4310", "sell_qty": "700", "cmsn_alm_tax": "7809",
     "pl_amt": "20191", "sell_amt": "3017000", "buy_amt": "0", "prft_rt": "+0.68", "stk_cd": "027360"},
    {"stk_nm": "*엠케이전자", "buy_avg_pric": "0", "buy_qty": "0", "sel_avg_pric": "11082", "sell_qty": "600", "cmsn_alm_tax": "17141",
     "pl_amt": "199959", "sell_amt": "6649100", "buy_amt": "0", "prft_rt": "+3.11", "stk_cd": "033160"},
    {"stk_nm": "*코나아이", "buy_avg_pric": "36150", "buy_qty": "100", "sel_avg_pric": "0", "sell_qty": "0", "cmsn_alm_tax": "540",
     "pl_amt": "0", "sell_amt": "0", "buy_amt": "3615000", "prft_rt": "0.00", "stk_cd": "052400"}]}


def _db(path):
    c = sqlite3.connect(path)
    c.execute("CREATE TABLE daily_total (date TEXT PRIMARY KEY, broker TEXT, pnl INTEGER, note TEXT, created_at TEXT)")
    c.execute("""CREATE TABLE kiwoom_daily (date TEXT, name TEXT, credit INTEGER, buy_avg REAL, buy_qty INTEGER, buy_amt INTEGER,
                 sell_avg REAL, sell_qty INTEGER, sell_amt INTEGER, fee_tax INTEGER, pnl INTEGER, pnl_rate REAL, source TEXT, note TEXT,
                 created_at TEXT, PRIMARY KEY(date, name))""")
    c.execute("INSERT INTO daily_total VALUES ('2026-12-16','키움',615014,'대장 말 공식 합계','x')")
    c.execute("INSERT INTO kiwoom_daily VALUES ('2026-12-17','엠케이전자',NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,198999,NULL,'캡처','eval_picks 1호','x')")
    c.commit()
    c.close()


class T(unittest.TestCase):
    def setUp(self):
        self.db = os.path.join(tempfile.mkdtemp(), "m.db")
        _db(self.db)
        self.calls = []

        def post(aid, body):
            self.calls.append((aid, body))
            return T74 if aid == "ka10074" else T170
        self.post = post

    def test_run(self):
        r = L.run("2026-12-17", post=self.post, db=self.db)
        self.assertEqual(r["pnl"], 218740)
        self.assertEqual(self.calls[1][1]["ottks_tp"], "2")                      # "1"이면 손익 0으로 옴
        c = sqlite3.connect(self.db)
        self.assertEqual(c.execute("SELECT pnl FROM daily_total WHERE date='2026-12-17'").fetchone()[0], 218740)
        mk = c.execute("SELECT credit, sell_qty, pnl, note FROM kiwoom_daily WHERE date='2026-12-17' AND name='엠케이전자'").fetchone()
        self.assertEqual(mk, (1, 600, 199959, "eval_picks 1호"))                  # 신용·키움 숫자·대장 메모 남김
        self.assertIsNone(c.execute("SELECT pnl FROM kiwoom_daily WHERE name='코나아이'").fetchone()[0])   # 산 것만 — 손익 없음
        self.assertIn("실현 **+218,740원**", r["msg"])
        self.assertIn("12월 누적 833,754원", r["msg"])                            # 615,014 + 218,740
        self.assertIn("73,000~109,000원", r["msg"])                              # 1/3~1/2
        self.assertIn("엠케이전자(신) +199,959(+3.11%)", r["msg"])
        r2 = L.run("2026-12-17", post=self.post, db=self.db, final=True)        # 20시 다시 — 같은 숫자면 안 바뀜
        self.assertFalse(r2["changed"])

    def test_repay(self):
        self.assertEqual(L.repay(615014), (205000, 308000))
        self.assertEqual(L.repay(-5000), (0, 0))


if __name__ == "__main__":
    unittest.main()
