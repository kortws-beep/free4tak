"""★ 12-09 아라 키키 지도 메모 ①~⑤ 수정 — 소스로 확인(디스코드 없이)."""
import os
import re
import unittest

_B = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def src(p):
    return open(os.path.join(_B, p), encoding="utf-8").read()


class T(unittest.TestCase):
    def test_on_ready_guard(self):
        s = src("interface/kiki.py")
        body = s[s.index("async def on_ready"):]
        self.assertLess(body.index("if _loops_started:"), body.index("ensure_future(status_listener())"))

    def test_retired_bots_not_touched(self):           # ★ 12-12 은퇴 2단계: 홀드·관심 동기화가 sbo2(옛 보유 남음)를 안 건드림
        s = src("interface/kiki_cmd.py")
        hold = s[s.index("async def cmd_hold"):s.index("async def cmd_hold") + 1500]
        self.assertIn('for bot_name in ("sbot",):', hold)
        sync = s[s.index("def _sync_watchlist_to_state"):s.index("def _sync_watchlist_to_state") + 1500]
        self.assertNotIn('"sbo2"', sync)
        self.assertNotIn("!sbo2상태", s)

    def test_briefing_model(self):
        self.assertNotIn("claude-sonnet-4-20250514", src("interface/kiki_briefing.py"))

    def test_chat_usage(self):
        s = src("interface/kiki.py")
        body = s[s.index("def interpret"):s.index("def interpret") + 9000]
        self.assertGreaterEqual(body.count("_usage(res)"), 2)

    def test_daybot_in_reports(self):
        b = src("interface/kiki_briefing.py")
        self.assertIn('realized.get("daybot"', b)
        self.assertNotIn('realized.get("sbo2"', b)
        c = src("interface/kiki_cmd.py")
        self.assertIn('bot_type="daybot"', c)
        self.assertIn("daybot엔 홀드 기능이 아직 없어요", c)

    def test_cleanups(self):
        s = src("interface/kiki.py")
        self.assertEqual(len(re.findall(r'cmd == "!성과상세"', s)), 1)
        self.assertNotIn('await cmd_restart(ctx, "sbo2")', s)


if __name__ == "__main__":
    unittest.main()
