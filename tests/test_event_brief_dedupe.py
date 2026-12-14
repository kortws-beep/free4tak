"""★ 12-09 08:58 리나 브리핑 — 같은 일정 여러 줄 합치기 + 날씨 메시지에서 코인 걷어냄."""
import os
import sys
import unittest

_B = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for d in ("intelligence", "core"):
    sys.path.insert(0, os.path.join(_B, d))
import event_hub  # noqa: E402
import weather_board  # noqa: E402
import weather_control  # noqa: E402


class T(unittest.TestCase):
    def test_dedupe(self):
        ev = [("", "통화정책", "12월 FOMC 금리 결정"), ("", "기타", "국내 선물옵션 동시만기일"), ("", "기타", "선물옵션 동시만기"),
              ("", "실적", "브로드컴 실적 발표"), ("", "실적", "마이크론 실적"), ("", "정책·규제", "마이크론 자사주매입 제한 완화"),
              ("04:00", "FOMC", "FOMC 금리결정 발표일 — 美 현지 12-09 발표"), ("04:00", "통화정책", "연준 12월 금리 결정(FOMC)"),
              ("06:15", "실적", "브로드컴(AVGO) 실적 — 장후"), ("", "경제지표", "美 11월 CPI")]
        r = event_hub.dedupe_brief(ev)
        titles = [x[2] for x in r]
        self.assertEqual(sum("FOMC" in t for t in titles), 1)
        self.assertEqual(sum("동시만기" in t for t in titles), 1)
        self.assertEqual(sum("브로드컴" in t for t in titles), 1)
        self.assertEqual(sum("마이크론" in t for t in titles), 2)           # 종류 다르면 따로(실적 vs 정책)
        fomc = next(x for x in r if "FOMC" in x[2])
        self.assertEqual(fomc[0], "04:00")                                  # 시각 있는 쪽을 남김
        self.assertIn(("06:15", "실적", "브로드컴(AVGO) 실적 — 장후"), r)

    def test_no_coin_in_weather_text(self):
        b = {"date": "2026-12-09", "global": (-2, "🔴 쉼", []), "kr": (-1, "🟠 방어", []), "coin": (-1, "🟠 방어", []),
             "news": (-1, "요약"), "stock_total": (-3, "🔴 쉼"), "coin_total": (-4, "🔴 쉼")}
        self.assertNotIn("코인", weather_board.format_board(b))
        self.assertNotIn("코인", weather_control.RELEASE_WORDS)
        self.assertEqual(weather_control.RELEASE_WORDS["전체"], weather_control.STOCK_BOTS)



class OverrideLog(unittest.TestCase):           # ★ 12-12 대장 해제 기록(해제한 날 vs 안 한 날 성적 비교용)
    def test_log(self):
        import os
        import sqlite3
        import tempfile
        db = os.path.join(tempfile.mkdtemp(), "ov.db")
        weather_control.log_override("2026-12-14", "보통", ["sbot", "daybot"], (-4, "🔴 쉼"), db=db)
        r = sqlite3.connect(db).execute("SELECT state, items FROM board_daily WHERE date='2026-12-14' AND layer='override'").fetchone()
        self.assertEqual(r[0], "보통")
        self.assertIn('"daybot"', r[1]); self.assertIn("쉼", r[1])
    def test_apply_logs_state_before_release(self):      # ★ 12-14 원래 태세 = 상태 파일의 그날 태세(AI가 조인 방어), 규칙 값(보통) 아님
        import json
        import os
        import sqlite3
        import tempfile
        d = tempfile.mkdtemp()
        old = (weather_control._BASE, weather_control.MW_DB, dict(weather_control.STATE_FILES))
        try:
            weather_control._BASE, weather_control.MW_DB = d, os.path.join(d, "mw.db")
            weather_control.STATE_FILES.clear(); weather_control.STATE_FILES["sbot"] = "s.json"
            json.dump({"weather": {"date": "2026-12-14", "state": "방어", "score": 0, "label": "🟠 방어"}}, open(os.path.join(d, "s.json"), "w"))
            weather_control.apply({"date": "2026-12-14", "stock_total": (0, "🟡 보통")}, override="보통")
            r = sqlite3.connect(weather_control.MW_DB).execute("SELECT items FROM board_daily WHERE layer='override'").fetchone()[0]
            self.assertIn("방어", json.loads(r)["from"][1])
        finally:
            weather_control._BASE, weather_control.MW_DB = old[0], old[1]
            weather_control.STATE_FILES.clear(); weather_control.STATE_FILES.update(old[2])

if __name__ == "__main__":
    unittest.main()
