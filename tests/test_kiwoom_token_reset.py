"""★ 12-10 키움 토큰 초기화가 프로세스 공유본(_SHARED_TOKEN)까지 지우는지 + 테마 API 토큰 오류 1회 재시도."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "core"))
try:
    import kiwoom_api as K
except Exception:
    K = None


@unittest.skipIf(K is None, "kiwoom_api 못 불러옴")
class T(unittest.TestCase):
    def test_reset_clears_shared(self):
        a = K.KiwoomAPI.__new__(K.KiwoomAPI)
        a.appkey, a.secretkey, a.token, a.token_at = "AK", "SK", "OLD", 1.0
        K._SHARED_TOKEN["AK"] = ("OLD", 1.0)
        a.reset_token()
        self.assertNotIn("AK", K._SHARED_TOKEN)
        self.assertEqual(a.token, "")
        K._SHARED_TOKEN["AK"] = ("NEWER", 2.0)            # 다른 객체가 이미 새로 받아 둔 건 안 지움
        a.token = "OLD"
        a.reset_token()
        self.assertIn("AK", K._SHARED_TOKEN)
        K._SHARED_TOKEN.pop("AK", None)

    def test_theme_retry_once(self):
        a = K.KiwoomAPI.__new__(K.KiwoomAPI)
        a.appkey, a.secretkey, a.token, a.token_at, a.enabled = "AK2", "SK", "T", 9e18, True
        calls = []
        tokens = iter(["T", "T2"])
        a.get_token = lambda: next(tokens, "T2")

        class R:
            def __init__(self, js): self.js = js
            def json(self): return self.js
        resp = iter([R({"return_code": 3, "return_msg": "[8005:Token이 유효하지 않습니다]"}),
                     R({"return_code": 0, "thema_grp": [{"thema_nm": "로봇", "thema_grp_cd": "1", "flu_rt": "3"}]})])
        old = K.requests.post
        K.requests.post = lambda *x, **k: calls.append(1) or next(resp)
        try:
            r = a.get_theme_top(5)
        finally:
            K.requests.post = old
        self.assertEqual(len(calls), 2); self.assertEqual(r[0]["thema_nm"], "로봇")
        self.assertFalse(K._token_err({"return_code": 0, "return_msg": "정상"}))


if __name__ == "__main__":
    unittest.main()
