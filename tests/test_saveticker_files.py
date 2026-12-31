"""11-29 세이브티커 자료 읽기 — 파일 이름 날짜, ODT 텍스트, 마감/장전 고르기, 날씨판 재료."""
import datetime
import os
import tempfile
import unittest
import zipfile

from _helpers import use_temp_cwd

_td = use_temp_cwd()
import saveticker_files as S  # noqa: E402

S.MW_DB = os.path.join(_td.name, "없는_날씨판.db")   # 진짜 날씨판 DB 안 읽음 → 직전 평일 셈법(예전과 같음)


def _odt(path, paras):
    xml = ('<?xml version="1.0"?><office:document-content xmlns:office="o" xmlns:text="t"><office:body><office:text>'
           + "".join(f"<text:p>{p}</text:p>" for p in paras) + "</office:text></office:body></office:document-content>")
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("content.xml", xml)


class Save(unittest.TestCase):
    def test_dates(self):
        self.assertEqual(S.date_in_name("SAVE 마감 리포트｜ 26년 11월 27일 (금).odt"), datetime.date(2026, 11, 27))
        self.assertEqual(S.date_in_name("2026년 11월 30일 (월).pdf"), datetime.date(2026, 11, 30))
        self.assertEqual(S.date_in_name("마감_2026-12-01.txt"), datetime.date(2026, 12, 1))
        self.assertEqual(S.date_in_name("20261129마감.odf"), datetime.date(2026, 11, 29))
        self.assertIsNone(S.date_in_name("메모.odt"))

    def test_material(self):
        d = tempfile.mkdtemp(dir=_td.name)
        _odt(os.path.join(d, "SAVE 마감 리포트 26년 11월 27일.odt"),
             ["금일 미국 증시는 상승 마감했습니다.", "[경제지표]", "22:30 - 미국 - 10월 도매재고 ★ 0.9% ▲ (예상: 0.5% 이전: 0.7%)"])
        with open(os.path.join(d, "20261126마감.odf"), "w", encoding="utf-8") as f:    # 압축 아닌 그냥 글이어도 읽음
            f.write("목요일 휴장 전 마감")
        self.assertIn("휴장", S.text_of(os.path.join(d, "20261126마감.odf")))
        with open(os.path.join(d, "메모.txt"), "w") as f:
            f.write("x")
        self.assertIn("상승 마감", S.text_of(os.path.join(d, "SAVE 마감 리포트 26년 11월 27일.odt")))
        self.assertEqual(S.latest_close(datetime.date(2026, 11, 30), d)[0], datetime.date(2026, 11, 27))   # 월요일 아침 → 금요일 마감
        self.assertEqual(S.latest_close(datetime.date(2026, 11, 27), d)[0], datetime.date(2026, 11, 26))  # 같은 날 것은 아직 아님 → 전날 것
        self.assertIsNone(S.latest_close(datetime.date(2026, 12, 1), d))   # ★ 12-02: 어젯밤(11-30) 것 없으면 4일 전 11-27 것 안 씀
        m = S.morning_material(datetime.date(2026, 11, 30), d)
        self.assertIn("마감 리포트 — 미국 11/27", m)
        # ★ 12-10 장전 PDF는 그날 밤 나옴 → 아침엔 어젯밤(전 거래일) 것
        open(os.path.join(d, "2026년 11월 27일 (금).pdf"), "w").close()
        S.text_of = (lambda orig: (lambda p: "장전 본문" if p.endswith("(금).pdf") else orig(p)))(S.text_of)
        m = S.morning_material(datetime.date(2026, 11, 30), d)                       # 월요일 아침 → 금요일 밤 장전
        self.assertIn("장전 리포트 — 11/27 밤 발행", m); self.assertIn("장전 본문", m)
        S.ARCHIVE = os.path.join(d, "arch")
        self.assertEqual(S.archive_close(d), 2)
        self.assertEqual(S.archive_close(d), 0)
        # ★ 12-12 장전 PDF 글자도 보관(마감 파일은 건너뜀)
        self.assertEqual(S.archive_preopen(d, os.path.join(d, "pre")), 1)
        self.assertEqual(S.archive_preopen(d, os.path.join(d, "pre")), 0)
        self.assertEqual(os.listdir(os.path.join(d, "pre")), ["2026-11-27.txt"])


class HolidayGap(unittest.TestCase):
    """★ 12-31 대장 "우리장은 쉬지만 미장은 해 — 1-4 날씨판은 12-30·12-31 장전·마감을 다 봐야"."""
    def setUp(self):
        import sqlite3
        self.d = tempfile.mkdtemp(dir=_td.name)
        self.db = os.path.join(self.d, "mw.db")
        c = sqlite3.connect(self.db)
        c.execute("CREATE TABLE global_daily (date TEXT, symbol TEXT, close REAL)")
        for day in ("2026-12-24", "2026-12-28", "2026-12-29", "2026-12-30"):          # 12-25·12-31·1-1 우리 장 휴장
            c.execute("INSERT INTO global_daily VALUES (?, '^KS11', 1)", (day,))
        c.commit(); c.close()

    def test_sessions(self):
        D = datetime.date
        self.assertEqual(S.last_kr_day(D(2027, 1, 4), self.db), D(2026, 12, 30))
        self.assertEqual(S.us_sessions(D(2027, 1, 4), self.db), [D(2026, 12, 30), D(2026, 12, 31)])        # 1-1 미국도 휴장
        self.assertEqual(S.us_sessions(D(2026, 12, 30), self.db), [D(2026, 12, 29)])          # 평소 = 어젯밤 하나
        self.assertEqual(S.us_sessions(D(2026, 12, 28), self.db), [D(2026, 12, 24)])                        # 성탄 뒤 월요일(12-25 미국 휴장)
        self.assertEqual(S.last_kr_day(D(2027, 1, 4), os.path.join(self.d, "x.db")), D(2027, 1, 1))     # DB 없으면 예전 셈법

    def test_material_two_sessions(self):
        for n, body in (("2026년 12월 30일 (수).pdf", "장전30"), ("2026년 12월 31일 (목).pdf", "장전31"),
                        ("20261230마감.txt", "마감30 본문"), ("20261231마감.txt", "마감31 본문")):
            with open(os.path.join(self.d, n), "w", encoding="utf-8") as f:
                f.write(body)
        orig = S.text_of
        S.text_of = lambda p: orig(p) if not p.endswith(".pdf") else ("장전30" if "30일" in p else "장전31")
        try:
            m = S.morning_material(datetime.date(2027, 1, 4), self.d, db=self.db)
        finally:
            S.text_of = orig
        order = [m.index(x) for x in ("장전 리포트 — 12/30", "마감 리포트 — 미국 12/30", "장전 리포트 — 12/31", "마감 리포트 — 미국 12/31")]
        self.assertEqual(order, sorted(order))                                           # 오래된 순
        self.assertIn("마감31 본문", m); self.assertIn("12/30 뒤 쉬는 동안", m)

    def test_news_window(self):
        import sys
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "intelligence"))
        import news_weather as N
        orig = S.MW_DB
        S.MW_DB = self.db
        try:
            st, en = N.window(1, datetime.datetime(2027, 1, 4, 7, 10))
            self.assertEqual((st, en), (datetime.datetime(2026, 12, 30, 12), datetime.datetime(2027, 1, 4, 7)))
            st, _ = N.window(1, datetime.datetime(2026, 12, 30, 7, 10))
            self.assertEqual(st, datetime.datetime(2026, 12, 29, 12))
        finally:
            S.MW_DB = orig


if __name__ == "__main__":
    unittest.main()
