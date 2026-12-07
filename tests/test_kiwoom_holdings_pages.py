"""키움 잔고 다음 장(연속 조회) — 30줄 넘으면 다음 장까지 읽어야 31번째 종목이 '팔린 걸로' 오해 안 됨 (2026-12-07 온코닉)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "core"))
import kiwoom_api as K  # noqa: E402


def row(code, qty=10):
    return {"stk_cd": "A" + code, "stk_nm": code, "rmnd_qty": str(qty), "trde_able_qty": str(qty), "pur_pric": "1000"}


class T(unittest.TestCase):
    def _api(self, pages):
        a = K.KiwoomAPI.__new__(K.KiwoomAPI)
        calls = []

        def post(path, api_id, body, next_key=None, with_next=False):
            calls.append(next_key)
            res, nk = pages[len(calls) - 1]
            return res, nk
        a._post = post
        return a, calls

    def test_two_pages(self):
        a, calls = self._api([({"return_code": 0, "acnt_evlt_remn_indv_tot": [row(f"{i:06d}") for i in range(30)]}, "K1"),
                              ({"return_code": 0, "acnt_evlt_remn_indv_tot": [row("476060")]}, "")])
        h = a.holdings()
        self.assertEqual(len(h), 31)
        self.assertIn("476060", h)
        self.assertEqual(calls, [None, "K1"])

    def test_error_page_means_unknown(self):
        a, _ = self._api([({"return_code": 0, "acnt_evlt_remn_indv_tot": [row("000001")]}, "K1"),
                          ({"return_code": 5, "return_msg": "한도"}, "")])
        self.assertIsNone(a.holdings())           # 다음 장 실패 → 반쪽 잔고로 판단하지 않게 None(리나는 판단 건너뜀)

    def test_shared_token(self):
        """★ 12-07 아라 리나 리뷰 6 — 새 KiwoomAPI를 만들어도 같은 프로세스면 토큰을 다시 안 받음."""
        n = {"post": 0}
        old = K.requests.post

        class R:
            def json(self):
                return {"token": "T1"}

        def post(*a, **k):
            n["post"] += 1
            return R()
        K.requests.post = post
        K._SHARED_TOKEN.clear()
        try:
            a = K.KiwoomAPI.__new__(K.KiwoomAPI); a.token, a.token_at, a.appkey, a.secretkey = "", 0, "k", "s"
            b = K.KiwoomAPI.__new__(K.KiwoomAPI); b.token, b.token_at, b.appkey, b.secretkey = "", 0, "k", "s"
            self.assertEqual(a.get_token(), "T1")
            self.assertEqual(b.get_token(), "T1")
            self.assertEqual(n["post"], 1)
        finally:
            K.requests.post = old
            K._SHARED_TOKEN.clear()


if __name__ == "__main__":
    unittest.main()
