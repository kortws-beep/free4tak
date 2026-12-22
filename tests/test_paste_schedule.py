"""★ 12-23 인포스탁 '내일의 이슈&테마 스케줄' → 📅 이벤트 달력(종류 나누기·날짜·연도 넘김). 진짜 DB 안 씀(가짜 add)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "intelligence"))
import paste_ingest as P  # noqa: E402

TXT = """제목 : 내일의 이슈&테마 스케줄
12월 23일 수요일
1. 엠디에스코리아 신규 상장
2. 美) 3분기 GDP 확정치(현지시간)
3. 정부, 제2차 공공기관 지방이전 계획 발표
4. 삼영이엔씨 추가상장(유상증자)
5. 올리패스 보호예수 해제
6. 日) 일본은행(BOJ) 금융정책결정회의 의사록
7. 삼성전자(DS부문), 하반기 글로벌 전략회의
※ 보다 상세한 이슈&테마 스케줄 내용은 당사 홈페이지에서
8. 이건 안 들어가야 함"""


class Schedule(unittest.TestCase):
    def test_parse(self):
        sc = P.parse_schedule(TXT, "2026-12-22")
        self.assertEqual([s["date"] for s in sc], ["2026-12-23"])
        kinds = [i["kind"] for i in sc[0]["items"]]
        self.assertEqual(kinds, ["IPO·상장", "경제지표", "정책·규제", "물량(상장·보호예수)", "물량(상장·보호예수)",
                                 "통화정책", "기타"])
        self.assertEqual(len(sc[0]["items"]), 7)                      # ※ 뒤는 안 읽음

    def test_year_rollover(self):
        sc = P.parse_schedule(TXT.replace("12월 23일", "1월 2일"), "2026-12-31")
        self.assertEqual(sc[0]["date"], "2027-01-02")

    def test_save_uses_add(self):
        got = []
        res = P.save_schedule(P.parse_schedule(TXT, "2026-12-22"), add=lambda *a, **k: got.append((a, k)) or True)
        self.assertEqual(res["saved_sched"], 7)
        a, k = got[0]
        self.assertEqual((a[0], a[1], k["origin"]), ("2026-12-23", "IPO·상장", "인포스탁 스케줄"))
        self.assertIn("#1", a[3])                                    # 출처에 원문 번호
        self.assertTrue(k["exact"])                                  # 회사 일정은 제목 같을 때만 합침
        a2, k2 = got[1]
        self.assertEqual((a2[2], k2["exact"]), ("美) 3분기 GDP 확정치", False))   # (현지시간) 뺌, 지표는 비슷하면 합침

    def test_not_confused_with_theme_trend(self):
        self.assertEqual(P.parse_schedule("제목 : 오전장★ 테마동향\n강세 테마: 원전"), [])


if __name__ == "__main__":
    unittest.main()
