"""★ 12-10 세이브 장전 PDF '이번 주 핵심 일정' 그림 → 달력(글자층은 7월 그대로라 그림으로 읽음)."""
import os
import sys
import unittest

_B = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for d in ("intelligence", "core"):
    sys.path.insert(0, os.path.join(_B, d))
import event_hub as E  # noqa: E402


class T(unittest.TestCase):
    def test_items(self):
        js = {"start": "2026.12.07", "end": "2026.12.11", "items": [
            {"kind": "실적", "title": "브로드컴", "date": "12.10", "time": "06:15", "stars": 0},
            {"kind": "금리", "title": "캐나다", "date": "12.09", "time": "23:45", "stars": 3},
            {"kind": "경제지표", "title": "11월 CPI 상승률", "date": None, "dow": "목", "time": None, "stars": 3},
            {"kind": "이벤트", "title": "바클레이스 테크놀로지 컨퍼런스", "dow": "수~목"},
            {"kind": "뭔지모름", "title": "x", "date": "12.08"},
            {"kind": "실적", "title": "", "date": "12.08"}]}
        r = E.weekly_items(js)
        self.assertIn(("2026-12-10", "06:15", "실적", "브로드컴", 0), r)
        self.assertIn(("2026-12-09", "23:45", "통화정책", "캐나다 기준금리 결정", 3), r)
        self.assertIn(("2026-12-10", "", "경제지표", "11월 CPI 상승률", 3), r)        # 요일 '목' → 12-10
        self.assertIn(("2026-12-09", "", "기타", "바클레이스 테크놀로지 컨퍼런스", 0), r)
        self.assertEqual(len(r), 4)
        self.assertEqual(E.weekly_items({"start": "2026.12.28", "items": [{"kind": "실적", "title": "A", "date": "01.02"}]})[0][0],
                         "2027-01-02")                                                  # 해 넘김
        self.assertEqual(E.weekly_items({"start": "??"}), [])


if __name__ == "__main__":
    unittest.main()
