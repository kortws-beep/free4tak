"""★ 12-31 매수 터널 '그림자 판정'(대장 "터널이 쉬고 있어 곤란 — sbot 풀슬롯") — 칸 없어 못 사는 후보도 판정만 기록.
핵심: 그림자는 '<봇>_shadow'로만 적고 대기 목록(wait_list)엔 절대 안 들어감(들어가면 재시도 루프가 실제로 삼). 진짜 DB 안 씀."""
import os
import sqlite3
import sys
import unittest

_B = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _B)
from test_buy_tunnel import Base, T, at, DAY  # noqa: E402

FULL = {f"00010{i}": {"engine": "swing"} for i in range(4)}            # 데이봇 일반 4칸 꽉


class Shadow(Base):
    def sh(self, hm="1000", code="000010", name="배", quote=None, bot="daybot", **kw):
        kw.setdefault("state", {"weather": {"date": DAY, "state": "보통"}})
        kw.setdefault("seed", 4_000_000)
        kw.setdefault("psbl_cash", 0)
        kw.setdefault("positions", FULL)
        q = quote or {"prev_close": 10000, "volume": 500_000, "ask_rsqn": 3000, "bid_rsqn": 1000}
        return T.shadow(bot, code, name, 10000, "swing", now=at(hm), db=self.log_db, paths=self.p, quote=q, **kw)

    def rows(self):
        c = sqlite3.connect(self.log_db)
        r = c.execute("SELECT bot, code, action, mode, factors FROM tunnel_log ORDER BY ts").fetchall()
        w = c.execute("SELECT COUNT(*) FROM wait_list").fetchone()[0]
        c.close()
        return r, w

    def test_full_slots_still_judged(self):
        self.assertEqual(self.j(positions=FULL, psbl_cash=0)["action"], "skip")        # 진짜 터널은 칸 없음 skip
        r = self.sh()
        self.assertEqual(r["action"], "buy")                                            # 그림자는 끝까지 — 칸 빼면 통과
        self.assertIn("일반 칸", r["factors"]["shadow_slot"])
        rows, w = self.rows()
        self.assertEqual([(x[0], x[2], x[3]) for x in rows], [("daybot_shadow", "buy", "shadow")])
        self.assertEqual(w, 0)

    def test_other_gates_still_apply(self):
        r = self.sh(quote={"prev_close": 9000, "volume": 500_000, "ask_rsqn": 3000, "bid_rsqn": 1000})   # +11% 과열
        self.assertEqual(r["action"], "skip"); self.assertIn("과열", r["why"][0])

    def test_once_per_day(self):
        self.assertIsNotNone(self.sh("1000"))
        self.assertIsNone(self.sh("1030"))                                             # 대기 아니면 하루 한 번
        self.assertFalse(T.shadow_due("daybot", "000010", now=at("1100"), db=self.log_db))
        self.assertTrue(T.shadow_due("daybot", "000020", now=at("1100"), db=self.log_db))

    def test_wait_never_in_wait_list_and_rejudge(self):
        low = {"prev_close": 10000, "volume": 500_000, "ask_rsqn": 500, "bid_rsqn": 1000}   # 잔량비 0.5
        self.assertEqual(self.sh("1000", quote=low)["action"], "wait")
        rows, w = self.rows()
        self.assertEqual(w, 0)                                                          # ★ 재시도 목록에 안 들어감
        self.assertEqual(T.pending("daybot", now=at("1001"), db=self.log_db), [])
        self.assertEqual(T.waited_minutes("daybot", "000010", now=at("1001"), db=self.log_db), 0.0)
        self.assertIsNone(self.sh("1005", quote=low))                                   # 10분 안 = 다시 안 봄
        self.assertEqual(self.sh("1012", quote=low)["action"], "wait")                  # 10분 뒤 다시(12분째 — 아직 30분 전)
        r = self.sh("1031", quote=low)
        self.assertEqual(r["action"], "buy"); self.assertTrue(r["factors"]["hoga_timeout"])   # 31분째 — 실제처럼 잔량비 넘김

    def test_session_only(self):
        self.assertIsNone(self.sh("0850"))
        self.assertIsNone(self.sh("1525"))
        self.assertFalse(os.path.exists(self.log_db))                                   # 장 밖엔 장부도 안 엶

    def test_real_log_untouched_and_summary(self):
        self.sh(bot="sbot", seed=6_000_000, positions={f"A{i}": {"engine": "momentum"} for i in range(6)}, active_reserved=[])
        self.assertEqual(T.rest_buys_today("sbot", now=at("1100"), db=self.log_db), 0)
        s = T.summary(DAY, db=self.log_db)
        self.assertIn("sbot 👻 그림자", s); self.assertIn("1종목", s); self.assertIn("통과 1", s)
        rows, _ = self.rows()
        self.assertTrue(all(x[0].endswith("_shadow") for x in rows))

    def test_bad_input_is_quiet(self):
        self.assertIsNone(T.shadow("daybot", "000010", "배", 10000, "swing", now=at("1000"), db="/nonexistent/x/y.db"))


class BotsWired(unittest.TestCase):
    """봇 쪽 연결: sbot 관찰 기록 뒤 · daybot 칸 없음/방어로 주 슬롯 0일 때 그림자만(주문 함수 안 부름)."""
    def test_wiring_present(self):
        root = os.path.dirname(_B)
        sb = open(os.path.join(root, "bots", "sbot.py"), encoding="utf-8").read()
        db = open(os.path.join(root, "bots", "daybot.py"), encoding="utf-8").read()
        self.assertIn("self._tunnel_shadow(obs)", sb)
        self.assertIn("self._swing_shadow(_c + _m)", db)
        self.assertIn("self._swing_shadow(lst)", db)
        for src, fn in ((sb, "def _tunnel_shadow"), (db, "def _swing_shadow")):
            body = src[src.index(fn):]
            body = body[:body.index("\n    def ", 10)]
            self.assertNotIn("_do_buy", body)                                           # 그림자는 절대 주문 안 함
            self.assertNotIn("buy_tunnel.log(", body)                                   # 진짜 장부·대기 목록 안 씀
            self.assertIn("buy_tunnel.shadow(", body)


if __name__ == "__main__":
    unittest.main()
