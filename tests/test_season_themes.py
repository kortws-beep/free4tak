"""12-12 대장 월별 단골 테마 기준판 — 달마다 테마가 THEMES에 다 있고 종목이 비지 않음."""
import unittest

from _helpers import use_temp_cwd

_tmp = use_temp_cwd()
import season_themes as S  # noqa: E402


class T(unittest.TestCase):
    def test_months_complete(self):
        self.assertEqual(sorted(S.MONTHS), list(range(1, 13)))
        for m, (season, ths) in S.MONTHS.items():
            self.assertIn(season, ("봄", "여름", "가을", "겨울"))
            for t in ths:
                self.assertIn(t, S.THEMES, f"{m}월 {t}")
                self.assertTrue(S.THEMES[t])

    def test_month_themes(self):
        self.assertEqual(S.month_themes(12)[0][0], "난방")


if __name__ == "__main__":
    unittest.main()
