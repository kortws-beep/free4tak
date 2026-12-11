"""11-29 세이브티커 자료 읽기 — 파일 이름 날짜, ODT 텍스트, 마감/장전 고르기, 날씨판 재료."""
import datetime
import os
import tempfile
import unittest
import zipfile

from _helpers import use_temp_cwd

_td = use_temp_cwd()
import saveticker_files as S  # noqa: E402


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


if __name__ == "__main__":
    unittest.main()
