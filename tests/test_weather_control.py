"""weather_control — 날씨판 → 봇 상태(쉼=정지, 방어=태세, 해제는 날씨판이 건 정지만)."""
import datetime
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _helpers  # noqa: F401,E402

sys.path.insert(0, os.path.join(_helpers.REPO, "core"))
import weather_control as wc  # noqa: E402
from common_utils import read_state  # noqa: E402


def board(stock, coin, day="2026-11-17"):
    return {"date": day, "stock_total": (-8 if "쉼" in stock else 0, stock), "coin_total": (0, coin)}


class WeatherControlTest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        wc._BASE = self.d
        wc.MW_DB = os.path.join(self.d, "mw.db")      # ★ 12-15 해제 기록이 진짜 money_weather.db에 새던 것(11-17 가짜 줄) 막음
        for f in wc.STATE_FILES.values():
            json.dump({"paused": False}, open(os.path.join(self.d, f), "w"))

    def st(self, bot):
        return read_state(os.path.join(self.d, wc.STATE_FILES[bot]), default={})

    def test_rest_pauses_and_next_day_resumes(self):
        wc.apply(board("🔴 쉼", "🟠 방어"))
        self.assertTrue(self.st("sbot")["paused"])
        self.assertEqual(self.st("sbot")["pause_reason"], wc.PAUSE_REASON)
        self.assertNotIn("cbot", wc.STATE_FILES)                # ★ 12-06 cbot 접음 — 날씨판 적용 대상 아님
        wc.apply(board("🟡 보통", "🟡 보통", "2026-11-18"))
        self.assertFalse(self.st("sbot")["paused"])
        self.assertEqual(wc.today_weather(self.st("sbot"), "2026-11-18"), "보통")

    def test_manual_pause_untouched(self):
        p = os.path.join(self.d, wc.STATE_FILES["daybot"])
        json.dump({"paused": True, "pause_reason": "manual"}, open(p, "w"))
        wc.apply(board("🟢 공격", "🟢 공격"))
        self.assertTrue(self.st("daybot")["paused"])          # 대장이 건 정지는 그대로
        self.assertEqual(self.st("daybot")["pause_reason"], "manual")

    def test_override_releases_weather_pause(self):
        wc.apply(board("🔴 쉼", "🔴 쉼"))
        wc.apply(board("🔴 쉼", "🔴 쉼"), override="보통")
        self.assertFalse(self.st("sbot")["paused"])
        self.assertTrue(self.st("sbot")["weather"]["override"])

    def test_override_stock_only(self):
        """★ 11-25 `!날씨해제 주식` — sbot·daybot 풀기(12-06 cbot 접어 코인 대상 없음)."""
        wc.apply(board("🔴 쉼", "🔴 쉼"))
        wc.apply(board("🔴 쉼", "🔴 쉼"), override="보통", bots=wc.RELEASE_WORDS["주식"])
        self.assertFalse(self.st("sbot")["paused"])
        self.assertFalse(self.st("daybot")["paused"])
        self.assertNotIn("코인", wc.RELEASE_WORDS)          # ★ 12-09 코인 걷어냄

    def test_recompute_same_day_keeps_override(self):
        """★ 11-25 재부팅 뒤 07:10 계산이 다시 돌아도 대장 해제는 유지."""
        wc.apply(board("🔴 쉼", "🔴 쉼"))
        wc.apply(board("🔴 쉼", "🔴 쉼"), override="보통")
        wc.apply(board("🔴 쉼", "🔴 쉼"))                      # 재시작으로 다시 계산
        self.assertFalse(self.st("sbot")["paused"])
        self.assertTrue(self.st("sbot")["weather"]["override"])

    def test_override_keeps_orig_state(self):         # ★ 12-15 해제 전 원래 태세 — 두 번 해제해도 처음 것
        day = datetime.date.today().isoformat()
        wc.apply(board("🟠 방어", "🟠 방어", day))
        wc.apply(board("🟠 방어", "🟠 방어", day), override="보통")
        self.assertEqual(self.st("sbot")["weather"]["orig_state"], "방어")
        wc.apply(board("🟠 방어", "🟠 방어", day), override="보통")
        self.assertEqual(self.st("sbot")["weather"]["orig_state"], "방어")
        self.assertTrue(wc.paced_day(self.st("sbot"), day))

    def test_pacing(self):                            # ★ 12-15 해제 뒤 나눠 사기 — 30분 간격 · 11:50 전 절반
        day = "2026-12-14"
        st = {"weather": {"date": day, "state": "보통", "override": True, "override_at": "0946", "orig_state": "방어"}}
        self.assertEqual(wc.pace_check(st, "0947", 6, day), (True, ""))
        path = os.path.join(self.d, "sbot_state.json")
        json.dump(st, open(path, "w"))
        wc.pace_record(path, "0950", day)
        st = read_state(path, default={})
        ok, why = wc.pace_check(st, "1006", 5, day)
        self.assertFalse(ok); self.assertIn("10:20부터", why)              # 09:50 산 뒤 30분
        self.assertTrue(wc.pace_check(st, "1020", 5, day)[0])
        wc.pace_record(path, "1020", day); wc.pace_record(path, "1051", day)
        st = read_state(path, default={})
        ok, why = wc.pace_check(st, "1130", 3, day)                         # 해제 때 6자리 → 절반 3종목 찼음
        self.assertFalse(ok); self.assertIn("절반(3종목)", why)
        self.assertTrue(wc.pace_check(st, "1150", 3, day)[0])               # 11:50 뒤 나머지
        plain = {"weather": {"date": day, "state": "보통", "override": False}}
        self.assertFalse(wc.paced_day(plain, day))                          # 아침부터 보통인 날은 그대로
        self.assertEqual(wc.pace_check(plain, "0950", 6, day), (True, ""))
        old = {"weather": {"date": "2026-12-13", "override": True, "orig_state": "쉼", "override_at": "0900"}}
        self.assertFalse(wc.paced_day(old, day))                            # 어제 해제는 오늘 무관

    def test_stale_weather_ignored(self):
        wc.apply(board("🟠 방어", "🟠 방어"))
        self.assertEqual(wc.today_weather(self.st("sbot"), "2026-11-18"), "")


if __name__ == "__main__":
    unittest.main()
