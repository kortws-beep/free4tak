"""★ 12-22 키움 토큰 무효(8005)면 새로 받아 한 번 더 — 12-22 08:00~08:37 리나 잔고가 재시작 전까지 계속 실패했던 것.
   + 프리장 NXT 지정가 매도(sell_pre) 주문 모양. 진짜 네트워크·주문 없음(requests.post 가짜)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "core"))
import kiwoom_api as K  # noqa: E402


class R:
    def __init__(self, d): self.d, self.headers = d, {}
    def json(self): return self.d


class Fake:
    def __init__(self, bad_first=True):
        self.calls, self.n_tok, self.bad = [], 0, bad_first
    def __call__(self, url, headers=None, json=None, timeout=None):
        if url.endswith("/oauth2/token"):
            self.n_tok += 1
            return R({"token": f"T{self.n_tok}"})
        self.calls.append((url.rsplit("/", 1)[-1], headers["authorization"], json))
        if headers["authorization"] == "Bearer T1" and self.bad:
            return R({"return_code": 3, "return_msg": "인증에 실패했습니다[8005:Token이 유효하지 않습니다]"})
        return R({"return_code": 0, "ord_no": "0001"})


class TokenRetry(unittest.TestCase):
    def setUp(self):
        self._post0 = K.requests.post
        K._SHARED_TOKEN.clear()
        os.environ.setdefault("KIWOOM_APPKEY", "x"); os.environ.setdefault("KIWOOM_SECRETKEY", "y")
    def tearDown(self):
        K.requests.post = self._post0
        K._SHARED_TOKEN.clear()

    def test_retry_once_with_new_token(self):
        f = Fake(); K.requests.post = f
        api = K.KiwoomAPI()
        res = api._post("ordr", "kt10001", {"a": 1})
        self.assertEqual(str(res.get("return_code")), "0")
        self.assertEqual([c[1] for c in f.calls], ["Bearer T1", "Bearer T2"])
        self.assertEqual(f.n_tok, 2)

    def test_sell_pre_nxt_limit(self):
        f = Fake(bad_first=False); K.requests.post = f
        api = K.KiwoomAPI()
        ok, msg = api.sell_pre("111111", 10, credit=4, nx_price=10_600)          # 10원 호가 -2칸 = 10,580
        self.assertTrue(ok)
        kinds = [(c[0], c[2]["dmst_stex_tp"], c[2]["trde_tp"], c[2]["ord_uv"], c[2]["ord_qty"]) for c in f.calls]
        self.assertEqual(kinds, [("crdordr", "NXT", "0", "10580", "4"), ("ordr", "NXT", "0", "10580", "6")])
        self.assertFalse(api.sell_pre("111111", 10, nx_price=0)[0])        # NXT 없는 종목은 주문 안 냄


if __name__ == "__main__":
    unittest.main()
