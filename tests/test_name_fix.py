"""받아쓰기 종목명 보정 — 소리 비슷한 후보·맥락 선택·지어낸 이름 거부·실패 시 원문 (2026-12-07)."""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "intelligence"))
import name_fix as N  # noqa: E402

NAMES = ["산일전기", "아모텍", "삼현", "서연", "로보티즈", "효성중공업", "코리아써키트"]


class T(unittest.TestCase):
    def test_candidates(self):
        self.assertEqual(N.candidates("탄일전기", NAMES)[0][1], "산일전기")
        self.assertEqual(N.candidates("암호텍", NAMES)[0][1], "아모텍")
        self.assertIn("삼현", [n for _, n in N.candidates("사면", NAMES)])
        self.assertEqual(N.candidates("코리아서키트", NAMES)[0][1], "코리아써키트")

    def test_fix(self):
        def ask(p):
            if p.startswith("아래 증권"):
                return json.dumps([{"name": "탄일전기", "ctx": "전력"}, {"name": "로보티즈", "ctx": "로봇"},
                                   {"name": "암호텍", "ctx": "MLCC"}, {"name": "엉터리", "ctx": "?"}], ensure_ascii=False)
            return json.dumps({"탄일전기": "산일전기", "암호텍": "가짜종목"}, ensure_ascii=False)
        out, ch = N.fix("전력주 탄일전기, 로보티즈, 픽 암호텍, 엉터리", ask=ask, names=NAMES)
        self.assertIn("산일전기", out)
        self.assertIn("암호텍(확인 필요)", out)            # 후보 밖 이름은 안 씀
        self.assertIn("로보티즈,", out)                    # 맞는 이름은 그대로
        self.assertIn(("탄일전기", "산일전기"), ch)

    def test_replace_scope(self):
        """★ 12-07 아라 리나 리뷰 7 — 짧은 이름은 목록 안에서만, 단어 속은 안 바꿈."""
        self.assertEqual(N._replace("로봇(로보티즈, 사면 등), 주식을 사면 좋다", "사면", "삼현"),
                         "로봇(로보티즈, 삼현 등), 주식을 사면 좋다")
        self.assertEqual(N._replace("효성중공업·탄일전기(외국인)", "탄일전기", "산일전기"), "효성중공업·산일전기(외국인)")

    def test_known(self):                              # ★ 12-14 대장 확인분(사면=삼현 등)은 AI에 안 묻고 바로
        calls = []

        def ask(p):
            calls.append(p[:5])
            if p.startswith("아래 증권"):
                return json.dumps([{"name": "사면", "ctx": "휴머노이드"}, {"name": "CNS", "ctx": "소버린 AI"}], ensure_ascii=False)
            return json.dumps({}, ensure_ascii=False)
        out, ch = N.fix("로봇(로보티즈, 사면, 에스비비테크) · AI(네이버, CNS)", ask=ask, names=NAMES + ["LG씨엔에스"])
        self.assertIn("삼현", out); self.assertIn("LG씨엔에스", out)
        self.assertEqual(sorted(ch), [("CNS", "LG씨엔에스"), ("사면", "삼현")])
        self.assertEqual(len(calls), 1)                 # 고르기(resolve) 질문은 안 함

    def test_tagged_by_summary(self):                  # ★ 12-15 요약 AI가 붙인 '(확인 필요)' 달린 이름도 고침(꼬리표째 뽑혀 와도)
        def ask(p):
            if p.startswith("아래 증권"):
                return json.dumps([{"name": "사면(확인 필요)", "ctx": "로봇"}, {"name": "탄일전기", "ctx": "전력"}], ensure_ascii=False)
            return json.dumps({"탄일전기": "산일전기"}, ensure_ascii=False)
        out, ch = N.fix("- 로봇: 사면(확인 필요)·에스비비테크\n- 전력: 탄일전기(확인 필요) 수주", ask=ask, names=NAMES)
        self.assertTrue(out.startswith("- 로봇: 삼현·에스비비테크\n- 전력: 산일전기 수주\n🔧"))
        self.assertEqual(sorted(ch), [("사면", "삼현"), ("탄일전기", "산일전기")])
        self.assertEqual(N._replace("주식을 사면 좋다", "사면", "삼현"), "주식을 사면 좋다")   # 꼬리표 없는 단어 속은 그대로

    def test_keep_korean_name(self):                   # ★ 12-16 '네이버'(마스터 NAVER)는 고치지 않고 꼬리표만 뗌 — 요약에 '네이버→?' 붙던 것
        def ask(p):
            return json.dumps([{"name": "네이버(확인 필요)", "ctx": "AI"}], ensure_ascii=False) if p.startswith("아래 증권") else "{}"
        out, ch = N.fix("- AI 에이전트: 네이버(확인 필요) '버드' 출시, 네이버 약세", ask=ask, names=NAMES + ["NAVER"])
        self.assertEqual((out, ch), ("- AI 에이전트: 네이버 '버드' 출시, 네이버 약세", []))

    def test_typos_and_english(self):                 # ★ 12-17 대장 확인 — 영어 약칭·늘 틀리는 낱말
        self.assertEqual(N.KNOWN["MOTREX"], "모트렉스")
        self.assertEqual(N.KNOWN["하이비전시스템"], "하이비젼시스템")
        out, _ = N.fix("12/17: 통합 대안항공 출범", ask=lambda p: "[]", names=NAMES)
        self.assertIn("대한항공", out)

    def test_known_1218_and_keep_real(self):          # ★ 12-18 대장 확인 — 보정 6건 + 마스터 미등재 실존 2건
        for old, new in [("윈스", "윈스테크넷"), ("하나손보", "한화손해보험"), ("G2바이오", "지투지바이오"),
                         ("지엘파마", "지엘팜텍"), ("IT센글로벌", "아이티센글로벌"), ("EV첨단소재", "이브이첨단소재")]:
            self.assertEqual(N.KNOWN[old], new)
        def ask(p):
            if p.startswith("아래 증권"):
                return json.dumps([{"name": "소마젠(확인 필요)", "ctx": "백신"},
                                   {"name": "다비오(확인 필요)", "ctx": "신규상장"},
                                   {"name": "지엘파마(확인 필요)", "ctx": "치매"}], ensure_ascii=False)
            return "{}"
        out, ch = N.fix("소마젠(확인 필요), 다비오(확인 필요), 지엘파마(확인 필요)", ask=ask, names=NAMES + ["지엘팜텍"])
        self.assertIn("소마젠, 다비오, 지엘팜텍", out)
        self.assertEqual(ch, [("지엘파마", "지엘팜텍")])

    def test_fail_safe(self):
        def boom(p):
            raise RuntimeError("x")
        self.assertEqual(N.fix("원문", ask=boom, names=NAMES), ("원문", []))



class Known1222(unittest.TestCase):                   # ★ 12-22 대장 확인
    def test_known(self):
        for a, b in (("PSK홀딩스", "피에스케이홀딩스"), ("LIG넥스원", "LIG디펜스앤에어로스페이스"), ("SL", "에스엘")):
            self.assertEqual(N.KNOWN[a], b)




class Known1228(unittest.TestCase):                   # ★ 12-28 대장 확인
    def test_known(self):
        for a, b in (("한국전력기술", "한전기술"), ("SBB테크", "에스비비테크"), ("CMTX", "씨엠티엑스"),
                     ("진이너스", "지니너스"), ("GC지놈", "지씨지놈"), ("고려화연", "고려아연")):
            self.assertEqual(N.KNOWN[a], b)

    def test_not_listed(self):
        def ask(p):
            if p.startswith("아래 증권"):
                return json.dumps([{"name": "한솔일텍", "ctx": "반도체"}, {"name": "고려화연", "ctx": "희토류"}],
                                  ensure_ascii=False)
            return "{}"
        out, ch = N.fix("한솔일텍(확인 필요), 고려화연 강세", ask=ask, names=NAMES + ["고려아연"])
        self.assertIn("한솔일텍(비상장), 고려아연 강세", out)
        self.assertEqual(ch, [("고려화연", "고려아연")])


class SoundVariants(unittest.TestCase):
    """★ 12-24 대장 "비슷하게 받아쓰니 비슷한 이름을" — 영문·숫자를 소리로 읽어 후보 찾기."""
    def test_variants(self):
        import name_fix as N
        self.assertIn("지투파워", N.sound_variants("G2파워"))
        self.assertIn("제이에스링크", N.sound_variants("JS링크"))
        self.assertIn("삼미금속", N.sound_variants("3미금속"))
        names = ["지투파워", "제이에스링크", "와이제이링크", "삼미금속"]
        self.assertEqual(N.candidates("G2파워", names)[0], (0, "지투파워"))
        self.assertEqual(N.candidates("JS링크", names)[0], (0, "제이에스링크"))


if __name__ == "__main__":
    unittest.main()
