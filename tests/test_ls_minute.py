"""★ 12-31 매수 타점 분석용 1분봉 매일 쌓기(ls_minute) — 대상 모으기·앞 2거래일 따라가기·휴장 건너뛰기·M.2 안 붙으면 안 씀.
진짜 LS·진짜 DB 안 씀(가짜 응답 · 임시 폴더)."""
import json
import os
import sqlite3
import sys
import tempfile
import unittest

_B = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_B, "intelligence"))
sys.path.insert(0, os.path.join(_B, "core"))
import ls_minute as M  # noqa: E402


class FakeLS:
    def __init__(self):
        self.calls = []

    def tr(self, path, tr_cd, body, cont_key="", cont=False):
        self.calls.append((tr_cd, body["t8412InBlock"]["shcode"], body["t8412InBlock"]["edate"]))
        assert path == "/stock/chart" and tr_cd == "t8412"
        d = body["t8412InBlock"]["edate"]
        rows = [{"date": d, "time": f"{h:02d}{m:02d}00", "open": 100, "high": 101, "low": 99, "close": 100, "jdiff_vol": 10, "value": 1000}
                for h in (9, 10) for m in range(0, 60, 30)]
        rows.append({"date": "20000101", "time": "150000", "close": 1})        # 앞날 줄 — 버려야
        return {"t8412OutBlock": {"cts_date": ""}, "t8412OutBlock1": rows}, ""


def make(d):
    p = {k: os.path.join(d, f"{k}.db") for k in ("tunnel", "signal", "hot", "out")}
    c = sqlite3.connect(p["tunnel"]); c.execute("CREATE TABLE tunnel_log (day TEXT, bot TEXT, code TEXT)")
    c.executemany("INSERT INTO tunnel_log VALUES (?,?,?)", [("2027-01-04", "daybot", "000010"), ("2027-01-04", "sbot_shadow", "000020")])
    c.commit(); c.close()
    c = sqlite3.connect(p["signal"]); c.execute("CREATE TABLE signal_targets (collect_date TEXT, code TEXT, source TEXT, signal_date TEXT, signal_time TEXT)")
    c.executemany("INSERT INTO signal_targets VALUES (?,?,?,?,?)", [("", "000030", "sbot후보:momentum", "2027-01-04", ""), ("", "000040", "검색식A", "2027-01-05", "")])
    c.commit(); c.close()
    c = sqlite3.connect(p["hot"]); c.execute("CREATE TABLE cards (date TEXT, kind TEXT, at TEXT, payload TEXT)")
    c.execute("INSERT INTO cards VALUES ('2027-01-04','stair_now','1000',?)", (json.dumps({"rows": [{"code": "000010"}, {"code": "000050"}]}),))
    c.commit(); c.close()
    return p


class Minute(unittest.TestCase):
    def setUp(self):
        self.p = make(tempfile.mkdtemp())

    def run_day(self, day, ls):
        return M.run(day, ls=ls, db=self.p["out"], tunnel_db=self.p["tunnel"], signal_db=self.p["signal"], hot_db=self.p["hot"],
                     check_storage=False)

    def test_targets(self):
        t = M.targets_for("2027-01-04", self.p["tunnel"], self.p["signal"], self.p["hot"])
        self.assertEqual(set(t), {"000010", "000020", "000030", "000050"})
        self.assertEqual(t["000010"], {"터널", "부각:stair"}); self.assertEqual(t["000020"], {"터널그림자"})

    def test_run_follow_and_done(self):
        ls = FakeLS()
        r = self.run_day("2027-01-04", ls)
        self.assertEqual((r["codes"], r["rows"], r["fail"]), (4, 16, 0))
        c = sqlite3.connect(self.p["out"])
        self.assertEqual(c.execute("SELECT MIN(time), MAX(time) FROM bars").fetchone(), ("0900", "1030"))
        self.assertEqual(c.execute("SELECT COUNT(*) FROM bars WHERE date<>'2027-01-04'").fetchone()[0], 0)   # 앞날 줄 버림
        c.close()
        r = self.run_day("2027-01-05", FakeLS())                          # 새 대상 1 + 앞날(01-04) 4종목 따라감
        self.assertEqual(r["follow_days"], ["2027-01-04"]); self.assertEqual(r["codes"], 5)
        again = FakeLS()
        self.assertEqual(self.run_day("2027-01-05", again)["codes"], 0)  # 이미 받은 건 다시 안 부름
        self.assertEqual(again.calls, [])

    def test_holiday_skip(self):
        self.run_day("2027-01-04", FakeLS())
        ls = FakeLS()
        r = self.run_day("2027-01-09", ls)                                  # 새 대상 없음 = 휴장 → 앞날도 안 부름
        self.assertIn("skip", r); self.assertEqual(ls.calls, [])

    def test_storage_guard(self):
        self.assertFalse(M.storage_ok(mount=os.path.join(self.p["out"], "없음")))
        r = M.run("2027-01-04", ls=FakeLS(), db=self.p["out"] + "_x", tunnel_db=self.p["tunnel"], signal_db=self.p["signal"],
                  hot_db=self.p["hot"]) if not M.storage_ok() else {"ok": False}
        if not M.storage_ok():
            self.assertFalse(r["ok"]); self.assertFalse(os.path.exists(self.p["out"] + "_x"))

    def test_lina_wired(self):
        src = open(os.path.join(_B, "lina_bot", "lina_bot.py"), encoding="utf-8").read()
        self.assertIn("ls_minute.run, today", src); self.assertIn('hhmm >= "2025"', src)


if __name__ == "__main__":
    unittest.main()
