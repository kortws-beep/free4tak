"""★ 12-17 대장 '📋 보유 점검' — 누리+아라 평가 저장·의견 갈림·정리(지우지 않고 기록)·되돌리기 · 화면은 PIN 없으면 데이터 없음 · 손님 화면엔 없음."""
import os
import sys
import tempfile
import unittest

_B = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for d in ("interface", "intelligence", "core"):
    sys.path.insert(0, os.path.join(_B, d))
import holdings_review as H  # noqa: E402

IT = [{"code": "047040", "name": "대우건설", "qty": 155, "avg": 19600, "px": 11210, "base_date": "2026-12-17", "credit": 0,
       "nuri_tag": "보유", "nuri": "증권사·①② 모두 싸다", "ara_tag": "반등 시 정리", "ara": "13,500~15,000원 반등 시 탈출",
       "evidence": {"grade": "🟢 저평가"}},
      {"code": "006910", "name": "보성파워텍", "qty": 600, "avg": 5216, "px": 4620, "base_date": "2026-12-17", "credit": 1,
       "nuri_tag": "정리 후보", "nuri": "감익", "ara_tag": "정리 후보", "ara": "상계 정리 1호", "evidence": {}}]


class T(unittest.TestCase):
    def setUp(self):
        self.db = os.path.join(tempfile.mkdtemp(), "r.db")

    def test_flow(self):
        self.assertEqual(H.upsert(IT, self.db), 2)
        got = {i["name"]: i for i in H.items(db=self.db)}
        self.assertTrue(got["대우건설"]["split"])            # 누리 보유 vs 아라 정리 → 의견 갈림
        self.assertFalse(got["보성파워텍"]["split"])
        self.assertEqual(got["대우건설"]["evidence"]["grade"], "🟢 저평가")
        self.assertTrue(H.done("006910", "5,000원 반등 때 상계 정리", self.db))
        self.assertEqual([i["name"] for i in H.items(db=self.db)], ["대우건설"])            # 화면에서 빠짐
        d = [i for i in H.items(include_done=True, db=self.db) if i["done_at"]]
        self.assertEqual((d[0]["name"], d[0]["done_note"]), ("보성파워텍", "5,000원 반등 때 상계 정리"))   # 기록은 남음
        H.upsert([{**IT[1], "nuri": "다시 분석", "ara_tag": "x", "ara": "x"}], self.db, who="nuri")   # 누리 갱신은 아라 칸·정리 기록 보존
        d = {i["name"]: i for i in H.items(include_done=True, db=self.db)}["보성파워텍"]
        self.assertEqual((d["nuri"], d["ara"], bool(d["done_at"])), ("다시 분석", "상계 정리 1호", True))
        self.assertTrue(H.undo("006910", self.db))
        self.assertEqual(len(H.items(db=self.db)), 2)
        self.assertTrue(H._split("재료·수급", "정리 후보"))      # 💡도 '들고 갈 이유' 쪽
        self.assertFalse(H._split("관찰", "정리 후보"))

    def test_routes(self):
        try:
            import dashboard as D
            import guest_dashboard as G
        except Exception as e:
            self.skipTest(str(e))
        old_db, old_pin = H.DB, os.environ.get("DASHBOARD_PIN")
        H.DB = self.db
        H.upsert(IT, self.db)
        os.environ["DASHBOARD_PIN"] = "4321"
        try:
            c = D.app.test_client()
            page = c.get("/holdings")
            self.assertEqual(page.status_code, 200)
            self.assertNotIn("대우건설", page.get_data(as_text=True))                   # 화면엔 데이터 없음(PIN 뒤에만)
            self.assertFalse(c.post("/api/holdings_review", json={}).get_json()["ok"])
            self.assertFalse(c.post("/api/holdings_review", json={"pin": "0"}).get_json()["ok"])
            r = c.post("/api/holdings_review", json={"pin": "4321"}).get_json()
            self.assertEqual(len(r["items"]), 2)
            self.assertFalse(c.post("/api/holdings_review/done", json={"code": "006910"}).get_json()["ok"])   # PIN 없이 정리 X
            self.assertTrue(c.post("/api/holdings_review/done", json={"pin": "4321", "code": "006910", "note": "n"}).get_json()["ok"])
            r = c.post("/api/holdings_review", json={"pin": "4321"}).get_json()
            self.assertEqual(([i["name"] for i in r["items"]], [d["name"] for d in r["done"]]), (["대우건설"], ["보성파워텍"]))
        finally:
            H.DB = old_db
            if old_pin is None:
                os.environ.pop("DASHBOARD_PIN", None)
            else:
                os.environ["DASHBOARD_PIN"] = old_pin
        g = G.app.test_client()
        ok = {"REMOTE_ADDR": "100.100.1.1"}
        self.assertEqual(g.get("/holdings", environ_base=ok).status_code, 404)        # 손님 화면엔 없음
        self.assertFalse(any("holdings" in str(r) for r in G.app.url_map.iter_rules()))


if __name__ == "__main__":
    unittest.main()
