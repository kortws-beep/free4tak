"""계좌 목록 한 곳 — 키·이름·글자 (2026-12-07 아라 리나 리뷰)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "core"))
import trade_accounts as T  # noqa: E402


class T_(unittest.TestCase):
    def test_keys(self):
        self.assertEqual([T.wkey("005930", a) for a in T.ORDER], ["005930", "005930@d", "005930@s"])
        self.assertEqual(T.keys_for("005930"), ["005930", "005930@d", "005930@s"])
        self.assertEqual(T.account_of_key("005930@s"), "swing")
        self.assertEqual(T.account_of_key("005930"), "kiwoom")
        self.assertEqual(T.account_of_key("x", {"account": "daybot"}), "daybot")
        self.assertEqual(T.label("swing"), "스윙")
        self.assertIsNone(T.kis_for("kiwoom"))


if __name__ == "__main__":
    unittest.main()
