"""디스코드 봇 @tasks.loop 붙은 함수는 전부 async여야 함 (2026-12-05 — 리나가 일반 함수 위에 장식이 붙어 시작하자마자 죽음)."""
import ast
import glob
import os
import unittest

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILES = [os.path.join(BASE, "lina_bot", "lina_bot.py"), os.path.join(BASE, "interface", "kiki.py")] + \
    glob.glob(os.path.join(BASE, "interface", "kiki_*.py"))


class T(unittest.TestCase):
    def test_loops_are_async(self):
        bad = []
        for f in FILES:
            if not os.path.exists(f):
                continue
            for node in ast.walk(ast.parse(open(f, encoding="utf-8").read())):
                if isinstance(node, ast.FunctionDef):
                    for d in node.decorator_list:
                        if "tasks.loop" in ast.unparse(d):
                            bad.append(f"{os.path.basename(f)}:{node.lineno} {node.name}")
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
