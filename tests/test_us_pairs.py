"""미국 짝꿍(us_pairs) — 마지막 두 종가 등락·⭐/🔻 기준·분야 평균·같은 미국 날짜만."""
import os
import sys
import unittest

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_ROOT, "intelligence"))
import us_pairs as U  # noqa: E402


def chart(closes, ts0=1763942400):   # 2025-11-24 00:00 UTC 근처, 하루 간격
    return {"chart": {"result": [{"meta": {"gmtoffset": -18000}, "timestamp": [ts0 + 86400 * i + 14 * 3600 for i in range(len(closes))],
                                  "indicators": {"quote": [{"close": closes}]}}]}}


class Pairs(unittest.TestCase):
    def test_mark(self):
        self.assertEqual((U.mark(2.0), U.mark(-2.0), U.mark(1.9), U.mark(None)), ("⭐", "🔻", "", ""))

    def test_last_move(self):
        self.assertIsNone(U.last_move([("d", 1.0)]))
        d, p = U.last_move([("a", 100.0), ("b", 95.0)])
        self.assertEqual(d, "b")
        self.assertAlmostEqual(p, -5.0)

    def test_signals_group_avg(self):
        px = {"NVDA": [100, 90], "MU": [100, 80], "SKHY": [100, 110]}
        def get(url):
            t = url.split("/chart/")[1].split("?")[0]
            return chart(px.get(t, [100, 100]))
        old = U.PAIRS
        U.PAIRS = {"S7 대형주": ["NVDA", "MU", "SKHY"]}
        try:
            s = U.signals(get=get)
        finally:
            U.PAIRS = old
        g = s["groups"]["S7 대형주"]
        self.assertAlmostEqual(g["avg"], -6.67, places=2)
        self.assertEqual(g["mark"], "🔻")
        self.assertTrue(g["reliable"])

    def test_daily_fills_missing_last_close(self):
        c = chart([100.0, None])
        r = c["chart"]["result"][0]
        r["meta"]["regularMarketPrice"] = 90.0
        r["meta"]["regularMarketTime"] = r["timestamp"][-1] + 3600     # 같은 날 장 마감 시각
        rows = U.daily("X", get=lambda url: c)
        self.assertEqual([p for _, p in rows], [100.0, 90.0])
        self.assertAlmostEqual(U.last_move(rows)[1], -10.0)

    def test_pairs_groups_exist_in_reliable(self):
        self.assertTrue(U.RELIABLE <= set(U.PAIRS))




class Anchors(unittest.TestCase):
    def test_bloom_anchor(self):
        # ★ 12-02 대장: 블룸에너지 관련주 = 비나텍·LS ELECTRIC·LS머트리얼즈·코세스(+12-03 한선) — 12-06 서진시스템 뺌
        self.assertEqual([c for c, _ in U.STOCK_ANCHORS["BE"]["kr"]], ["126340", "010120", "417200", "089890", "452280"])
        self.assertEqual(U.anchors_of("089890")[0][:2], ("BE", "블룸에너지"))
        self.assertEqual(U.anchors_of("035720"), [])              # 카카오 — 닻 없음(삼성전자는 12-06 마이크론 닻)
        get = lambda url: {"chart": {"result": [{"timestamp": [1764547200, 1764633600],
                                                  "indicators": {"quote": [{"close": [100.0, 118.0]}]}}]}}
        self.assertIn("+18.00%", U.anchor_report(get=get))
        self.assertIn("오늘 관심: 비나텍", U.anchor_alert(get=get))          # ±5%↑ 날만 알림
        calm = lambda url: {"chart": {"result": [{"timestamp": [1764547200, 1764633600],
                                                   "indicators": {"quote": [{"close": [100.0, 103.0]}]}}]}}
        self.assertEqual(U.anchor_alert(get=calm), "")


class AnchorBoard(unittest.TestCase):
    """12-06 대장: ⚓ 닻 카드 — 아침 한 번 판정, 혼자 기준 닻은 나스닥·반도체(QQQ·SMH) 몫 빼고, DM은 alert 닻(BE)만."""
    def test_board(self):
        moves = {"QQQ": 106.0, "SMH": 106.0, "AMAT": 107.0, "KLAC": 107.0, "LRCX": 107.0}   # 장비 +7%지만 시장도 +6% → 혼자 +1%
        def get(url):
            t = url.split("/chart/")[1].split("?")[0]
            return {"chart": {"result": [{"timestamp": [1764547200, 1764633600],
                                          "indicators": {"quote": [{"close": [100.0, moves.get(t, 110.0)]}]}}]}}
        b = {x["key"]: x for x in U.anchor_board(get=get)}
        self.assertEqual(b["AMAT+KLAC+LRCX"]["sig"], "")             # 혼자 +1% → 조용
        self.assertEqual(b["SKHY"]["sig"], "up")                      # 원래 등락 +10% (혼자 기준 아님)
        self.assertEqual(b["SKHY"]["kr"][0]["hit"], 80)
        self.assertNotIn("SK하이닉스 ADR", U.anchor_alert(get=get))    # 새 닻은 DM 안 함
        self.assertIn("블룸에너지", U.anchor_alert(get=get))


class AnchorExtras(unittest.TestCase):
    """12-06: 닻 '통계 동반' — 여러 닻에 다 걸리는 종목은 🌀(beta), 카드용 종목코드 목록에 같이 들어감."""
    def test_extras(self):
        import json, tempfile, os
        p = os.path.join(tempfile.mkdtemp(), "x.json")
        json.dump({"date": "2026-12-06", "pairs": {k: [{"code": "999999", "name": "고베타", "hit": 70, "close": 3.0, "n": 12}]
                                                   for k in list(U.STOCK_ANCHORS)[:3]}}, open(p, "w"))
        old = U.ANCHOR_EXTRA
        U.ANCHOR_EXTRA = p
        try:
            ex, d = U.anchor_extras(p)
            self.assertEqual(d, "2026-12-06")
            self.assertIn("999999", U.anchor_codes())
            get = lambda url: {"chart": {"result": [{"timestamp": [1764547200, 1764633600],
                                                     "indicators": {"quote": [{"close": [100.0, 101.0]}]}}]}}
            b = [x for x in U.anchor_board(get=get) if x["extra"]]
            self.assertTrue(b and b[0]["extra"][0]["beta"])          # 3개 닻에 다 걸림 → 🌀
        finally:
            U.ANCHOR_EXTRA = old


if __name__ == "__main__":
    unittest.main()
