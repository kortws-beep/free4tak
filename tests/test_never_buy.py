"""★ 12-16 대장 '유한양행은 아무리 좋아도 사지 말자' — 매수 금지 목록과 sbot·daybot 연결 확인."""
import os
import sys
import unittest

_B = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_B, "core"))
import never_buy  # noqa: E402


class T(unittest.TestCase):
    def test_list(self):
        self.assertIn("유한양행", never_buy.blocked("000100"))
        self.assertIn("유한양행", never_buy.blocked(" 000100 "))
        self.assertEqual(never_buy.blocked("005930"), "")
        self.assertEqual(never_buy.blocked(None), "")

    def test_wired(self):                                   # 두 봇 매수 길에 실제로 걸려 있는지(코드 글자로 확인)
        sb = open(os.path.join(_B, "bots", "sbot.py"), encoding="utf-8").read()
        db = open(os.path.join(_B, "bots", "daybot.py"), encoding="utf-8").read()
        self.assertEqual(sb.count("never_buy.blocked("), 2)  # 후보 단계 + 매수 직전
        self.assertEqual(db.count("never_buy.blocked("), 1)  # 매수 직전
        i = sb.index("def _do_buy(")
        self.assertLess(sb.index("never_buy.blocked(", i), sb.index("self.api.buy(", i))


if __name__ == "__main__":
    unittest.main()
