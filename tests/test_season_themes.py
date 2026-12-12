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


    def test_2026(self):                       # ★ 12-12 2026판: 12달 · 등급 3종 · 관심그룹 이름이 실제 그룹
        import json
        import os
        path = os.path.join(os.path.dirname(S.__file__), "kr_heatmap_groups.json")   # 관심그룹 캐시(서버에만 있음)
        groups = set(json.load(open(path, encoding="utf-8")).get("groups", {})) if os.path.exists(path) else set()
        self.assertEqual(sorted(S.SEASON_2026), list(range(1, 13)))
        for m, (season, events, rows) in S.SEASON_2026.items():
            self.assertTrue(events and rows, m)
            for g, t, gr, st, nt in rows:
                self.assertIn(g, S.GRADE_ICON)
                self.assertTrue(st, t)
                for x in gr:
                    if groups:
                        self.assertIn(x, groups, f"{m}월 {t} {x}")
        d = S.month_2026(12)
        self.assertEqual(d["themes"][0]["icon"], "🔥")

    def test_calendar_page_has_season_card(self):    # ★ 12-12 달력 화면에 '이달의 단골 테마' 카드
        import os
        import sys
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "interface"))
        import calendar_view
        self.assertIn('id="season"', calendar_view.HTML)
        self.assertIn("season(m+1)", calendar_view.HTML)

if __name__ == "__main__":
    unittest.main()
