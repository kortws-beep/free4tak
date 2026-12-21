"""test_work_board.py — 📋 대시보드 홈 좌측 큰 메뉴·우측 진행 중인 작업(interface/work_board.py) 테스트."""
import datetime
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_ROOT, "interface"))

import work_board as W  # noqa: E402

SAMPLE_BOARD = """# 🤝 협업판

## 사용량
| 날짜 | 누리 | 아라 | 메모 |
|---|---|---|---|
| 12-21 | 여유 | 여유 | 유지 테스트 |

## 일감
| # | 일감 | 맡은 이 | 상태 | 잡은 파일 | 결과 파일 · 한 줄 |
|---|---|---|---|---|---|
| 10 | **1차 적용** — 점수 버그 | 누리 | 진행 중 | `bots/sbot.py` | 대기 중 |
| 12 | 교차 검토 | **아라** | ✅ 검토 끝 | — | 이상 없음 |
| 13 | 월간 점검 스크립트 | 아라 | 완료(합치기 대기) | — | 커밋 abc1234 |
| 14 | 시골집 v5 | 아라 | ✅ 완료 | — | 옮김 완료 |

## 합쳐 줘
| 날짜 | 커밋 | 무엇 | 누리 확인 |
|---|---|---|---|
| 12-19 | `abc1234` | 테스트 | 대기 |
"""


class TestWorkBoard(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.td.name, "00_협업판.md")
        with open(self.path, "w", encoding="utf-8") as f:
            f.write(SAMPLE_BOARD)

    def tearDown(self):
        self.td.cleanup()

    def test_parse_and_list_keeps_merge_waiting_active(self):
        res = W.list_tasks(self.path)
        self.assertTrue(res["ok"])
        act_ids = {t["id"] for t in res["active"]}
        done_ids = {t["id"] for t in res["done"]}
        self.assertEqual(act_ids, {"10", "13"})   # '합치기 대기'는 아직 active
        self.assertEqual(done_ids, {"12", "14"})

    def test_done_undo_and_add_preserve_other_sections(self):
        now = datetime.datetime(2026, 12, 21, 16, 0)
        r = W.set_task_status("10", done=True, path=self.path, now=now)
        self.assertTrue(r["ok"])
        self.assertIn("완료", r["status"])
        self.assertIn("10", {t["id"] for t in W.list_tasks(self.path)["done"]})

        r2 = W.set_task_status("10", done=False, path=self.path, now=now)
        self.assertTrue(r2["ok"])
        self.assertIn("10", {t["id"] for t in W.list_tasks(self.path)["active"]})

        r3 = W.add_task("새 작업 | 테스트", owner="대장", path=self.path, now=now)
        self.assertTrue(r3["ok"])
        self.assertEqual(r3["id"], "15")

        raw = open(self.path, encoding="utf-8").read()
        self.assertIn("## 사용량", raw)
        self.assertIn("유지 테스트", raw)
        self.assertIn("## 합쳐 줘", raw)
        self.assertIn("새 작업 / 테스트", raw)   # 파이프 이스케이프

    def test_dashboard_home_and_pin_apis(self):
        import dashboard
        c = dashboard.app.test_client()
        html = c.get("/").get_data(as_text=True)
        self.assertIn("side-nav", html)
        self.assertIn("회의실", html)
        self.assertIn("진행 중인 작업", html)
        self.assertIn("task-pin", html)

        # PIN 없으면 모두 거부
        for ep, payload in (
            ("/api/tasks", {}),
            ("/api/tasks/toggle", {"id": "10", "done": True}),
            ("/api/tasks/add", {"title": "x"}),
        ):
            r = c.post(ep, json=payload).get_json()
            self.assertFalse(r["ok"])

        # PIN 통과 시 임시 협업판에서 조회·완료·추가 정상
        with patch.object(W, "BOARD_FILE", self.path), patch.object(dashboard, "_pin_ok", return_value=True):
            r = c.post("/api/tasks", json={"pin": "1234"}).get_json()
            self.assertTrue(r["ok"])
            self.assertEqual(len(r["active"]), 2)
            r2 = c.post("/api/tasks/toggle", json={"pin": "1234", "id": "10", "done": True}).get_json()
            self.assertTrue(r2["ok"])
            r3 = c.post("/api/tasks/add", json={"pin": "1234", "title": "UI 테스트", "owner": "대장"}).get_json()
            self.assertTrue(r3["ok"])
            self.assertEqual(r3["id"], "15")


if __name__ == "__main__":
    unittest.main()
