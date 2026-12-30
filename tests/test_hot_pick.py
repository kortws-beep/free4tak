"""★ 12-29 ⚡ 당일 부각 카드(대장 ①~④ + 아라 ⑤⑥) — 임시 DB(진짜 DB 안 씀)·가짜 시세."""
import datetime
import json
import os
import sys
import tempfile
import unittest

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_ROOT, "intelligence"))
import hot_pick as H  # noqa: E402

DAY = "2026-12-29"
MCAP = {"000001": 5000.0, "000002": 2000.0, "000003": 3000.0, "000004": 1500.0, "000005": 800000.0}


def _db():
    d = tempfile.mkdtemp()
    return H.conn(os.path.join(d, "hp.db")), os.path.join(d, "hp.db")


def _put(c, code, name, pts, stex="3"):
    """pts [(HH:MM, price, qty, flu)]"""
    c.executemany("INSERT INTO snap VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                  [(DAY, f"{DAY} {t}:05", code, name, p, f, q, 100.0, 0, 0, stex) for t, p, q, f in pts])
    c.commit()


def _mins(start, n, step=1):
    t = datetime.datetime.strptime(f"{DAY} {start}", "%Y-%m-%d %H:%M")
    return [(t + datetime.timedelta(minutes=i * step)).strftime("%H:%M") for i in range(n)]


class Eligible(unittest.TestCase):
    def test_filters(self):
        self.assertTrue(H.eligible("000001", "가", 10, MCAP))
        self.assertFalse(H.eligible("999999", "시총작음", 10, MCAP))      # 시총 1,000억 밖(ETF·스팩 포함)
        self.assertFalse(H.eligible("000001", "가", 26, MCAP))            # 상한가 근처
        self.assertFalse(H.eligible("000001", "하나스팩", 10, MCAP))
        self.assertEqual(H.code6("229640_NX"), "229640")


class Stair(unittest.TestCase):
    def test_stair_vs_spike(self):
        c, _ = _db()
        # 계단: 프리장 08:00~08:50(NXT) + 09:00~09:30, 꾸준히 오름
        pre = [(t, 1000 + i * 5, 1000 * (i + 1), 0.5 * i) for i, t in enumerate(_mins("08:00", 11, 5))]
        reg = [(t, 1060 + i * 3, 20000 + 3000 * i, 6 + 0.3 * i) for i, t in enumerate(_mins("09:00", 31))]
        _put(c, "000001", "계단주", pre, "2")
        _put(c, "000001", "계단주", reg)
        # 튄 뒤 되밀림 큰 종목
        sp = [(t, 1000 + (300 if i == 5 else i * 3), 1000 * (i + 1), 8.0) for i, t in enumerate(_mins("09:00", 31))]
        _put(c, "000002", "튄주", sp)
        out = H.card_stair(c, DAY, MCAP, "09:30")
        self.assertEqual([r["name"] for r in out], ["계단주"])
        self.assertTrue(out[0]["pre"])


class Turn(unittest.TestCase):
    def test_turn_active(self):
        c, _ = _db()
        # 최근 10분 거래량 몰림(앞 20분 천천히, 뒤 10분 많이)
        q = [10000 + 500 * i if i < 20 else 20000 + 5000 * (i - 20) for i in range(31)]
        _put(c, "000003", "돈몰림", [(t, 5000, q[i], 7.0) for i, t in enumerate(_mins("09:00", 31))])
        # 처음에 몰리고 식은 종목
        q2 = [50000 * (i + 1) if i < 10 else 500000 + 100 * i for i in range(31)]
        _put(c, "000004", "식음", [(t, 5000, q2[i], 7.0) for i, t in enumerate(_mins("09:00", 31))])
        out = H.card_turn(c, DAY, MCAP, "09:30")
        self.assertEqual([r["name"] for r in out], ["돈몰림"])
        self.assertGreater(out[0]["act"], 1.0)


class High(unittest.TestCase):
    """★ 12-29 대장 정정: 아침 +5%↑ 고점 → 눌림 → 그 고점 재돌파(계단식은 아님)."""
    def _day(self, c, code, name, price_fn, qty_fn):
        ts = _mins("09:00", 121)                 # 09:00~11:00
        _put(c, code, name, [(t, price_fn(i), qty_fn(i), price_fn(i) / 1000 * 100 - 100) for i, t in enumerate(ts)])

    def test_dip_then_break(self):
        c, _ = _db()
        # 09:20 고점 1080(+8%) → 10:00 1040(-3.7%) 눌림(거래 잔잔) → 10:40~ 1085 돌파(거래 붙음)
        def p1(i):
            return 1000 + i * 4 if i <= 20 else (1080 - (i - 20) * 1 if i <= 60 else min(1040 + (i - 60) * 1.2, 1100))
        def q1(i):
            return 10000 * i if i <= 20 else (200000 + 1000 * (i - 20) if i <= 60 else 240000 + 6000 * (i - 60))
        self._day(c, "000001", "눌림돌파", p1, q1)
        # 계단식: 눌림 없이 계속 올라 고점 갱신 → 빠져야
        self._day(c, "000002", "계단식", lambda i: 1000 + i * 2, lambda i: 5000 * i)
        # 아침 +3%뿐(5% 미달) → 빠져야
        self._day(c, "000003", "약한아침", lambda i: 1030 if i <= 30 else (1000 if i <= 60 else 1040), lambda i: 1000 * i)
        out = H.card_high(c, DAY, MCAP, "11:00")
        self.assertEqual([r["name"] for r in out], ["눌림돌파"])
        r = out[0]
        self.assertEqual(r["hi_t"], "09:20")
        self.assertGreaterEqual(r["dip"], 3.0)
        self.assertTrue("09:30" < r["brk_t"] <= "11:00")
        self.assertGreaterEqual(r["vr"], 1.2)
        self.assertEqual(H.card_high(c, DAY, MCAP, "13:00"), [])      # 11시 구간에 뚫은 건 13시 회차엔 안 나옴


class Inv(unittest.TestCase):
    def test_both_buy_and_increase(self):
        c, _ = _db()
        _put(c, "000001", "동반", [("09:30", 10000, 1, 4.0)])
        _put(c, "000002", "외인만", [("09:30", 10000, 1, 4.0)])
        _put(c, "000005", "너무오름", [("09:30", 10000, 1, 9.0)])
        rows = [(DAY, f"{DAY} 09:20", "frgn", "000001", "동반", 1000), (DAY, f"{DAY} 09:20", "orgn", "000001", "동반", 1000),
                (DAY, f"{DAY} 09:30", "frgn", "000001", "동반", 3000), (DAY, f"{DAY} 09:30", "orgn", "000001", "동반", 2000),
                (DAY, f"{DAY} 09:30", "frgn", "000002", "외인만", 9000),
                (DAY, f"{DAY} 09:30", "frgn", "000005", "너무오름", 9000), (DAY, f"{DAY} 09:30", "orgn", "000005", "너무오름", 9000)]
        c.executemany("INSERT INTO inv VALUES (?,?,?,?,?,?)", rows)
        c.commit()
        out = H.card_inv(c, DAY, MCAP, f"{DAY} 09:30")
        self.assertEqual([r["name"] for r in out], ["동반"])
        self.assertAlmostEqual(out[0]["inc_eok"], 0.3)          # (2000+1000)주 × 1만원


class News(unittest.TestCase):
    def test_early_ignition(self):
        c, _ = _db()
        _put(c, "000001", "초입", [("10:00", 1000, 1, 3.0)])
        _put(c, "000002", "이미급등", [("10:00", 1000, 1, 12.0)])
        _put(c, "000003", "옛공시", [("10:00", 1000, 1, 3.0)])
        c.executemany("INSERT INTO surge VALUES (?,?,?,?,?,?,?,?,?)",
                      [(DAY, f"{DAY} 10:00:05", cd, "x", 1000, 3.0, 150.0, 1, 1) for cd in ("000001", "000002", "000003")])
        c.commit()
        news = {"000001": ("📢 공시", "09:55", "단일판매 공급계약"), "000002": ("📰 뉴스", "09:50", "급등"),
                "000003": ("📢 공시", "09:00", "오래된 공시")}
        out = H.card_news(c, DAY, MCAP, "10:00", news=news)
        self.assertEqual([r["name"] for r in out], ["초입"])


class LoadCards(unittest.TestCase):
    def test_star_overlap(self):
        c, path = _db()
        H.save_card(c, DAY, "sector", "09:30", [{"code": "000001", "name": "가"}], {"final": True})
        H.save_card(c, DAY, "turn", "09:30", [{"code": "000001", "name": "가"}, {"code": "000002", "name": "나"}])
        H.save_card(c, DAY, "high", "11:00", [{"code": "000002", "name": "나"}])
        H.save_card(c, DAY, "high", "13:00", [])
        d = H.load_cards(DAY, db=path)
        self.assertEqual(d["star"]["000001"], ["②", "③"])
        self.assertEqual(d["star"]["000002"], ["③", "④"])
        self.assertEqual(sorted(d["cards"]["high"]["slots"]), ["11:00", "13:00"])
        self.assertEqual(json.loads(json.dumps(d))["date"], DAY)


class NowPanel(unittest.TestCase):
    """★ 12-29 대장 "시간 한정 두면 에이치브이엠 같은 종목 놓친다" — 10시 넘어 터지는 종목을 '지금' 판이 잡는지."""
    def test_late_mover(self):
        c, path = _db()
        ts = _mins("09:00", 121)                    # 09:00~11:00
        # 늦게 터짐: 10:00까지 +3% 옆걸음 → 10:00~11:00 계단식으로 +10%
        p = lambda i: 1030 if i < 60 else 1030 + (i - 60) * 1.2
        q = lambda i: 1000 * i if i < 60 else 60000 + 5000 * (i - 60)
        _put(c, "000001", "늦은주", [(t, p(i), q(i), p(i) / 10 - 100) for i, t in enumerate(ts)])
        st = H.card_stair_now(c, DAY, MCAP, "11:00")
        self.assertEqual([r["name"] for r in st], ["늦은주"])
        self.assertGreaterEqual(st[0]["gain"], 3)
        tu = H.card_turn_now(c, DAY, MCAP, "11:00")
        self.assertEqual([r["name"] for r in tu], ["늦은주"])
        self.assertEqual(H.card_stair(c, DAY, MCAP, "09:30"), [])     # 09:30 판은 못 잡음(그래서 '지금' 판)
        for k in ("stair_now", "turn_now"):
            H.save_card(c, DAY, k, "11:00", st if k == "stair_now" else tu)
        d = H.load_cards(DAY, db=path)
        self.assertEqual(d["star_now"]["000001"], ["①", "③"])
        self.assertEqual(d["star"], {})

    def test_high_any_time(self):
        c, _ = _db()
        ts = _mins("09:00", 151)                    # 09:00~11:30
        def p(i):                                   # 10:00 고점 1080 → 10:40 1040 → 11:25~ 1085 돌파
            if i <= 60: return 1000 + i * 4 / 3
            if i <= 100: return 1080 - (i - 60)
            return min(1040 + (i - 100) * 1.0, 1090)
        def q(i):
            if i <= 60: return 3000 * i
            if i <= 100: return 180000 + 500 * (i - 60)
            return 200000 + 4000 * (i - 100)
        _put(c, "000001", "언제든돌파", [(t, p(i), q(i), p(i) / 10 - 100) for i, t in enumerate(ts)])
        out = H.card_high_now(c, DAY, MCAP, "11:30")
        self.assertEqual([r["name"] for r in out], ["언제든돌파"])
        self.assertEqual(out[0]["hi_t"], "10:00")
        self.assertEqual(H.card_high(c, DAY, MCAP, "13:00"), [])      # 아침(09:30 전) 고점 기준 판엔 안 걸림


class LSSource1229(unittest.TestCase):
    """★ 12-29 1단계 LS 이전 — LS 먼저, 실패하면 그 분만 키움 · 키움은 09:30·11:00·14:00 대조만 · 잔량비는 t8407."""
    class FakeLS:
        def __init__(self, fail=False): self.fail, self.calls = fail, []
        def rise_top(self, exch, pages):
            self.calls.append(("t1441", exch))
            if self.fail:
                raise RuntimeError("LS 끊김")
            return [{"shcode": "000001", "hname": "가", "price": 1050, "sign": "2", "diff": "5.00", "volume": 1000},
                     {"shcode": "000002", "hname": "나", "price": 950, "sign": "5", "diff": "-5.00", "volume": 500}]
        def tr(self, path, tr_cd, body, cont_key="", cont=False):
            self.calls.append((tr_cd,))
            return {"t8407OutBlock1": [{"shcode": "000001", "totofferrem": 3000, "totbidrem": 1000, "chdegree": "150.5"}]}, ""

    class FakeKW:
        def __init__(self): self.calls = []
        def _post(self, path, api, body, next_key=None, with_next=False):
            self.calls.append(api)
            rows = [{"stk_cd": "000001_AL", "stk_nm": "가", "cur_prc": "+1050", "flu_rt": "+5.00", "now_trde_qty": "1000",
                     "cntr_str": "120", "sel_req": "10", "buy_req": "5"}]
            if api == "ka10027":
                return ({"pred_pre_flu_rt_upper": rows}, "") if with_next else {"pred_pre_flu_rt_upper": rows}
            return {"trde_qty_sdnin": []}

    def test_ls_first_and_kiwoom_check(self):
        c, path = _db()
        ls, kw = self.FakeLS(), self.FakeKW()
        r = H.Runner(kw, db=path, ls=ls)
        r.snap(c, DAY, datetime.datetime(2026, 12, 29, 9, 31, 5), "3")
        self.assertEqual(r.src, "LS")
        self.assertEqual(kw.calls, [])                                   # 평소 분엔 키움 0번
        self.assertEqual(c.execute("SELECT flu FROM snap WHERE code='000002'").fetchone()[0], -5.0)   # 부호 그대로
        r.snap(c, DAY, datetime.datetime(2026, 12, 29, 9, 30, 5), "3")
        self.assertIn("ka10027", kw.calls)                               # 09:30 대조
        self.assertGreater(c.execute("SELECT COUNT(*) FROM snap_kw").fetchone()[0], 0)
        r.snap(c, DAY, datetime.datetime(2026, 12, 29, 8, 10, 5), "2")
        self.assertEqual(ls.calls[-1], ("t1441", "N"))                   # 프리장 = NXT

    def test_fallback_and_jr(self):
        c, path = _db()
        ls, kw = self.FakeLS(fail=True), self.FakeKW()
        r = H.Runner(kw, db=path, ls=ls)
        r.snap(c, DAY, datetime.datetime(2026, 12, 29, 9, 31, 5), "3")
        self.assertEqual(r.src, "키움")
        H._LS["api"] = self.FakeLS()
        try:
            c.execute("DELETE FROM snap")
            c.execute("INSERT INTO snap VALUES (?,?,?,?,?,?,?,?,?,?,?)", (DAY, f"{DAY} 09:31:05", "000001", "가", 1050, 5, 1000, None, None, None, "3"))
            rows = H.enrich(c, DAY, "09:31", [{"code": "000001"}])
            self.assertEqual((rows[0]["jr"], rows[0]["cntr"]), (3.0, 150.5))
        finally:
            H._LS["api"] = None


class ThemeStreak1229(unittest.TestCase):
    """★ 12-29 대장 '어제 방송에 나온 이야기가 오늘도 비중 있게 나오면 연속성' — 방송 조명 테마 연속 일수."""
    def test_streak(self):
        import sqlite3 as _s
        db = os.path.join(tempfile.mkdtemp(), "mtn.db")
        c = _s.connect(db)
        c.execute("CREATE TABLE event_theme (date TEXT PRIMARY KEY, theme TEXT, why TEXT)")
        c.executemany("INSERT INTO event_theme VALUES (?,?,'')", [("2026-12-21", "반도체"), ("2026-12-22", "반도체|로봇"),
                                                                   ("2026-12-23", ""), ("2026-12-24", "반도체|로봇")])
        c.commit(); c.close()
        self.assertEqual(H.theme_streak("2026-12-24", db), {"반도체": 3, "로봇": 2})   # 빈 날은 건너뜀
        self.assertEqual(H.theme_streak("2026-12-25", db), {})                       # 오늘 방송 없음


class NewYear0104(unittest.TestCase):
    """★ 12-30 새해 첫 거래일(2027-01-04) 10:00 개장 — 카드 시각이 한 시간씩 밀리는지(core/market_hours)."""
    def test_shift(self):
        self.assertEqual(H.T("2027-01-04", "09:30"), "10:30")
        self.assertEqual(H.T("2027-01-04", "11:00"), "12:00")
        self.assertEqual(H.T("2027-01-04", "14:00"), "14:00")      # 마감은 그대로(15:30)
        self.assertEqual(H.T("2026-12-29", "09:30"), "09:30")      # 평소 날은 그대로

    def test_day_schedule(self):
        _, path = _db()

        class FK:
            def __init__(s): s.n = 0
            def _post(s, path_, api, body, next_key=None, with_next=False):
                s.n += 1
                rows = [{"stk_cd": "000001_AL", "stk_nm": "가", "cur_prc": str(1000 + s.n), "flu_rt": "+6.0",
                         "now_trde_qty": str(1000 * s.n), "cntr_str": "120", "sel_req": "3", "buy_req": "1"}]
                if api == "ka10027":
                    return ({"pred_pre_flu_rt_upper": rows}, "") if with_next else {"pred_pre_flu_rt_upper": rows}
                if api == "ka10065":
                    return {"opmr_invsr_trde_upper": []}
                return {"trde_qty_sdnin": []}
            def get_theme_top(s, n): return []
            def get_theme_stocks(s, cd): return []
        H.time.sleep, old = (lambda x: None), H.time.sleep
        try:
            r = H.Runner(FK(), db=path)
            r.mcap, r.mcap_day = {"000001": 5000.0}, "2027-01-04"
            t = datetime.datetime(2027, 1, 4, 8, 0)
            while t <= datetime.datetime(2027, 1, 4, 14, 30):
                r.last_snap = 0
                r.step(t)
                t += datetime.timedelta(minutes=1)
        finally:
            H.time.sleep = old
        c = H.conn(path)
        at = lambda k: [x[0] for x in c.execute("SELECT at FROM cards WHERE kind=? ORDER BY at", (k,))]
        self.assertEqual(at("stair")[0], "10:05")                 # 09:05 → 10:05
        self.assertEqual(at("stair")[-1], "10:30")                # 09:30 확정 → 10:30
        self.assertEqual(at("high"), ["12:00", "13:00", "14:00"])
        self.assertEqual(at("stair_now")[0], "10:35")
        self.assertEqual(at("inv")[0], "10:20")
        self.assertEqual(c.execute("SELECT MIN(ts) FROM snap WHERE stex='3'").fetchone()[0][11:16], "10:00")


class StepSchedule(unittest.TestCase):
    def test_off_hours_and_holiday(self):
        _, path = _db()
        r = H.Runner(kw=None, is_holiday=lambda: True, db=path)
        self.assertEqual(r.step(datetime.datetime(2026, 12, 29, 9, 30)), "쉬는 날")
        r = H.Runner(kw=None, db=path)
        self.assertEqual(r.step(datetime.datetime(2026, 12, 29, 7, 59)), "시간 밖")
        self.assertEqual(r.step(datetime.datetime(2026, 12, 29, 8, 55)), "시간 밖")   # NXT 프리장 끝 ~ 본장 전
        self.assertEqual(r.step(datetime.datetime(2026, 12, 26, 9, 30)), "쉬는 날")   # 토요일


if __name__ == "__main__":
    unittest.main()
