"""★ 2027-01-02 📝 매수 메모(buy_notes) — 저장·덮어쓰기·비우면 지움·카드에 붙기·사라지면 sold_at·조회 실패 땐 안 찍기·화면 연결. 진짜 DB 안 씀."""
import os
import sqlite3
import sys
import tempfile
import unittest

_B = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_B, "intelligence"))
sys.path.insert(0, os.path.join(_B, "interface"))
import buy_notes as N  # noqa: E402


class T(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.db = os.path.join(self.d, "n.db")

    def _row(self, code="000001", reg="2027-01-04 09:10:00", acct="키움"):
        return {"code": code, "reg_at": reg, "account": acct, "name": "가상종목"}

    def test_save_attach_overwrite(self):
        self.assertTrue(N.save("000001", "2027-01-04 09:10:00", "가상종목", "이유A", "+8%", "", db=self.db)["ok"])
        N.save("000001", "2027-01-04 09:10:00", "가상종목", "이유B", "+10%", "깨지면", db=self.db)
        rows = [self._row()]
        self.assertEqual(N.attach(rows, db=self.db), 1)
        self.assertEqual(rows[0]["note"]["why"], "이유B")
        self.assertEqual(rows[0]["note"]["exit"], "깨지면")

    def test_empty_deletes(self):
        N.save("000001", "r1", "가", "이유", "", "", db=self.db)
        self.assertIn("지움", N.save("000001", "r1", "가", " ", "", "", db=self.db)["msg"])
        self.assertEqual(sqlite3.connect(self.db).execute("SELECT COUNT(*) FROM notes").fetchone()[0], 0)

    def test_rebuy_is_new_note_and_sold_kept(self):
        N.save("000001", "r1", "가", "첫 매수", "", "", db=self.db)
        rows = [self._row(reg="r2")]                 # 팔고 다시 삼 → 등록 시각 다름
        N.attach(rows, db=self.db)
        self.assertNotIn("note", rows[0])
        c = sqlite3.connect(self.db)
        self.assertIsNotNone(c.execute("SELECT sold_at FROM notes WHERE reg_at='r1'").fetchone()[0])   # 옛 메모는 남고 판 날 찍힘

    def test_no_rows_no_sold_mark(self):
        N.save("000001", "r1", "가", "이유", "", "", db=self.db)
        N.attach([], db=self.db)                      # 리나 조회 실패 → 전부 '팔림'으로 찍으면 안 됨
        N.attach([self._row(acct="한투S")], db=self.db)
        self.assertIsNone(sqlite3.connect(self.db).execute("SELECT sold_at FROM notes").fetchone()[0])

    def test_back_again_clears_sold(self):
        N.save("000001", "r1", "가", "이유", "", "", db=self.db)
        N.attach([self._row(code="000002")], db=self.db)
        N.attach([self._row(reg="r1")], db=self.db)
        self.assertIsNone(sqlite3.connect(self.db).execute("SELECT sold_at FROM notes").fetchone()[0])

    def test_no_code(self):
        self.assertFalse(N.save("", "r", "", "x", "", "", db=self.db)["ok"])

    def test_view_and_api_wired(self):
        import kiwoom_care_view as V
        for k in ("noteBox(", "api/care/note", "📝 메모 없음", "!EDIT"):
            self.assertIn(k, V.HTML)
        src = open(os.path.join(_B, "interface", "dashboard.py"), encoding="utf-8").read()
        self.assertIn('"/api/care/note"', src)
        self.assertIn("buy_notes.attach", src)
        self.assertIn('"reg_at"', open(os.path.join(_B, "interface", "lina_watch_view.py"), encoding="utf-8").read())


if __name__ == "__main__":
    unittest.main()
