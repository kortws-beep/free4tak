"""★ 12-25 매수 터널(대장 12-23 설계 · 누리 초안 · 아라 검토) — 관문·대기·칸·기록. 진짜 DB 안 씀(임시 폴더)."""
import datetime
import json
import os
import sqlite3
import sys
import tempfile
import unittest

_B = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_B, "core"))
import buy_tunnel as T  # noqa: E402

DAY = "2026-12-28"


def at(hm):
    return datetime.datetime.strptime(f"{DAY} {hm}", "%Y-%m-%d %H%M")


class Base(unittest.TestCase):
    def setUp(self):
        d = tempfile.mkdtemp()
        self.p = {k: os.path.join(d, f"{k}.db") for k in ("mw", "ticks", "trades", "daily", "flow", "cards")}
        self.p["groups"] = os.path.join(d, "g.json")
        self.log_db = os.path.join(d, "bt.db")
        json.dump({"groups": {"반도체_HBM패키징": [["000001", "가"], ["000002", "나"]], "반도체_소재부품": [["000003", "다"]],
                              "조선": [["000010", "배"]], "방패_식음료": [["000020", "밥"]], "new": [["000001", "가"]]}},
                  open(self.p["groups"], "w", encoding="utf-8"), ensure_ascii=False)
        c = sqlite3.connect(self.p["mw"])
        c.execute("CREATE TABLE sector_board (date TEXT, grp TEXT, score INT, state TEXT, leader TEXT, items TEXT, source TEXT)")
        c.execute("CREATE TABLE events (date TEXT, kind TEXT, title TEXT, origin TEXT)")
        c.execute("INSERT INTO sector_board VALUES (?, '조선', 3, '🟢 공격', '', '', '')", (DAY,))
        c.execute("INSERT INTO sector_board VALUES (?, '반도체_HBM패키징', -3, '🔴 쉼', '', '', '')", (DAY,))
        c.commit(); c.close()
        c = sqlite3.connect(self.p["ticks"]); c.execute("CREATE TABLE ticks (ts TEXT, sym TEXT, price REAL, quote_ts TEXT)"); c.commit(); c.close()
        c = sqlite3.connect(self.p["trades"])
        c.execute("CREATE TABLE master_trades (bot_type TEXT, code TEXT, sell_time TEXT, profit_rate REAL)"); c.commit(); c.close()
        c = sqlite3.connect(self.p["daily"])
        c.execute("CREATE TABLE kr_stock_daily_data (date TEXT, stock_name TEXT, close_price REAL, high_price REAL)"); c.commit(); c.close()
        c = sqlite3.connect(self.p["flow"]); c.execute("CREATE TABLE flow (date TEXT, code TEXT, inst INT, frgn INT)"); c.commit(); c.close()
        c = sqlite3.connect(self.p["cards"]); c.execute("CREATE TABLE cards (date TEXT, code TEXT, kind TEXT, expert TEXT, channel TEXT)"); c.commit(); c.close()
        T._GROUP_CACHE.update(t=0, map={})

    def j(self, code="000010", name="배", price=10000, engine="swing", hm="1000", bot="daybot", **kw):
        kw.setdefault("state", {"weather": {"date": DAY, "state": "보통"}})
        kw.setdefault("seed", 4_000_000)
        kw.setdefault("psbl_cash", 2_000_000)
        kw.setdefault("quote", {"prev_close": price, "volume": 500_000, "ask_rsqn": 3000, "bid_rsqn": 1000})
        return T.judge(bot, code, name, price, engine, now=at(hm), paths=self.p, **kw)

    def tick(self, sym, hm, price, qt=None):
        c = sqlite3.connect(self.p["ticks"])
        c.execute("INSERT INTO ticks VALUES (?,?,?,?)", (f"{DAY} {hm[:2]}:{hm[2:]}", sym, price, qt))
        c.commit(); c.close()


class Gates(Base):
    def test_plain_buy(self):
        r = self.j()
        self.assertEqual(r["action"], "buy"); self.assertEqual(r["amount"], 800_000)        # 400만 ÷ 5
        self.assertEqual(r["factors"]["sector"], "조선"); self.assertEqual(r["factors"]["volume_event"], "미수집")

    def test_session_only(self):
        self.assertEqual(self.j(hm="0830")["action"], "skip")
        self.assertEqual(self.j(hm="1525")["action"], "skip")

    def test_morning_rest_attack_only(self):
        st = {"weather": {"date": DAY, "state": "쉼"}}
        self.assertEqual(self.j(state=st)["action"], "buy")                                   # 조선 = 공격
        self.assertEqual(self.j(code="000001", name="가", state=st)["action"], "skip")       # 반도체 쉼
        self.assertEqual(self.j(state=st, rest_buys_today=1)["action"], "skip")               # 1칸 이미 씀
        self.assertEqual(self.j(code="000001", name="가", engine="buyback", state=st)["action"], "buy")   # 자사주는 예외

    def test_restricted_down_slot(self):
        self.assertEqual(self.j(code="000001", name="가", restricted="하락장 1칸")["action"], "skip")
        self.assertEqual(self.j(restricted="하락장 1칸")["action"], "buy")                    # 조선 공격

    def test_intraday_rest_waits(self):
        st = {"weather": {"date": DAY, "state": "쉼", "intraday": {"level": "쉼"}}}
        self.assertEqual(self.j(state=st)["action"], "wait")
        self.assertEqual(self.j(engine="buyback", state=st)["action"], "buy")

    def test_slots(self):
        pos = {f"00010{i}": {"engine": "swing"} for i in range(4)}
        r = self.j(positions=pos, psbl_cash=300_000)
        self.assertEqual(r["action"], "skip"); self.assertIn("일반 칸", r["why"][0])          # 일반 4칸(5칸 중 1칸 자사주)
        self.assertEqual(self.j(engine="buyback", positions=pos)["action"], "buy")           # 자사주 칸은 남음
        pos5 = dict(pos, X={"engine": "buyback"})
        self.assertEqual(self.j(positions=pos5, psbl_cash=600_000)["action"], "buy")         # 다 찼어도 잉여 50만↑ → +1칸
        self.assertEqual(self.j(positions=pos5, psbl_cash=600_000,
                                state={"weather": {"date": DAY, "state": "방어"}})["action"], "skip")   # 방어면 잉여 칸 없음
        self.assertEqual(self.j(bot="sbot", seed=6_000_000, positions={f"A{i}": {"engine": "momentum"} for i in range(5)},
                                psbl_cash=0, active_reserved=[])["action"], "buy")           # 저PBR 엔진 없으면 6칸 다 일반

    def test_high_price(self):
        r = self.j(price=900_000)                                                              # 2주 180만 > 시드 20%(80만)
        self.assertEqual(r["action"], "skip")
        r = self.j(price=900_000, seed=10_000_000)                                             # 2주 180만 ≤ 200만 → 1주
        self.assertEqual(r["action"], "buy"); self.assertGreater(r["amount"], 900_000)

    def test_rebuy_30days(self):
        c = sqlite3.connect(self.p["trades"])
        c.execute("INSERT INTO master_trades VALUES ('sbot','000010','2026-12-10 10:00:00',-9.8)"); c.commit(); c.close()
        r = self.j()
        self.assertEqual(r["action"], "skip"); self.assertEqual(r["factors"]["prev_loss_rate"], -9.8)

    def test_volume_event(self):
        c = sqlite3.connect(self.p["mw"])
        c.execute("INSERT INTO events VALUES (?, '물량(상장·보호예수)', '배 추가상장(CB전환)', '인포스탁 스케줄')", ("2026-12-29",))
        c.commit(); c.close()
        r = self.j()
        self.assertEqual(r["action"], "skip"); self.assertIn("물량", r["why"][0])
        self.assertEqual(self.j(code="000020", name="밥")["factors"]["volume_event"], "없음")
        c = sqlite3.connect(self.p["mw"])
        c.execute("INSERT INTO events VALUES (?, '물량(상장·보호예수)', '밥상 추가상장(CB전환)', '인포스탁 스케줄')", (DAY,))
        c.commit(); c.close()
        self.assertEqual(self.j(code="000020", name="밥")["action"], "buy")            # 아라 #30④ '밥'≠'밥상'

    def test_seed_zero_fallback(self):
        r = self.j(price=900_000, seed=0)                                               # 아라 #30② 시드 모르면 기본 400만
        self.assertTrue(r["factors"].get("seed_fallback")); self.assertEqual(r["action"], "skip")   # 2주 180만 > 80만
        self.assertEqual(self.j(seed=0)["amount"], 800_000)

    def test_sector_two(self):
        r = self.j(code="000003", name="다", positions={"000001": {"engine": "swing"}}, other_codes=["000002"])
        self.assertEqual(r["action"], "skip"); self.assertIn("반도체", r["why"][0])          # HBM·소재 = 한 분야

    def test_overheat(self):
        r = self.j(quote={"prev_close": 9500, "volume": 500_000})                             # +5.3%
        self.assertEqual(r["action"], "skip"); self.assertIn("과열", r["why"][0])
        self.assertEqual(self.j(engine="buyback", quote={"prev_close": 8800, "volume": 500_000})["action"], "buy")   # 자사주 예외


class Waits(Base):
    def test_rubber_gap_wait(self):          # ★ 12-25 2차 ⑤-나②
        q = {"prev_close": 9780, "volume": 500_000, "ask_rsqn": 3000, "bid_rsqn": 1000}       # +2.2%
        r = self.j(sub="rubber", quote=q)
        self.assertEqual(r["action"], "wait"); self.assertIn("고무공", r["why"][0])
        self.assertEqual(self.j(sub="semi", quote=dict(q))["action"], "buy")                 # 반도체는 그대로
        self.assertEqual(self.j(sub="rubber", quote=dict(q, prev_close=9850))["action"], "buy")   # +1.5%면 삼

    def test_open_ten_minutes(self):
        self.assertEqual(self.j(hm="0905")["action"], "wait")

    def test_tri_down_and_fail_open(self):
        self.assertEqual(self.j(hm="1030")["action"], "buy")                                   # 지수 자료 없음 → 통과
        for sym, a, b in (("069500", 100, 99), ("229200", 100, 99), ("NQ=F", 100, 99)):
            self.tick(sym, "1018", a, f"{DAY} 10:18" if sym == "NQ=F" else None)
            self.tick(sym, "1029", b, f"{DAY} 10:29" if sym == "NQ=F" else None)
        r = self.j(hm="1030")
        self.assertEqual(r["action"], "wait"); self.assertIn("셋 다", r["why"][0])
        self.tick("229200", "1030", 101)
        self.assertEqual(self.j(hm="1030")["action"], "buy")                                   # 하나라도 +면 통과

    def test_hoga_then_timeout(self):
        q = {"prev_close": 10000, "volume": 500_000, "ask_rsqn": 500, "bid_rsqn": 1000}
        self.assertEqual(self.j(quote=q)["action"], "wait")
        r = self.j(quote=q, waited_min=31)
        self.assertEqual(r["action"], "buy"); self.assertTrue(r["factors"]["hoga_timeout"])

    def test_low_volume(self):
        self.assertEqual(self.j(quote={"prev_close": 10000, "volume": 50_000})["action"], "wait")


class Log(Base):
    def test_wait_list_and_close(self):
        r = self.j(hm="0905")
        T.log("daybot", r, "000010", "배", 10000, now=at("0905"), db=self.log_db, args={"price": 10000})
        self.assertEqual(len(T.pending("daybot", now=at("0906"), db=self.log_db)), 1)
        self.assertAlmostEqual(T.waited_minutes("daybot", "000010", now=at("0935"), db=self.log_db), 30, delta=0.1)
        r2 = self.j(hm="1000")
        T.log("daybot", r2, "000010", "배", 10000, now=at("1000"), db=self.log_db)
        self.assertEqual(T.pending("daybot", now=at("1001"), db=self.log_db), [])             # 사면 대기 목록에서 빠짐
        T.log("daybot", self.j(hm="0905", code="000020", name="밥"), "000020", "밥", 1, now=at("0905"), db=self.log_db)
        self.assertEqual(T.pending("daybot", now=at("1521"), db=self.log_db), [])             # 15:20 지나면 닫음
        c = sqlite3.connect(self.log_db)
        self.assertIn("대기 끝", c.execute("SELECT why FROM tunnel_log ORDER BY ts DESC LIMIT 1").fetchone()[0])
        T.mark_bought("daybot", "000010", 80, 10000, now=at("1001"), db=self.log_db)
        self.assertEqual(c.execute("SELECT bought_qty FROM tunnel_log WHERE action='buy'").fetchone()[0], 80)
        self.assertIn("daybot", T.summary(DAY, db=self.log_db))

    def test_sector_map(self):
        m = T.sector_map(self.p["groups"])
        self.assertEqual(m["000001"]["major"], "반도체"); self.assertEqual(m["000020"]["major"], "식음료")
        self.assertNotIn("new", m["000001"]["groups"])



class Follow(Base):
    def test_fill_follow(self):
        c = sqlite3.connect(self.p["daily"])
        days = ["2026-12-28", "2026-12-29", "2026-12-30", "2027-01-04", "2027-01-05", "2027-01-06", "2027-01-07"]
        for i, d in enumerate(days):
            c.execute("INSERT INTO kr_stock_daily_data VALUES (?, '배', ?, ?)", (d, 10000 + i * 100, 0))
        c.commit(); c.close()
        T.log("daybot", self.j(hm="0905"), "000010", "배", 10000, now=at("0905"), db=self.log_db)       # 대기
        T.log("daybot", self.j(hm="1000"), "000010", "배", 9900, now=at("1000"), db=self.log_db)        # 그 뒤 매수
        T.log("daybot", {"action": "skip", "why": ["과열"], "factors": {"engine": "swing"}, "amount": 0},
              "000020", "밥", 5000, now=at("1001"), db=self.log_db)
        n = T.fill_follow("2027-01-07", db=self.log_db, daily_db=self.p["daily"])
        self.assertEqual(n, 1)                                                   # 밥은 일봉 없음 → 건너뜀
        c = sqlite3.connect(self.log_db)
        r = c.execute("SELECT action, price, close0, d1, d5, d10 FROM follow WHERE code='000010'").fetchone()
        self.assertEqual(r[0], "buy"); self.assertEqual(r[1], 9900)              # 종목별 마지막 판정
        self.assertAlmostEqual(r[2], 1.01, places=2)                             # 10000/9900
        self.assertAlmostEqual(r[3], 2.02, places=2)                             # 10100/9900
        self.assertAlmostEqual(r[4], 6.06, places=2)                             # 5거래일 뒤 10500
        self.assertIsNone(r[5])                                                  # 10거래일은 아직

if __name__ == "__main__":
    unittest.main()
