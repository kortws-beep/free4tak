"""★ 12-31 휴장일 판단 = opnd_yn(주식시장 개장일) — bzdy_yn(은행 영업일)은 12-31도 Y라 봇이 장날로 착각했음."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "core"))
import kis_api as K  # noqa: E402


class R:
    def __init__(self, js): self.js = js
    def json(self): return self.js


class T(unittest.TestCase):
    def _api(self):
        a = K.KisAPI.__new__(K.KisAPI)
        a.base_url, a.token, a.appkey, a.secret = "http://x", "t", "k", "s"
        return a

    def _run(self, out):
        old = K._get
        K._get = lambda *x, **k: R({"output": [out]})
        try:
            return self._api().is_market_open()
        finally:
            K._get = old

    def test_year_end(self):
        self.assertFalse(self._run({"bzdy_yn": "Y", "tr_day_yn": "Y", "opnd_yn": "N"}))   # 12-31 연말 휴장
        self.assertTrue(self._run({"bzdy_yn": "Y", "opnd_yn": "Y"}))                       # 평일
        self.assertFalse(self._run({"bzdy_yn": "N", "opnd_yn": "N"}))                      # 1-1
        self.assertTrue(self._run({"bzdy_yn": "Y"}))                                       # 칸 없으면 예전 칸


if __name__ == "__main__":
    unittest.main()
