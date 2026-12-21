"""특징주 꼬리표 정밀화(scripts/feature_tagger.py) 단위 시험."""
import os
import sqlite3
import sys
import tempfile
import unittest

_B = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_B, "scripts"))
import feature_tagger as FT  # noqa: E402


class FeatureTaggerTest(unittest.TestCase):
    def test_investment_false_positives_removed(self):
        # 증권사명 · 투자의견 · 설비 투자 없이 → M&A/투자유치 아님!
        fp1 = "실적 개선 전망 ▷한화투자증권은 4분기 호실적을 예상했다. ▷투자의견 : BUY[신규], 목표주가 : 100,000원"
        fp2 = "자체 물류 인프라 부각 ▷NH투자증권은 대규모 투자 없이도 매출 성장한다고 설명."
        self.assertNotIn("M&A/투자유치", FT.tag_reason(fp1))
        self.assertNotIn("M&A/투자유치", FT.tag_reason(fp2))
        self.assertIn("실적/주주환원", FT.tag_reason(fp1))

        # 진짜 공개매수/지분 인수 → M&A/투자유치 맞음!
        tp = "스틱인베스트먼트 지분 공개매수 후 상장폐지에 상한가 ▷경영권 인수를 위한 공개매수 및 최대주주 변경 공시"
        self.assertIn("M&A/투자유치", FT.tag_reason(tp))

    def test_cyber_attack_victim_excluded_from_security_tag(self):
        victim = "사이버 공격으로 국내외 생산시설 가동 중단에 소폭 하락 ▷오창공장 영업정지 공시. 외부 사이버 공격 확인"
        self.assertNotIn("보안/양자", FT.tag_reason(victim))
        real_sec = "PQC 대응 특허 출원 급등 ▷차세대 암호화 보안 시장 공략 및 양자내성암호(PQC) 전환"
        self.assertIn("보안/양자", FT.tag_reason(real_sec))

    def test_analyze_temp_db_flags_risk_and_unmapped(self):
        tmp = tempfile.TemporaryDirectory()
        try:
            intel = os.path.join(tmp.name, "intelligence")
            os.makedirs(intel)
            con = sqlite3.connect(os.path.join(intel, "news_ledger.db"))
            con.execute("CREATE TABLE manual_feature (date TEXT, name TEXT, code TEXT, reason TEXT)")
            rows = [
                ("2026-12-20", "테스트칩", "111111", "HBM 공정 세정 소재 양산 공급 ▷NH투자증권 리포트"),
                ("2026-12-19", "테스트칩", "111111", "HBM 신규 공급계약 체결 ▷대규모 수주"),
                ("2026-12-18", "테스트칩", "111111", "HBM 테스트 완료 ▷설비 투자 없이 양산"),
                ("2026-12-20", "위험주", "222222", "매매거래정지 예고 속 약세 ▷거래정지 예고 공시"),
                ("2026-12-19", "위험주", "222222", "매매거래정지 예고 ▷유상증자 정정"),
                ("2026-12-18", "위험주", "222222", "상장폐지 사유 우려 ▷회생절차"),
            ]
            con.executemany("INSERT INTO manual_feature VALUES (?,?,?,?)", rows)
            con.commit()
            con.close()

            with open(os.path.join(intel, "kr_heatmap_groups.json"), "w", encoding="utf-8") as f:
                f.write('{"반도체_소재부품": [["999999", "기존종목"]]}')

            res = FT.analyze(base=tmp.name, days=30, min_count=3)
            self.assertTrue(res["ok"])
            self.assertEqual(len(res["unmapped_clean"]), 1)
            self.assertEqual(res["unmapped_clean"][0]["name"], "테스트칩")
            self.assertEqual(len(res["unmapped_risk"]), 1)
            self.assertEqual(res["unmapped_risk"][0]["name"], "위험주")
            self.assertEqual(res["new_ma_count"], 1)   # 위험주 유상증자 1건만 잡혀야 함
        finally:
            tmp.cleanup()


if __name__ == "__main__":
    unittest.main()
