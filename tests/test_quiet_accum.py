"""★ 12-29 🧲 조용한 매집 — 연속 순매수·시총 대비·덜 오름·자사주 꼬리표·그날 외국인 0 처리 (임시 DB)."""
import datetime
import os
import sqlite3
import sys
import tempfile
import unittest

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_ROOT, "intelligence"))
import quiet_accum as Q  # noqa: E402


def _dbs(rows, mcaps, discs=()):
    d = tempfile.mkdtemp()
    f, m, k = (os.path.join(d, x) for x in ("flow.db", "mcap.db", "disc.db"))
    c = sqlite3.connect(f)
    c.execute("CREATE TABLE flow (date TEXT, code TEXT, close REAL, inst INTEGER, frgn INTEGER, frgn_limit_rt REAL, updated_at TEXT)")
    c.executemany("INSERT INTO flow VALUES (?,?,?,?,?,0,'x')", rows)
    c.commit()
    c = sqlite3.connect(m)
    c.execute("CREATE TABLE mcap (week TEXT, code TEXT, name TEXT, mcap_eok REAL)")
    c.executemany("INSERT INTO mcap VALUES ('2026-12-28',?,?,?)", mcaps)
    c.commit()
    c = sqlite3.connect(k)
    c.execute("CREATE TABLE disc (acptno TEXT, date TEXT, time TEXT, company TEXT, code TEXT, title TEXT, submitter TEXT, kind TEXT)")
    c.executemany("INSERT INTO disc VALUES ('a',?, '09:00', 'x', ?, ?, 'x', 'x')", discs)
    c.commit()
    return f, m, k


def _days(n):
    d0 = datetime.date(2026, 11, 1)
    return [(d0 + datetime.timedelta(days=i)).isoformat() for i in range(n)]


class T(unittest.TestCase):
    def test_streak_pct_run_trust(self):
        ds = _days(25)
        rows = []
        for i, d in enumerate(ds):
            rows.append((d, "000001", 1000 + i, 50000 if i >= 5 else -10000, 0 if d == ds[-1] else -100))   # 기관 20일 연속, 그날 외국인 0
            rows.append((d, "000002", 1000 + i * 30, 50000 if i >= 5 else -10000, 0))                      # 기관 연속인데 +50% 넘게 오름 → 뺌
            rows.append((d, "000003", 1000, 1000 if i >= 5 else 0, 0))                                      # 연속이지만 금액 작음 → 뺌
            rows.append((d, "000004", 1000, 30000 if i >= 10 else 0, 0))                                    # 기관 15일 + 자사주 공시 → 🏦 묶음
        f, m, k = _dbs(rows, [("000001", "가", 500.0), ("000002", "나", 500.0), ("000003", "다", 500.0), ("000004", "라", 500.0)],
                       [(ds[3], "000004", "자기주식취득 신탁계약 체결 결정")])
        d = Q.compute(flow_db=f, mcap_db=m, disc_db=k)
        self.assertTrue(d["frgn_missing"])
        self.assertEqual([r["name"] for r in d["rows"]], ["가"])
        r = d["rows"][0]
        self.assertEqual((r["who"], r["days"]), ("기관", 20))
        self.assertGreaterEqual(r["pct"], 0.5)
        self.assertLessEqual(r["run"], 20)
        self.assertEqual([x["name"] for x in d["trust"]], ["라"])
        self.assertIn("자사주 취득", d["trust"][0]["trust"])


if __name__ == "__main__":
    unittest.main()
