"""★ 12-09 큰형님 공유 화면(:5100) — IP 허용 목록·대장 보유 빼기·다른 주소 없음·설명 화면."""
import os
import sys
import tempfile
import types
import unittest

_B = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for d in ("interface", "intelligence", "core"):
    sys.path.insert(0, os.path.join(_B, d))
try:
    import guest_dashboard as G
    import guest_view as V
except Exception as e:                          # flask 없으면 건너뜀
    G = None
    _ERR = str(e)


@unittest.skipIf(G is None, "flask 없음")
class T(unittest.TestCase):
    def setUp(self):
        self.f = os.path.join(tempfile.mkdtemp(), "ips.txt")
        G.IPS_FILE = self.f

    def test_ip_list(self):
        self.assertFalse(G.allowed("8.8.8.8", self.f))
        self.assertEqual(G.add_ip(" 8.8.8.8 ", "큰형님", self.f), "8.8.8.8")
        self.assertTrue(G.allowed("8.8.8.8", self.f))
        self.assertEqual(G.load_ips(self.f), {"8.8.8.8": "큰형님"})
        self.assertTrue(G.allowed("100.81.218.118", self.f))          # Tailscale(대장 미리보기)
        self.assertTrue(G.allowed("127.0.0.1", self.f))
        with self.assertRaises(ValueError):
            G.add_ip("192.168.0.5", "", self.f)                          # 공유기 안쪽 주소는 안 됨
        with self.assertRaises(ValueError):
            G.add_ip("1.2.3", "", self.f)
        self.assertTrue(G.remove_ip("8.8.8.8", self.f))
        self.assertFalse(G.allowed("8.8.8.8", self.f))

    def test_strip_private(self):
        d = {"semi": {"good": [1], "hold": [["삼성전자"]]}, "counter": {"hold": [1], "watch": []},
             "anchor": [{"key": "BE", "name": "블룸에너지", "theme": "직접 장비 공급(대장)", "kr": []}], "date": "x"}
        s = G.strip_private(d)
        self.assertNotIn("hold", s["semi"]); self.assertNotIn("hold", s["counter"])
        self.assertNotIn("theme", s["anchor"][0]); self.assertIn("theme", d["anchor"][0])
        self.assertEqual(s["semi"]["good"], [1]); self.assertIn("hold", d["semi"])        # 원본은 그대로

    def test_gate_and_routes(self):
        sys.modules["morning_picks"] = types.SimpleNamespace(load=lambda: {"semi": {"hold": [["비밀"]], "good": []}})
        c = G.app.test_client()
        self.assertEqual(c.get("/", environ_base={"REMOTE_ADDR": "8.8.4.4"}).status_code, 403)
        ok = {"REMOTE_ADDR": "100.100.1.1"}
        self.assertEqual(c.get("/", environ_base=ok).status_code, 200)
        r = c.get("/api/picks", environ_base=ok)
        self.assertEqual(r.status_code, 200); self.assertNotIn("비밀", r.get_data(as_text=True))
        for path in ("/lina", "/api/bots", "/api/lina", "/api/performance", "/bots"):
            self.assertEqual(c.get(path, environ_base=ok).status_code, 404, path)       # 우리 대시보드 주소는 없음
        # ★ 12-13 세 카드 지금 등락 — 대시보드가 넘겨 준 함수만(안 넘겼으면 404)
        G._H.pop("picks", None)
        self.assertEqual(c.get("/api/picks_live", environ_base=ok).status_code, 404)
        G._H["picks"] = lambda: G.jsonify({"q": {"425420": {"chg": 1.0}}})
        self.assertEqual(c.get("/api/picks_live", environ_base=ok).get_json()["q"]["425420"]["chg"], 1.0)
        G._H.pop("picks", None)

    def test_view_text(self):
        h = V.HTML
        for word in ("내 보유", "리나", "sbot", "daybot", "대장"):
            self.assertNotIn(word, h, word)
        self.assertIn("이게 뭔가요?", h); self.assertIn("매매 신호가 아니에요", h)
        self.assertEqual(h.count('class="refresh"'), 2); self.assertIn("location.reload()", h)    # ★ 12-10 큰 새로 고침 버튼 위·아래
        self.assertIn("api/picks_live", h)
        for el in ("rb", "sm", "ct", "an", "lp", "mk", "sh"):
            self.assertIn(f'id="{el}"', h)


if __name__ == "__main__":
    unittest.main()
