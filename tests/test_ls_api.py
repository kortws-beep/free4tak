"""★ 12-29 LS 읽기 전용 연결 — 주문·계좌 경로 차단 · 다음 장 헤더(tr_cont=Y) · 토큰 파일 공유(네트워크 X, 가짜 응답)."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "core"))
import ls_api as L  # noqa: E402


class R:
    def __init__(self, js, headers=None, code=200):
        self.js, self.headers, self.status_code, self.text = js, headers or {}, code, ""
    def json(self):
        return self.js


class T(unittest.TestCase):
    def setUp(self):
        d = tempfile.mkdtemp()
        self.old = (L.TOKEN_FILE, L.RATE_FILE, L.requests.post)
        L.TOKEN_FILE, L.RATE_FILE = os.path.join(d, "tok.json"), os.path.join(d, "rate.ts")
        self.sent = []

        def post(url, **k):
            self.sent.append((url, k.get("headers", {}), k.get("json") or k.get("data")))
            if url.endswith("/oauth2/token"):
                return R({"access_token": "TOK", "expires_in": 80000})
            idx = (k.get("json") or {}).get("t1441InBlock", {}).get("idx", 0)
            rows = [{"shcode": f"{idx + i:06d}", "hname": "x", "diff": "1"} for i in range(2)] if idx < 4 else []
            return R({"rsp_cd": "00000", "t1441OutBlock": {"idx": idx + 2}, "t1441OutBlock1": rows},
                     {"tr_cont": "Y", "tr_cont_key": "0"})
        L.requests.post = post

    def tearDown(self):
        L.TOKEN_FILE, L.RATE_FILE, L.requests.post = self.old

    def test_forbidden(self):
        with self.assertRaises(PermissionError):
            L.LSApi(gap=0, appkey="a", secret="b").tr("/stock/order", "CSPAT00601", {})

    def test_paging_and_shared_token(self):
        a = L.LSApi(gap=0, appkey="a", secret="b")
        rows = a.rise_top("U", 5)
        self.assertEqual([r["shcode"] for r in rows], ["000000", "000001", "000002", "000003"])
        conts = [h.get("tr_cont") for u, h, _ in self.sent if u.endswith("high-item")]
        self.assertEqual(conts[0], "N")
        self.assertTrue(all(x == "Y" for x in conts[1:]))                # 두 번째 장부터 tr_cont=Y
        b = L.LSApi(gap=0, appkey="a", secret="b")                      # 다른 객체(다른 프로세스 흉내)도 파일 토큰 씀
        b.price("005930")
        self.assertEqual(sum(1 for u, _h, _b in self.sent if u.endswith("/oauth2/token")), 1)
        self.assertEqual(oct(os.stat(L.TOKEN_FILE).st_mode)[-3:], "600")


if __name__ == "__main__":
    unittest.main()
