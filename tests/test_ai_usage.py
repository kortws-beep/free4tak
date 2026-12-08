"""AI 토큰 계량기 — 응답 usage 기록·기능 이름·보고서 (2026-12-08)."""
import os
import sys
import tempfile
import types
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "core"))
import ai_usage as A  # noqa: E402


class T(unittest.TestCase):
    def test_record_report(self):
        db = os.path.join(tempfile.mkdtemp(), "u.db")
        res = types.SimpleNamespace(model="claude-haiku-5-5", usage=types.SimpleNamespace(input_tokens=1_000_000, output_tokens=200_000))
        A.record(res, "테스트:기능", db=db)
        A.record(types.SimpleNamespace(model="x"), "없음", db=db)          # usage 없으면 안 함
        r = A.report(1, db=db)
        self.assertIn("테스트:기능", r); self.assertIn("1회", r)
        self.assertIn("$0.200", r)                                        # 0.10 + 0.2×0.50

    def test_caller_name(self):
        db = os.path.join(tempfile.mkdtemp(), "u.db")

        def my_feature():
            A.record(types.SimpleNamespace(model="m", usage=types.SimpleNamespace(input_tokens=1, output_tokens=1)), db=db, depth=1)
        my_feature()
        self.assertIn("my_feature", A.report(1, db=db))


if __name__ == "__main__":
    unittest.main()
