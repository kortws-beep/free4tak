"""월간 통합 점검 모델(scripts/monthly_review.py) 단위 시험 — 임시 DB·가짜 점검만 사용."""
import datetime
import json
import os
import sys
import tempfile
import unittest

_B = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_B, "scripts"))
import monthly_review as MR  # noqa: E402


class MonthlyReviewTest(unittest.TestCase):
    def test_standard_contract_and_insufficient_sample(self):
        with tempfile.TemporaryDirectory() as tmp:
            rep = MR.run_review(base=tmp, ym="2026-12", out_dir=tmp, ara_dir=tmp)
            self.assertEqual(len(rep["checks"]), 8)
            req = {"id", "title", "easy", "metrics", "n", "verdict", "signal", "note"}
            for c in rep["checks"]:
                self.assertTrue(req <= set(c.keys()), c.get("id"))
                self.assertEqual(c["verdict"], "표본 부족", c["id"])
                self.assertEqual(c["signal"], "⚪")
            md = MR.render_markdown(rep)
            for sec in ("## A.", "## B.", "## C.", "## D.", "## E.", "## F.", "## G."):
                self.assertIn(sec, md)

    def test_prev_json_two_month_bad_and_trend_arrows(self):
        with tempfile.TemporaryDirectory() as tmp:
            p2 = {
                "month": "2026-10",
                "checks": [{"id": "c1", "verdict": "좋음", "metrics": {"score": 80.0}}],
            }
            p1 = {
                "month": "2026-11",
                "checks": [{"id": "c1", "verdict": "나쁨", "metrics": {"score": 50.0}}],
            }
            with open(os.path.join(tmp, "2026-10_월간통합점검.json"), "w", encoding="utf-8") as f:
                json.dump(p2, f, ensure_ascii=False)
            with open(os.path.join(tmp, "2026-11_월간통합점검.json"), "w", encoding="utf-8") as f:
                json.dump(p1, f, ensure_ascii=False)

            def fake_bad(ctx):
                return MR._make_check(
                    "c1", "가짜 점검", "시험용", {"score": 40.0}, 10, "나쁨", "악화",
                    headline=("score", "점수", "점", "higher_better"),
                )

            rep = MR.run_review(base=tmp, ym="2026-12", out_dir=tmp, ara_dir=tmp, checks=[fake_bad])
            self.assertTrue(rep["checks"][0]["two_month_bad"])
            self.assertEqual(rep["history"]["two_month_bad"], ["가짜 점검"])
            tr = rep["history"]["trends"][0]
            self.assertEqual((tr["m2"], tr["m1"], tr["m0"], tr["arrow"]), (80.0, 50.0, 40.0, "▼"))
            self.assertIn("2달 연속", MR.render_markdown(rep))

    def test_stale_agendas_parser(self):
        with tempfile.TemporaryDirectory() as tmp:
            board = os.path.join(tmp, "00_협업판.md")
            with open(board, "w", encoding="utf-8") as f:
                f.write(
                    "## 일감\n"
                    "| # | 일감 | 맡은 이 | 상태 | 잡은 파일 | 결과 |\n"
                    "|---|---|---|---|---|---|\n"
                    "| 1 | 끝난 일 (12-01) | 아라 | ✅ 끝 | — | ok |\n"
                    "| 2 | 오래된 일 (12-01) | 누리 | 대기 | — | 미룸 |\n"
                    "| 3 | 최근 일 (12-20) | 아라 | 진행중 | — | — |\n"
                    "\n## 합쳐 줘\n"
                )
            res = MR.check_stale_agendas(tmp, today=datetime.date(2026, 12, 22), stale_days=14)
            self.assertEqual(res["open_count"], 2)
            self.assertEqual(len(res["old_items"]), 1)
            self.assertEqual(res["old_items"][0]["id"], "2")
            self.assertEqual(res["old_items"][0]["age_days"], 21)


if __name__ == "__main__":
    unittest.main()
