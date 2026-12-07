"""라이브 녹화 공용 — 압축·--no-part 옵션, 끊기면 남은 시간 이어 받기, 조각 이어 붙이기 (2026-12-08 아라 검토 1)."""
import datetime
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "intelligence"))
import live_record as L  # noqa: E402


class T(unittest.TestCase):
    def test_resume_and_options(self):
        d = tempfile.mkdtemp()
        out = os.path.join(d, "x.mp4")
        clock = {"t": datetime.datetime(2026, 12, 8, 7, 50)}
        until = datetime.datetime(2026, 12, 8, 8, 50)
        cmds = []

        def run(cmd, **k):
            cmds.append(cmd)
            path = cmd[cmd.index("-o") + 1]
            with open(path, "wb") as f:
                f.write(b"x" * 2_000_000)
            clock["t"] += datetime.timedelta(minutes=20 if len(cmds) == 1 else 41)   # 첫 번째는 20분 만에 끊김
            return type("R", (), {"returncode": 1 if len(cmds) == 1 else 0})()
        L.time.sleep = lambda s: None
        old = L._concat
        L._concat = lambda pieces, o: (open(o, "wb").write(b"".join(open(p, "rb").read() for p in pieces)) > 0)
        try:
            ok = L.record("u", "f", out, until, now=lambda: clock["t"], run=run, log=lambda m: None)
        finally:
            L._concat = old
        self.assertTrue(ok)
        self.assertEqual(len(cmds), 2)                                   # 끊긴 뒤 한 번 더
        self.assertIn("--no-part", cmds[0]); self.assertIn("Accept-Encoding:gzip", cmds[0])
        self.assertIn("ffmpeg_i:-t 3600", cmds[0]); self.assertIn("ffmpeg_i:-t 2400", cmds[1])   # 남은 40분만
        self.assertEqual(os.path.getsize(out), 4_000_000)                # 두 조각 이어 붙임
        self.assertFalse([f for f in os.listdir(d) if ".p" in f])        # 조각 정리

    def test_nothing(self):
        d = tempfile.mkdtemp()
        clock = {"t": datetime.datetime(2026, 12, 8, 8, 49, 50)}
        self.assertFalse(L.record("u", "f", os.path.join(d, "x"), datetime.datetime(2026, 12, 8, 8, 50),
                                  now=lambda: clock["t"], run=None, log=lambda m: None))


if __name__ == "__main__":
    unittest.main()
