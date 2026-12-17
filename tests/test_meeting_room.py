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

    def test_clear_room_archives_and_resets(self):
        with tempfile.TemporaryDirectory() as td:
            mp = os.path.join(td, "01_회의실.md")
            M.append_message("대장", "마무리된 안건", "@누리 @아라",
                             path=mp, now=datetime.datetime(2026, 12, 18, 6, 0))
            res = M.clear_room(path=mp, now=datetime.datetime(2026, 12, 18, 6, 1))
            self.assertTrue(res["ok"])
            self.assertEqual(res["cleared"], 1)
            self.assertEqual(res["archived"], "01_회의실_2026-12-18_0601.md")

            arch_file = os.path.join(td, "archive", res["archived"])
            self.assertTrue(os.path.exists(arch_file))
            with open(arch_file, "r", encoding="utf-8") as f:
                self.assertIn("마무리된 안건", f.read())

            room = M.read_room(limit=10, path=mp)
            self.assertEqual(room["total"], 0)

            res2 = M.clear_room(path=mp, now=datetime.datetime(2026, 12, 18, 6, 1))
            self.assertTrue(res2["ok"])
            self.assertEqual(res2["cleared"], 0)

    def test_routes_pin_and_guest(self):
        """★ 누리: 읽기·쓰기 모두 PIN, 손님 화면(:5100)엔 없음."""
        sys.path.insert(0, os.path.join(_ROOT, "core"))
        sys.path.insert(0, os.path.join(_ROOT, "intelligence"))
        try:
            import dashboard as D
            import guest_dashboard as G
        except Exception as e:
            self.skipTest(str(e))
        old = (M.MEETING_FILE, os.environ.get("DASHBOARD_PIN"))
        with tempfile.TemporaryDirectory() as td:
            M.MEETING_FILE = os.path.join(td, "01_회의실.md")
            os.environ["DASHBOARD_PIN"] = "4321"
            try:
                c = D.app.test_client()
                self.assertEqual(c.get("/meeting").status_code, 200)
                self.assertFalse(c.post("/api/meeting", json={}).get_json()["ok"])
                self.assertFalse(c.post("/api/meeting/post", json={"body": "x"}).get_json()["ok"])
                self.assertTrue(c.post("/api/meeting/post", json={"pin": "4321", "body": "안건"}).get_json()["ok"])
                r = c.post("/api/meeting", json={"pin": "4321"}).get_json()
                self.assertEqual((r["ok"], r["total"]), (True, 1))
                self.assertFalse(c.post("/api/meeting/clear", json={}).get_json()["ok"])
                cl = c.post("/api/meeting/clear", json={"pin": "4321"}).get_json()
                self.assertEqual((cl["ok"], cl["cleared"]), (True, 1))
                r2 = c.post("/api/meeting", json={"pin": "4321"}).get_json()
                self.assertEqual((r2["ok"], r2["total"]), (True, 0))
            finally:
                M.MEETING_FILE = old[0]
                if old[1] is None:
                    os.environ.pop("DASHBOARD_PIN", None)
                else:
                    os.environ["DASHBOARD_PIN"] = old[1]
        g = G.app.test_client()
        for path in ("/meeting", "/api/meeting"):
            self.assertEqual(g.get(path, environ_base={"REMOTE_ADDR": "100.100.1.1"}).status_code, 404)


if __name__ == "__main__":
    unittest.main()
