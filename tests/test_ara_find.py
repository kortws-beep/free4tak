"""★ 12-16 아라 전용 읽기 도구 — 금지 파일(.env·토큰)은 못 찾고, stock_bot·logs 밖으로 못 빠져나가고, 키 모양은 가림."""
import os
import sys
import tempfile
import unittest

_B = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_B, "scripts"))
import ara_find as A  # noqa: E402


class T(unittest.TestCase):
    def setUp(self):
        self.d = os.path.realpath(tempfile.mkdtemp())
        self.old = (A.ROOT, A.LOGS)
        A.ROOT, A.LOGS = self.d, os.path.join(self.d, "logs")
        os.makedirs(A.LOGS)
        os.makedirs(os.path.join(self.d, "core"))
        os.makedirs(os.path.join(self.d, "venv"))
        os.makedirs(os.path.join(self.d, "archive_x"))
        w = lambda rel, s: open(os.path.join(self.d, rel), "w").write(s)  # noqa: E731
        w("core/a.py", "x = 1\nAPI_ID = 'ka10045'\nKIS_APPKEY = os.getenv('KIS_APPKEY')\n")
        w(".env", "KIS_APPKEY=REALSECRETVALUE123456\nka10045\n")
        w("core/kis_token.json", '{"token": "ka10045 abc"}')
        w("core/b.md", "token: ABCDEFGHIJKLMNOPQRSTUV ka10045\n")
        w("venv/c.py", "ka10045\n")
        w("archive_x/d.py", "ka10045\n")
        w("logs/bot.log", "".join(f"줄{i}\n" for i in range(1, 2001)))
        w(".env.log", "x")

    def tearDown(self):
        A.ROOT, A.LOGS = self.old

    def run_find(self, *a):
        got = []
        A.find(*a, out=got.append)
        return got

    def test_find_skips_secrets(self):
        got = self.run_find("ka10045")
        self.assertEqual([g.split(":")[0] for g in got], ["core/a.py", "core/b.md"])     # .env·토큰 json·venv·archive 빠짐
        self.assertIn("‹가림›", got[1])                                                  # 키처럼 생긴 값 가림
        self.assertNotIn("REALSECRET", "".join(self.run_find("KIS_APPKEY")))
        self.assertEqual(self.run_find("x", "../")[0][:1], "❌")                          # 밖으로 못 나감
        self.assertEqual(self.run_find("k")[0][:1], "❌")                                 # 너무 짧은 낱말

    def test_tail_only_logs(self):
        got = []
        A.tail("logs/bot.log", 3, out=got.append)
        self.assertEqual(got, ["줄1998", "줄1999", "줄2000"])
        for bad in (".env", "logs/../.env", "core/a.py", "logs/nothing.log"):
            got = []
            A.tail(bad, 5, out=got.append)
            self.assertTrue(got[0].startswith("❌"), bad)
        got = []
        A.tail("logs/bot.log", 99999, out=got.append)
        self.assertEqual(len(got), A.MAX_TAIL)

    def test_now(self):
        self.assertIn("KST", A.now(out=lambda s: None))


if __name__ == "__main__":
    unittest.main()
