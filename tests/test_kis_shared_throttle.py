"""★ 12-09 한투 키별 공유 순번표 — 같은 앱키·계좌를 쓰는 여러 프로그램이 같은 초에 부딪히지 않게."""
import os
import subprocess
import sys
import tempfile
import time
import unittest

_B = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_B, "core"))
try:
    import kis_api as K
except Exception as e:          # requests 등 없으면 건너뜀
    K = None


@unittest.skipIf(K is None, "kis_api 못 불러옴")
class T(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        K._SHARED_DIR = self.d

    def test_same_tag_waits(self):
        self.assertEqual(K._shared_wait("x", 0.2), 0.0)
        t = time.time()
        w = K._shared_wait("x", 0.2)
        self.assertGreater(w, 0.1); self.assertGreaterEqual(time.time() - t, 0.1)
        self.assertEqual(K._shared_wait("y", 0.2), 0.0)                 # 다른 키는 안 기다림

    def test_across_processes(self):
        """프로세스 2개가 각 4번씩 → 같은 파일로 줄 서서 7간격 이상 걸림."""
        code = ("import sys,time;sys.path.insert(0,%r);import kis_api as K;K._SHARED_DIR=%r\n"
                "for _ in range(4): K._shared_wait('p', 0.1)") % (os.path.join(_B, "core"), self.d)
        t = time.time()
        ps = [subprocess.Popen([sys.executable, "-c", code]) for _ in range(2)]
        for p in ps:
            p.wait()
        self.assertEqual([p.returncode for p in ps], [0, 0])
        self.assertGreaterEqual(time.time() - t, 0.65)

    def test_which_calls(self):
        seen = []
        old = K._shared_wait
        K._shared_wait = lambda tag, iv: seen.append((tag[0], iv)) or 0.0
        try:
            K._shared_throttle("https://x/uapi/domestic-stock/v1/trading/inquire-balance",
                               {"headers": {"appkey": "AK"}, "params": {"CANO": "123"}}, "GET")
            K._shared_throttle("https://x/uapi/domestic-stock/v1/quotations/inquire-price",
                               {"headers": {"appkey": "AK"}, "params": {}}, "GET")
            K._shared_throttle("https://x/uapi/domestic-stock/v1/trading/order-cash",
                               {"headers": {"appKey": "AK"}, "data": "{}"}, "POST")
        finally:
            K._shared_wait = old
        self.assertEqual(seen, [("k", K.KEY_MIN_INTERVAL), ("a", K.LEDGER_MIN_INTERVAL),
                                ("k", K.KEY_MIN_INTERVAL), ("k", K.KEY_MIN_INTERVAL)])     # 주문은 원장 줄 안 섬

    def test_broken_dir_does_not_block(self):
        K._SHARED_DIR = "/nonexistent/dir"
        self.assertEqual(K._shared_wait("z", 0.2), 0.0)


if __name__ == "__main__":
    unittest.main()
