"""아침 '오늘의 후보'(morning_picks) — 방패 분야 추리기·문구·짧은 알림."""
import os
import sys
import unittest

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _d in ("intelligence", "core"):
    sys.path.insert(0, os.path.join(_ROOT, _d))
import morning_picks as M  # noqa: E402


DATA = {"sectors": [
    {"group": "방패_식음료", "chg_w": 1.2, "members": [{"name": "오리온", "code": "1", "chg": 2.0}, {"name": "농심", "code": "2", "chg": 0.4}]},
    {"group": "반도체_기판PCB", "chg_w": -4.0, "members": []},
    {"group": "방패_통신담배", "chg_w": 0.5, "members": [{"name": "KT&G", "code": "3", "chg": 0.5}]}],
    "shield": {"avg": 0.85, "ai": -3.1}}


class MorningPicks(unittest.TestCase):
    def test_shield_only_bangpae_groups_sorted(self):
        s = M.shield(DATA)
        self.assertEqual([g["group"] for g in s["groups"]], ["식음료", "통신담배"])
        self.assertEqual(s["groups"][0]["members"][0]["name"], "오리온")

    def test_format_shield_hedge_working(self):
        self.assertIn("헤지 작동 중", M.format_shield(M.shield(DATA)))

    def test_brief(self):
        d = {"at": "09:10", "rubber": [{"name": "디아이", "dd1m": -49}], "semi": {"good": [{"name": "두산", "dd": -76}]},
             "shield": M.shield(DATA)}
        b = M.brief(d)
        self.assertIn("고무공: 있음(1)", b)
        self.assertIn("반도체: 있음(1)", b)
        self.assertIn("방패: 있음(2)", b)          # 두 방패 분야 모두 AI(-3.1%)보다 강함
        self.assertIn("고무공: 없음", M.brief({"rubber": [], "semi": {}, "shield": {}}))
        self.assertIn("반작용: 있음(2)", M.brief({"counter": {"good": [{"name": "HD현대중공업"}, {"name": "한화오션"}]}}))

    def test_value_block(self):
        rows = [{"name": "가", "code": "1", "dd": -60, "op_this": 10, "op_last": 5, "op_diff": 5},
                {"name": "나", "code": "2", "dd": -60, "op_this": -1, "op_last": 5, "op_diff": -6},
                {"name": "다", "code": "3", "dd": -40, "op_this": 10, "op_last": 5, "op_diff": 5}]
        b = M.value_block(rows)
        self.assertEqual(([r["name"] for r in b["good"]], [r["name"] for r in b["swap"]], [r["name"] for r in b["watch"]]),
                         (["가"], ["나"], ["다"]))


    def test_run_parts_merge(self):
        import tempfile
        import types
        d = tempfile.mkdtemp()
        old = (M.OUT, M.counter_block, M.shield, M.HIST_DB)
        M.HIST_DB = os.path.join(d, "h.db")
        saved = {k: sys.modules.get(k) for k in ("rubber_ball", "semi_pick", "kr_heatmap", "prop_pick", "lowpbr2")}
        rec = []
        M.OUT = os.path.join(d, "p.json")
        sys.modules["rubber_ball"] = types.SimpleNamespace(candidates=lambda api=None: [{"name": "디아이", "code": "1"}])
        sys.modules["semi_pick"] = types.SimpleNamespace(candidates=lambda: (_ for _ in ()).throw(RuntimeError("x")))
        M.counter_block = lambda: {"good": [{"name": "HD현대중공업"}]}
        M.shield = lambda data=None: {"groups": []}
        sys.modules["kr_heatmap"] = types.SimpleNamespace(build=lambda force=True: {})
        sys.modules["prop_pick"] = types.SimpleNamespace(block=lambda: {"good": [{"code": "P", "name": "버"}], "n": 1},
                                                         record=lambda day, prop, kim: rec.append((prop, kim)))   # ★ 12-25 진짜 prop_watch.db 안 씀
        sys.modules["lowpbr2"] = types.SimpleNamespace(current=lambda: {"week": "w", "n": 1, "good": [{"name": "저2"}]})
        try:
            a = M.run(parts=M.PRE_PARTS)                       # 06:00 새벽 — 방패 없음
            self.assertTrue(a.get("pre_at") and "shield" not in a and a["rubber"][0]["name"] == "디아이")
            self.assertIn("semi_err", a)                        # 하나 실패해도 나머지 저장
            self.assertEqual(a["prop"]["good"][0]["name"], "버")   # ★ 12-25 🏔️ 버팀목
            self.assertEqual(a["lowpbr2"]["good"][0]["name"], "저2")
            self.assertEqual(rec[0][1], [(None, "HD현대중공업", None, "counter")])   # 김태성 쪽(반작용 💎)도 나란히 기록
            b = M.run(parts=("shield",))                        # 09:10 — 방패만 더함, 새벽 것 유지
            self.assertEqual((b["rubber"][0]["name"], b["counter"]["good"][0]["name"]), ("디아이", "HD현대중공업"))
            self.assertTrue(b.get("shield_at") and b.get("pre_at"))
            import sqlite3
            r = sqlite3.connect(M.HIST_DB).execute("SELECT rubber_n, counter_good, semi_good FROM picks").fetchone()
            self.assertEqual(r, (1, 1, None))                   # 날짜별 개수 기록(반도체는 실패라 비움)
        finally:
            M.OUT, M.counter_block, M.shield, M.HIST_DB = old
            for k, v in saved.items():
                if v is None:
                    sys.modules.pop(k, None)
                else:
                    sys.modules[k] = v


    def test_mark_new(self):
        prev = {"semi": {"good": [{"code": "1"}], "all_good": ["1", "9"]}, "counter": {"good": []}}
        d = {"date": "2026-12-03", "semi": {"good": [{"code": "1", "name": "가"}, {"code": "9", "name": "순위밖"}, {"code": "2", "name": "나"}]},
             "counter": {"good": [{"code": "3", "name": "다"}]}}
        M.mark_new(d, prev)
        self.assertEqual((d["semi"]["new"], d["counter"]["new"]), (["나"], ["다"]))   # 순위 밖이었다 돌아온 9는 새것 아님
        self.assertIn("🆕", M.brief(d))
        self.assertNotIn("🆕", M.brief(M.mark_new({"semi": {"good": [{"code": "1"}]}}, {})))   # 첫 기록 날은 표시 안 함

    def test_prev_day_union_lookback(self):
        import tempfile
        import sqlite3
        db = os.path.join(tempfile.mkdtemp(), "h.db")
        M.save_history({"date": "2026-12-01", "counter": {"good": [], "all_good": ["H"]}}, db=db)   # 한선 💎
        M.save_history({"date": "2026-12-02", "counter": {"good": [], "all_good": []}}, db=db)      # -49% 잠깐 밖
        prev = M.prev_day_data("2026-12-03", db=db)
        d = {"date": "2026-12-03", "counter": {"good": [{"code": "H", "name": "한선엔지니어링"}]}}
        M.mark_new(d, prev)
        self.assertEqual(d["counter"]["new"], [])            # 5일 안에 💎였으면 🆕 아님
        self.assertEqual(sqlite3.connect(db).execute("SELECT COUNT(*) FROM picks").fetchone()[0], 2)

    def test_new_tags_leader_and_cluster(self):
        rows = [{"code": "A", "name": "대장", "groups": ["조선"], "cap": 100, "dd": -60, "op_this": 10, "op_last": 5, "op_diff": 5},
                {"code": "B", "name": "둘째", "groups": ["조선"], "cap": 50, "dd": -55, "op_this": 10, "op_last": 5, "op_diff": 4},
                {"code": "C", "name": "혼자", "groups": ["화장품"], "cap": 10, "dd": -52, "op_this": 10, "op_last": 5, "op_diff": 3},
                {"code": "D", "name": "화장대장", "groups": ["화장품"], "cap": 90, "dd": -10, "op_this": 10, "op_last": 5, "op_diff": 1}]
        d = {"date": "2026-12-03", "counter": M.value_block(rows)}
        M.mark_new(d, {"counter": {"good": [], "all_good": []}})
        tags = {r["name"]: r.get("new_tags") for r in d["counter"]["good"]}
        self.assertEqual(tags["대장"], ["⚠️ 조선 대장", "조선 2개 동시"])
        self.assertEqual(tags["혼자"], [])                    # 화장품 대장(D)은 💎 아님 → 2등주 혼자 = 반등 실마리 쪽

    def test_picks_view_backticks_balanced(self):
        # ★ 12-02 새벽 표시 문구 고치다 백틱 하나 남아 페이지 전체가 '불러오는 중…'에서 멈춤 → 짝 맞는지 확인
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "interface"))
        import picks_view
        js = picks_view.HTML.split("<script>")[1]
        self.assertEqual(js.count("`") % 2, 0)


if __name__ == "__main__":
    unittest.main()
