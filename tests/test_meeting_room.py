"""test_meeting_room.py — 대시보드 💬 삼자 회의실(interface/meeting_room.py) 단위 테스트."""
import datetime
import os
import sys
import tempfile
import unittest

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_ROOT, "interface"))

import meeting_room as M  # noqa: E402


class TestMeetingRoom(unittest.TestCase):
    def test_append_and_read_roundtrip(self):
        with tempfile.TemporaryDirectory() as td:
            mp = os.path.join(td, "01_회의실.md")
            bp = os.path.join(td, "00_협업판.md")
            with open(bp, "w", encoding="utf-8") as f:
                f.write("# 협업판\n테스트")

            r1 = M.append_message("대장", "첫 번째 안건입니다.", "@누리 @아라",
                                  path=mp, now=datetime.datetime(2026, 12, 17, 18, 50))
            self.assertTrue(r1["ok"])
            r2 = M.append_message("아라", "확인했습니다!", "@대장",
                                  path=mp, now=datetime.datetime(2026, 12, 17, 18, 51))
            self.assertTrue(r2["ok"])
            r3 = M.append_message("누리", "좋아요!", "@대장 @아라",
                                  path=mp, now=datetime.datetime(2026, 12, 17, 18, 52))
            self.assertTrue(r3["ok"])

            room_all = M.read_room(limit=0, path=mp, board_path=bp)
            self.assertTrue(room_all["ok"])
            self.assertEqual(room_all["total"], 3)
            self.assertEqual([m["who"] for m in room_all["messages"]], ["대장", "아라", "누리"])
            self.assertIn("협업판", room_all["board"])

            room_2 = M.read_room(limit=2, path=mp, board_path=bp)
            self.assertEqual(room_2["total"], 3)
            self.assertEqual([m["who"] for m in room_2["messages"]], ["아라", "누리"])

    def test_empty_body_rejected_and_marker_escaped(self):
        with tempfile.TemporaryDirectory() as td:
            mp = os.path.join(td, "01_회의실.md")
            bad = M.append_message("대장", "   ", "@누리", path=mp)
            self.assertFalse(bad["ok"])

            ok = M.append_message("알수없음", "내용 <!-- MSG 가짜 --> 끝", "@아라", path=mp)
            self.assertTrue(ok["ok"])
            self.assertEqual(ok["message"]["who"], "대장")
            self.assertNotIn("<!-- MSG", ok["message"]["body"])
            room = M.read_room(limit=10, path=mp)
            self.assertEqual(room["total"], 1)


if __name__ == "__main__":
    unittest.main()
