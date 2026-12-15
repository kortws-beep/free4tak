"""★ 12-15 💎 적정주가 3눈금 — S-RIM 단위·배수 보정(🔺 구간 가산 안 함)·딱지·업종 중앙값·저장(아침 원본 안 덮음)·후보 화면 데이터."""
import json
import os
import sqlite3
import sys
import tempfile
import unittest

_B = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for d in ("interface", "intelligence", "core"):
    sys.path.insert(0, os.path.join(_B, d))
import fair_value as F  # noqa: E402


def annual(op, roe, debt=50, bps=10000, cons_op=None, cons_roe=None):
    keys = [("202312", "N"), ("202412", "N"), ("202512", "N"), ("202612", "Y")]
    col = lambda vals: {k: {"value": "-" if v is None else str(v)} for (k, _), v in zip(keys, vals)}  # noqa: E731
    return {"financeInfo": {"trTitleList": [{"key": k, "isConsensus": c} for k, c in keys], "rowList": [
        {"title": "영업이익", "columns": col(op + [cons_op])},
        {"title": "ROE", "columns": col(roe + [cons_roe])},
        {"title": "부채비율", "columns": col([debt, debt, debt, None])},
        {"title": "BPS", "columns": col([bps, bps, bps, None])}]}}


def integ(price, mcap, bps=None, target=None, name="x"):
    t = [{"code": "lastClosePrice", "value": f"{price:,}"}, {"code": "marketValue", "value": mcap}]
    if bps:
        t.append({"code": "bps", "value": f"{bps:,}원"})
    return {"stockName": name, "totalInfos": t,
            "consensusInfo": {"priceTargetMean": f"{target:,}", "createDate": "2026-12-11", "recommMean": "4.00"} if target else None}


class Unit(unittest.TestCase):
    def test_srim_units(self):
        self.assertAlmostEqual(F.srim(10000, 15), 11655.17, places=1)       # 아라 정정: ROE % 숫자 → /100
        self.assertLess(F.srim(10000, 5), 10000)                             # ROE < 9% → BPS 아래
        self.assertIsNone(F.srim(10000, -3)); self.assertIsNone(F.srim(0, 10))

    def test_mcap(self):
        self.assertEqual(F.mcap_eok("1,024조 2,680억"), 10242680)
        self.assertEqual(F.mcap_eok("1,849억"), 1849); self.assertIsNone(F.mcap_eok("N/A"))

    def test_adj_mult(self):
        self.assertEqual(F.adj_mult(10, 150), (10, "🔺"))                    # 사이클 꼭지 착시 — 가산 안 함
        self.assertEqual(F.adj_mult(10, 50), (12.0, "×1.2"))
        self.assertEqual(F.adj_mult(10, -30), (8.0, "×0.8"))
        self.assertEqual(F.adj_mult(10, None), (10, ""))

    def test_grade(self):
        self.assertEqual(F.grade([30, 25, None]), "🟢 저평가")
        self.assertEqual(F.grade([30, None, None]), "🟡 확인")               # 눈금 하나만 +20%↑
        self.assertEqual(F.grade([-30, None, None]), "🟡 확인")              # 하나만 -20%↓도 단정 안 함
        self.assertEqual(F.grade([None, 5, None]), "🟡 적정")
        self.assertEqual(F.grade([-30, -25, 5]), "🔴 고평가")
        self.assertEqual(F.grade([40, -25, 0]), "🟡 확인")                   # 눈금끼리 엇갈림
        self.assertEqual(F.grade([5, -10, 12]), "🟡 적정")
        self.assertEqual(F.grade([None, None, None]), "⚪ 산출제외")


class Engine(unittest.TestCase):
    def test_parse_evaluate(self):
        p = F.parse(annual([100, 120, 150], [10, 12, 14], cons_op=330, cons_roe=20), {}, integ(10000, "1,000억", bps=8000, target=15000))
        self.assertEqual((p["op_base"], round(p["op_yoy"]), p["roe"], p["roe_src"]), (330, 120, 20, "올해 추정"))
        self.assertEqual((p["price"], p["mcap"], p["bps"], p["target"]), (10000, 1000, 8000, 15000))
        r = F.evaluate("000001", p, ["반도체_소재부품"], {"반도체_소재부품": (10.0, 6)})
        self.assertEqual(r["op_mult"], 10.0)                                 # +120% → 가산 안 함
        self.assertEqual(r["fv_op"], 33000)                                  # 10000 × 330×10 / 1000
        self.assertIn("🔺 이익 급증", r["flags"])
        self.assertEqual(r["gap_cons"], 50.0)
        q = F.parse(annual([100, 100, 100], [6, 8, 10]), {}, integ(5000, "500억", target=None))
        self.assertAlmostEqual(q["roe"], (6 * 1 + 8 * 2 + 10 * 3) / 6)          # 3:2:1 가중
        h = F.evaluate("000002", q, ["지주사"], {})
        self.assertIsNone(h["fv_op"]); self.assertIn("🏛️ 지주사", h["flags"]); self.assertIsNone(h["fv_cons"])
        d = F.evaluate("000003", F.parse(annual([100, 100, 100], [10, 10, 10], debt=250), {}, integ(5000, "500억")), ["조선"], {})
        self.assertIn("⚠️ 부채", d["flags"]); self.assertEqual(d["mult_basis"], "업종 기본 배수"); self.assertEqual(d["op_mult"], 7.0)

    def test_batch_group_median_and_keep_am(self):
        grp = {"new": [["000010", "a"]], "반도체_소재부품": [[f"0000{i:02d}", f"s{i}"] for i in range(10, 16)]}
        F._groups, old_pick, old_s7 = (lambda: grp), F._pick_codes, F._s7
        F._pick_codes = lambda: []
        F._s7 = lambda: set()
        mcaps = {f"0000{i:02d}": f"{(i - 8) * 100}억" for i in range(10, 16)}      # 시총 200~700억, 영업이익 20 → 10~35배

        def get(url):
            code = url.split("/stock/")[1].split("/")[0]
            if url.endswith("integration"):
                return integ(10000, mcaps[code], bps=9000, name=code)
            if url.endswith("annual"):
                return annual([20, 20, 20], [12, 12, 12])
            return {}
        db = os.path.join(tempfile.mkdtemp(), "f.db")
        try:
            r = F.run_batch("2026-12-15", get=get, db=db, pause=0)
            self.assertEqual(r, {"n": 6, "groups": 1, "bias": {}})              # 6종목뿐이라 눈금 보정 없음(30개↑만)
            c = sqlite3.connect(db)
            m = c.execute("SELECT mult, n FROM group_mult WHERE grp='반도체_소재부품'").fetchone()
            self.assertEqual(m, (22.5, 6))                                    # 10·15·20·25·30·35 중앙값
            self.assertEqual(c.execute("SELECT COUNT(*) FROM fair_value_daily WHERE src='am'").fetchone()[0], 6)
            F.run_batch("2026-12-15", get=get, db=db, pause=0, src="eod")
            self.assertEqual(c.execute("SELECT COUNT(*) FROM fair_value_daily WHERE src='eod'").fetchone()[0], 0)   # 아침 원본 안 덮음
            self.assertEqual(F.one("000010", "2026-12-15", get=get, db=db)["src"], "am")
            self.assertEqual(F.many(["000011", "999999"], "2026-12-16", db=db)["000011"]["date"], "2026-12-15")   # 최근 5일 안
        finally:
            F._groups = lambda: json.load(open(os.path.join(_B, "intelligence", "kr_heatmap_groups.json"))).get("groups", {})
            F._pick_codes = old_pick
            F._s7 = old_s7


    def test_big_cap_and_eod_fill(self):                  # ★ 12-15 아라 검토 ①② — 대형주 배수 · 봇 자기 장부에서 오늘 매수
        p = F.parse(annual([100, 200, 300], [10, 10, 10], cons_op=3000, cons_roe=30), {}, integ(175500, "1,024조 2,680억", bps=90000))
        r = F.evaluate("005930", p, ["new", "반도체_후공정테스트"], {"반도체_후공정테스트": (14.4, 10)})
        self.assertEqual((r["op_mult"], r["mult_basis"]), (10.0, "대형주 기본 배수"))
        self.assertTrue(F.is_big("999999", 250000)); self.assertFalse(F.is_big("999999", 9000))
        d = tempfile.mkdtemp()
        for f, code in (("sbot_trade_history.db", "000020"), ("daybot_trade_history.db", "000021")):
            c = sqlite3.connect(os.path.join(d, f))
            c.execute("CREATE TABLE trades (code TEXT, buy_time TEXT)")
            c.execute("INSERT INTO trades VALUES (?, '2026-12-15T09:47:03')", (code,))
            c.execute("INSERT INTO trades VALUES ('000099', '2026-12-14T09:47:03')")
            c.commit(); c.close()
        old = F._BASE
        F._BASE = d
        try:
            get = lambda url: integ(5000, "500억") if url.endswith("integration") else annual([10, 10, 10], [10, 10, 10])  # noqa: E731
            db = os.path.join(d, "f.db")
            self.assertEqual(F.eod_fill("2026-12-15", get=get, db=db), 2)
            self.assertEqual({r["src"] for r in F.many(["000020", "000021"], "2026-12-15", db).values()}, {"eod"})
            self.assertEqual(F.eod_fill("2026-12-15", get=get, db=db), 0)                       # 두 번 돌아도 그대로
        finally:
            F._BASE = old

    def test_bias(self):                                  # ★ 12-15 대장 'S-RIM 괴리감' — 눈금별 그날 중앙값 대비로 딱지
        r = F.apply_bias({"gap_op": 0.0, "gap_srim": -28.0, "gap_cons": 52.0}, {"op": 0.0, "srim": -28.0, "cons": 52.0})
        self.assertEqual((r["rel_srim"], r["rel_cons"], r["gap_med"], r["grade"]), (0.0, 0.0, 0.0, "🟡 적정"))
        r = F.apply_bias({"gap_op": 30.0, "gap_srim": -5.0, "gap_cons": None}, {"op": 0.0, "srim": -28.0})
        self.assertEqual((r["rel_srim"], r["grade"]), (23.0, "🟢 저평가"))     # S-RIM -5%는 평소(-28%)보다 23%p 쌈
        db = os.path.join(tempfile.mkdtemp(), "b.db")
        c = F._conn(db)
        rows = [{"code": f"{i:06d}", "gap_op": float(i), "gap_srim": float(i) - 30, "gap_cons": None} for i in range(40)]
        F._save(c, "2026-12-15", rows, "am"); c.commit(); c.close()
        bias = F.rebias("2026-12-15", db)
        self.assertEqual(bias, {"op": 19.5, "srim": -10.5})                  # 30개 넘는 눈금만, 목표가 없음은 보정 안 함
        self.assertEqual(F.many(["000039"], "2026-12-15", db)["000039"]["rel_op"], 19.5)


class Screens(unittest.TestCase):
    def test_picks_extra_public_only(self):
        try:
            import dashboard as D
            import guest_dashboard as G
            import guest_view
            import fv_card
        except Exception as e:
            self.skipTest(str(e))
        d = tempfile.mkdtemp()
        led, fvdb = os.path.join(d, "l.db"), os.path.join(d, "f.db")
        c = sqlite3.connect(led)
        c.execute("CREATE TABLE manual_feature (row_no INTEGER PRIMARY KEY, date TEXT, session TEXT, name TEXT, code TEXT, "
                  "value_mil REAL, pct REAL, reason TEXT, target TEXT, source TEXT)")
        c.execute("INSERT INTO manual_feature VALUES (1,'2026-12-14','정규장','하이스틸','071090',NULL,NULL,"
                  "'1,780억 공급계약 체결에 급등 ▷HISTEEL PIPE와 계약',NULL,'대장 키움 인포스탁 붙여넣기')")
        c.commit(); c.close()
        fc = F._conn(fvdb)
        row = F.evaluate("071090", F.parse(annual([100, 100, 100], [10, 10, 10]), {}, integ(5000, "500억")), ["철강"], {})
        F._save(fc, "2026-12-15", [row], "am"); fc.commit(); fc.close()
        x = D.picks_extra_data(["071090", "000000"], "2026-12-15", ledger_db=led, fv_db=fvdb)
        self.assertEqual(list(x), ["071090"])
        self.assertEqual(x["071090"]["feat"][0]["head"], "1,780억 공급계약 체결에 급등")
        txt = json.dumps(x, ensure_ascii=False)
        for w in ("대장", "보유", "리나", "\"src\"", "updated_at"):
            self.assertNotIn(w, txt)
        page = fv_card.inject(guest_view.HTML)
        self.assertIn("api/picks_extra", page)
        for w in ("대장", "리나"):
            self.assertNotIn(w, fv_card.EXTRA_JS + fv_card.CSS)
        G._H.pop("extra", None)
        self.assertEqual(G.app.test_client().get("/api/picks_extra", environ_base={"REMOTE_ADDR": "100.100.1.1"}).status_code, 404)


if __name__ == "__main__":
    unittest.main()
