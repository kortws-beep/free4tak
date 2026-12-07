"""MTN 아침 화면 — 요약(광고 뺌·같은 표 한 번·🆕 표시)과 저장 (2026-12-06)."""
import os
import sys
import tempfile
import unittest

from _helpers import stub

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "intelligence"))
stub("kr_heatmap", load_groups=lambda: {"전력": [("1", "효성중공업"), ("2", "대원전선")]})
import mtn_video_capture as M  # noqa: E402

M._names = lambda: {"효성중공업": "1", "대원전선": "2", "산일전기": "3", "일진전기": "4"}
T = {"kind": "표", "title": "BAAJA 효과", "theme_table": True,
     "items": [{"name": "효성중공업", "group": "변압기"}, {"name": "대원전선", "group": "케이블"},
               {"name": "산일전기", "group": "부스덕트"}, {"name": "일진전기", "group": "부스덕트"}]}
RES = {"day": "20261204", "frames": 4, "input_tokens": 0, "output_tokens": 0,
       "items": [dict(T, file="f1"), dict(T, file="f2", title="BAAJA 효과(2)"), {"file": "f3", "kind": "광고"},
                 {"file": "f4", "kind": "표", "title": "코스피 시총 상위", "items": [{"name": "삼성전자", "value": "1"}]}]}


class T_(unittest.TestCase):
    def test_summary(self):
        s = M.summary(RES, ask=lambda p: "")                  # 하이쿠 정리 실패 → 화면 제목 목록
        self.assertIn("광고 1", s)
        self.assertEqual(s.count("📚 **"), 1)                  # 같은 표 두 장면 → 한 번
        self.assertIn("**산일전기**🆕", s); self.assertNotIn("효성중공업**🆕", s)
        self.assertIn("🆕 = 우리 관심그룹에 없는 종목 2개", s)
        self.assertIn("· 부스덕트: **산일전기**🆕, **일진전기**🆕", s)     # 분야마다 한 줄
        self.assertIn("코스피 시총 상위", s)

    def test_digest(self):
        got = {}

        def ask(p):
            got["p"] = p
            return "🔥 오늘 화면의 화두: 보안"
        s = M.summary(RES, ask=ask)
        self.assertIn("🔥 오늘 화면의 화두: 보안", s)
        self.assertNotIn("• 코스피 시총 상위", s)              # 정리가 되면 제목 목록 대신
        self.assertIn("코스피 시총 상위", got["p"])

    def test_fix_name(self):
        """★ 12-08 아라 검토 5 — 띄어쓰기만 다른 이름도 묶음 표에 들어감."""
        self.assertEqual(M._fix_name("산일 전기", {"산일전기": "3"}), "산일전기")
        self.assertEqual(M._fix_name("효성중공업", {"효성중공업": "1"}), "효성중공업")

    def test_save(self):
        db = os.path.join(tempfile.mkdtemp(), "s.db")
        self.assertEqual(M.save_db(RES, db), 8)
        import sqlite3
        c = sqlite3.connect(db)
        self.assertEqual(c.execute("SELECT count(*) FROM theme_lists WHERE in_groups=0").fetchone()[0], 4)   # 제목이 다른 두 장면은 따로 저장(표당 2종목 🆕)


if __name__ == "__main__":
    unittest.main()
