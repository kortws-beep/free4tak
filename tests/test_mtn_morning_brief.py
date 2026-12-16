"""11-03 MTN 아침 방송 요약 — 녹음 길이 계산·요약 지시문."""
import datetime
import unittest

from _helpers import use_temp_cwd

_tmp = use_temp_cwd()
import mtn_morning_brief as M  # noqa: E402


class Brief(unittest.TestCase):
    def test_seconds_until(self):
        at = lambda h, m: datetime.datetime(2026, 11, 3, h, m)  # noqa: E731
        self.assertEqual(M.seconds_until(M.END_HHMM, at(6, 55)), 47 * 60)          # ★ 12-14 07:42(07:40 대담 끝까지)
        self.assertEqual(M.seconds_until("0736", at(7, 40)), 0)          # 이미 지남
        self.assertEqual(M.seconds_until("0736", at(6, 0)), M.MAX_SEC)   # 상한

    def test_prompt(self):
        p = M.build_prompt("받아쓰기", "2026-11-03")
        self.assertIn("2026-11-03", p); self.assertIn("지어내지 마", p); self.assertIn("받아쓰기", p); self.assertIn("내용", p); self.assertIn("오늘 주목", p)
        p = M.build_prompt("받아쓰기", "2026-12-14")                      # ★ 12-14 1부·2부 + 이번 주 일정 + 요일 달력 + 확인 필요
        for w in ("━━ 2부 ━━", "이번 주 일정", "12/14(월)", "12/18(금)", "(확인 필요)"):
            self.assertIn(w, p)


    def test_split(self):
        msg = "\n\n".join(["가" * 700] * 4)                            # 2800자+ → 섹션 경계에서 나눔
        parts = M.split_msg(msg)
        self.assertEqual(len(parts), 2); self.assertTrue(all(len(p) <= 1800 for p in parts))
        self.assertEqual(M.split_msg("짧음"), ["짧음"])
        self.assertTrue(all(len(p) <= 1800 for p in M.split_msg("나" * 4000)))   # 빈 줄 없는 긴 덩어리도


    def test_save_featured(self):
        summ = "**🧭 방송의 시각**\n- 흐름\n\n**🔦 오늘 주목**\n- 전력기기: 수주잔고 역대 최고\n\n**⚠️ 오늘 일정·변수**\n- 선거"
        self.assertEqual(M.featured_section(summ), "- 전력기기: 수주잔고 역대 최고")
        self.assertEqual(M.featured_section("주목 칸 없음"), "")
        import sqlite3
        M.save_day("2026-11-03", summ, db="m.db"); M.save_day("2026-11-03", summ, db="m.db")   # 같은 날 다시 돌려도 한 줄
        rows = sqlite3.connect("m.db").execute("SELECT date, featured FROM mtn_morning").fetchall()
        self.assertEqual(rows, [("2026-11-03", "- 전력기기: 수주잔고 역대 최고")])


class Experts(unittest.TestCase):
    def test_known_expert_in_prompt(self):          # ★ 12-16 대장: 'IBK투자증권 함정남' 맞음 — 다음부터 추정 표시 없이
        p = M.expert_prompt("함정남 애널리스트", "2026-12-16")
        self.assertIn("IBK투자증권 함정남", p)


class Facts(unittest.TestCase):
    def test_kr_facts(self):                        # ★ 12-17 전일 국장 숫자는 우리 DB 사실표로(받아쓰기 +0.9%·5,900선 오타)
        import os, sqlite3, tempfile
        db = os.path.join(tempfile.mkdtemp(), "l.db")
        c = sqlite3.connect(db)
        c.execute("CREATE TABLE market_index (date TEXT, idx TEXT, open REAL, high REAL, low REAL, close REAL, chg REAL)")
        c.execute("CREATE TABLE market_investor (date TEXT, market TEXT, personal REAL, foreign_ REAL, institution REAL)")
        c.execute("INSERT INTO market_index VALUES ('2026-12-16','KOSPI',4883.31,5079.62,4862.12,5039.69,0.59)")
        c.execute("INSERT INTO market_index VALUES ('2026-12-17','KOSPI',1,1,1,1,9.9)")          # 오늘 것은 안 씀
        c.execute("INSERT INTO market_investor VALUES ('2026-12-16','KOSPI',-2050,-9336,2154)")
        c.commit(); c.close()
        f = M.kr_facts("2026-12-17", db)
        self.assertIn("코스피 종가 5,039.69 (+0.59%)", f)
        self.assertIn("저가 4,862.12", f)
        self.assertIn("외국인 -9,336", f)
        self.assertNotIn("9.90", f)
        self.assertIn("사실표", M.build_prompt("x", "2026-12-17", f))
        self.assertEqual(M.kr_facts("2026-12-17", db + "없음"), "")


if __name__ == "__main__":
    unittest.main()
