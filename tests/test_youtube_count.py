"""유튜브 추천 횟수 — 2일 안 같은 전문가·다른 방송 같은 종목은 한 번만 (2026-12-05, 대장)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "core"))
import youtube_count as Y  # noqa: E402

MTN, MK = "MTN 머니투데이방송", "매일경제TV"


class T(unittest.TestCase):
    def test_norm(self):
        self.assertEqual(Y.norm_expert("이권희 대표"), "이권희")
        self.assertEqual(Y.norm_expert("이권희대표님"), "이권희")
        self.assertEqual(Y.norm_expert("모름"), "")
        self.assertEqual(Y.norm_expert(""), "")
        self.assertEqual(Y.norm_expert("Kim"), "")

    def test_same_expert_other_channel_within_2days(self):
        rows = [("2026-12-01", MTN, "홍길동"), ("2026-12-02", MK, "홍길동 대표")]
        self.assertEqual(len(Y.counted(rows)), 1)

    def test_after_2days_counts(self):
        rows = [("2026-12-01", MTN, "홍길동"), ("2026-12-04", MK, "홍길동")]
        self.assertEqual(len(Y.counted(rows)), 2)

    def test_different_expert_or_unknown_counts(self):
        rows = [("2026-12-01", MTN, "홍길동"), ("2026-12-01", MK, "김철수"), ("2026-12-02", MK, "")]
        self.assertEqual(len(Y.counted(rows)), 3)

    def test_same_channel_not_merged(self):
        # 대장 규칙은 '다른 방송' — 같은 채널 다른 날은 그대로 셈
        rows = [("2026-12-01", MTN, "홍길동"), ("2026-12-02", MTN, "홍길동")]
        self.assertEqual(len(Y.counted(rows)), 2)



class ExpertFix(unittest.TestCase):              # ★ 12-21 대장 "이창왕이 아니라 이창원"
    def test_fix(self):
        self.assertEqual(Y.fix_expert("이창왕 대표"), "이창원 대표")
        self.assertEqual(Y.norm_expert("이창왕대표님"), "이창원")


if __name__ == "__main__":
    unittest.main()
