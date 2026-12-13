"""12-13 대장 'sbot 매수 타이밍 검증' — 분봉 수집 대상에 sbot 후보(scored·buy)·실매수가 출처 꼬리표와 함께 들어감(observe는 뺌)."""
import os
import sqlite3
import tempfile
import unittest

from _helpers import use_temp_cwd

_tmp = use_temp_cwd()
import signal_minute_collect as S  # noqa: E402


class T(unittest.TestCase):
    def test_sbot_rows(self):
        d = tempfile.mkdtemp()
        old = (S.LEADER_DB, S.DAY_DB, S.SBOT_DB)
        S.LEADER_DB, S.DAY_DB, S.SBOT_DB = (os.path.join(d, x) for x in ("l.db", "d.db", "s.db"))
        try:
            c = sqlite3.connect(S.SBOT_DB)
            c.execute("CREATE TABLE candidate_log (id INTEGER, ts TEXT, code TEXT, stock_name TEXT, grade TEXT, score REAL, "
                      "rank_score REAL, price REAL, ai_reason TEXT, rank INTEGER, mode TEXT)")
            c.execute("CREATE TABLE trades (code TEXT, buy_time TEXT, buy_tag TEXT)")
            c.executemany("INSERT INTO candidate_log (ts, code, grade, mode) VALUES (?,?,?,?)",
                          [("2026-12-14 09:22:00", "000150", "pool", "scored"), ("2026-12-14 09:40:00", "000150", "pool", "buy"),
                           ("2026-12-14 09:25:00", "039440", "youtube", "observe")])
            c.execute("INSERT INTO trades VALUES ('000150', '2026-12-14 09:41:05', 'pool')")
            c.commit(); c.close()
            r = S.signal_rows("2026-12-14")
            self.assertIn(("000150", "sbot후보:pool", "2026-12-14", "09:22:00"), r)        # 같은 날 첫 시각
            self.assertIn(("000150", "sbot매수:pool", "2026-12-14", "09:41:05"), r)
            self.assertNotIn("039440", {x[0] for x in r})                                   # observe(관찰만)은 뺌
            self.assertEqual(S.signal_rows("2026-12-01", "2026-12-13"), [])                 # 과거 날 채울 땐 그날까지 신호만
        finally:
            S.LEADER_DB, S.DAY_DB, S.SBOT_DB = old


if __name__ == "__main__":
    unittest.main()
