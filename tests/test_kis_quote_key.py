"""시세 전용 한투 키(KisAPI.for_quotes) — 키 있으면 따로·토큰 캐시 파일 분리, 없으면 1번 키 (2026-12-04)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "core"))
import kis_api as K  # noqa: E402


class T(unittest.TestCase):
    def setUp(self):
        self._issue = K.KisAPI._issue_token
        K.KisAPI._issue_token = lambda self: "TOKEN"
        self._env = {k: os.environ.get(k) for k in ("KIS_QUOTE_APPKEY", "KIS_QUOTE_SECRET", "KIS_APPKEY", "KIS_CANO")}

    def tearDown(self):
        K.KisAPI._issue_token = self._issue
        for k, v in self._env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def test_quote_key_separate_token_file(self):
        os.environ.update(KIS_QUOTE_APPKEY="QK", KIS_QUOTE_SECRET="QS", KIS_APPKEY="MAIN", KIS_CANO="12345678")
        q = K.KisAPI.for_quotes()
        self.assertEqual(q.appkey, "QK")
        self.assertTrue(q._token_dat_path().endswith("token_quote.dat"))      # 1번 키 파일(token_12345678.dat)과 따로
        self.assertTrue(K.KisAPI()._token_dat_path().endswith("token_12345678.dat"))

    def test_fallback_without_quote_key(self):
        os.environ.pop("KIS_QUOTE_APPKEY", None)
        os.environ["KIS_APPKEY"] = "MAIN"
        self.assertEqual(K.KisAPI.for_quotes().appkey, "MAIN")


if __name__ == "__main__":
    unittest.main()
