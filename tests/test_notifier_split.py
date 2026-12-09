"""★ 12-09 notifier — 길면 '잘림'으로 버리지 않고 줄 단위로 나눠 보냄(아라 리나·산야 지도 메모 9)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "interface"))
try:
    import notifier as N
except Exception:
    N = None


@unittest.skipIf(N is None, "notifier 못 불러옴")
class T(unittest.TestCase):
    def test_split(self):
        n = N.Notifier.__new__(N.Notifier)
        n.webhook, n.bot_token, n.channel, n._last_send, n.name = None, "t", "c", 0, "x"
        sent = []
        n._send_bot = lambda m, r: sent.append(m) or True
        N.time.sleep = lambda s: None
        msg = "\n".join(f"{i:03d} " + "가" * 50 for i in range(100))          # 약 5,500자
        self.assertTrue(n.send(msg))
        self.assertGreaterEqual(len(sent), 3)
        self.assertTrue(all(len(m) <= N.DISCORD_MAX_LEN for m in sent))
        self.assertEqual("\n".join(sent), msg)                                  # 하나도 안 버림
        sent.clear()
        n.send("짧음")
        self.assertEqual(sent, ["짧음"])


if __name__ == "__main__":
    unittest.main()
