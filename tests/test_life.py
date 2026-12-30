"""대장 개인 생활 코너(/todo · /money · /farm · /smartfarm) 종합 시험 — 임시 DB·임시 사진 폴더만 사용."""
import io
import os
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

_B = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for d in ("interface", "intelligence", "core"):
    sys.path.insert(0, os.path.join(_B, d))

import life_store as LS  # noqa: E402
import life_view as LV  # noqa: E402

try:
    import dashboard as D
    import guest_dashboard as G
except Exception:
    D = None
    G = None


def _make_jpeg(w=2600, h=1300) -> bytes:
    from PIL import Image
    img = Image.new("RGB", (w, h), (40, 160, 80))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=90)
    return buf.getvalue()


class LifeStoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.tmp.name, "daejang_life.db")
        self.pdir = os.path.join(self.tmp.name, "farm_photos")
        self.mdb = os.path.join(self.tmp.name, "manual_daily.db")
        con = sqlite3.connect(self.mdb)
        con.execute("CREATE TABLE daily_total (date TEXT PRIMARY KEY, broker TEXT, pnl INTEGER, note TEXT, created_at TEXT)")
        con.execute("INSERT INTO daily_total VALUES ('2026-12-18','키움',150000,'',''), ('2026-12-21','키움',250000,'',''), ('2026-12-17','한투',999999,'','')")
        con.commit()
        con.close()

    def tearDown(self):
        self.tmp.cleanup()

    def test_glucose(self):                  # ★ 12-25 🩸 혈당 — 식전·밤, 같은 날 같은 때 덮어씀, 숫자 범위, 7·30일 평균
        self.assertTrue(LS.add_glucose("2026-12-20", "식전", 120, path=self.db)["ok"])
        self.assertTrue(LS.add_glucose("2026-12-20", "식전", 110, "다시 잼", path=self.db)["ok"])     # 덮어씀
        self.assertTrue(LS.add_glucose("2026-12-24", "식전", 130, path=self.db)["ok"])
        self.assertTrue(LS.add_glucose("2026-12-24", "밤", 160, path=self.db)["ok"])
        self.assertFalse(LS.add_glucose("2026-12-24", "점심", 100, path=self.db)["ok"])
        self.assertFalse(LS.add_glucose("2026-12-24", "밤", 1200, path=self.db)["ok"])
        s = LS.glucose_summary(30, path=self.db, today="2026-12-25")
        self.assertEqual([(r["date"], r["slot"], r["value"]) for r in s["rows"]],
                         [("2026-12-20", "식전", 110), ("2026-12-24", "식전", 130), ("2026-12-24", "밤", 160)])
        self.assertEqual((s["stats"]["식전"]["avg7"], s["stats"]["식전"]["n"], s["stats"]["밤"]["max"]), (120, 2, 160))
        self.assertTrue(LS.delete_glucose(s["rows"][0]["id"], path=self.db)["ok"])
        self.assertEqual(len(LS.glucose_summary(30, path=self.db, today="2026-12-25")["rows"]), 2)

    def test_todo_lifecycle(self):
        self.assertTrue(LS.add_todo("지난 일", "2026-12-20", category="시골집", path=self.db)["ok"])
        r2 = LS.add_todo("오늘 일", "2026-12-22", "09:30", category="병원", path=self.db)
        self.assertTrue(LS.add_todo("3일 뒤", "2026-12-25", category="농사", path=self.db)["ok"])
        self.assertTrue(LS.add_todo("먼 일정", "2027-01-10", category="기타", path=self.db)["ok"])
        d = LS.list_todos(path=self.db, today="2026-12-22")
        self.assertEqual((d["counts"]["overdue"], d["counts"]["today"], d["counts"]["soon"], d["counts"]["active"]), (1, 1, 1, 4))
        LS.toggle_todo(r2["id"], True, path=self.db)
        d2 = LS.list_todos(path=self.db, today="2026-12-22")
        self.assertEqual((d2["counts"]["today"], d2["counts"]["done"]), (0, 1))
        LS.toggle_todo(r2["id"], False, path=self.db)
        self.assertEqual(LS.list_todos(path=self.db, today="2026-12-22")["counts"]["today"], 1)
        LS.update_todo(r2["id"], title="병원 수정", path=self.db)
        self.assertEqual(LS.list_todos(path=self.db, today="2026-12-22")["today_items"][0]["title"], "병원 수정")
        LS.delete_todo(r2["id"], path=self.db)
        self.assertEqual(LS.list_todos(path=self.db, today="2026-12-22")["counts"]["active"], 3)

    def test_money_summary_soft_delete_goal_and_kiwoom_ref(self):
        LS.add_ledger("2026-12-01", "입금", 3000000, "농협583", "수익 출금", "월급", path=self.db)
        e1 = LS.add_ledger("2026-12-05", "출금", 500000, "현대카드", "시골집", "각관", path=self.db)
        e2 = LS.add_ledger("2026-12-10", "출금", 100000, "현대카드", "식비", "마트", path=self.db)
        LS.add_ledger("2026-12-11", "이체", 400000, "농협448", "투자 이체", "이체", path=self.db)
        LS.add_goal("시골집 사이공간", 2000000, "시골집", path=self.db)

        s = LS.money_summary("2026-12", path=self.db, manual_db=self.mdb)
        self.assertEqual((s["income"], s["expense"], s["transfer"], s["net"]), (3000000, 600000, 400000, 2400000))
        self.assertEqual(s["goals"][0]["spent"], 500000)
        self.assertEqual(s["goals"][0]["pct"], 25.0)
        self.assertTrue(s["kiwoom_pnl"]["available"])
        self.assertEqual(s["kiwoom_pnl"]["pnl"], 400000)   # 키움만 합산(한투 제외)

        # ★ 12-27 계정 묶음: 계좌 소계 남은 금액 · 카드 사용 합계 · 목록 밖 계정은 거절
        g = s["by_group"]
        self.assertEqual((g["계좌"]["left"], g["카드"]["used"], g["현금"]["left"]), (2600000, 600000, 0))   # 농협448 이체 40만 보냄 → 빠짐
        self.assertEqual([i["account"] for i in g["계좌"]["items"]], ["농협583", "농협448", "하나은행주계좌"])
        self.assertFalse(LS.add_ledger("2026-12-12", "출금", 1000, "아무계좌", path=self.db)["ok"])
        LS.soft_delete_ledger(e2["id"], restore=False, path=self.db)
        s2 = LS.money_summary("2026-12", path=self.db, manual_db=self.mdb)
        self.assertEqual(s2["expense"], 500000)
        self.assertEqual(s2["deleted_count"], 1)
        LS.soft_delete_ledger(e2["id"], restore=True, path=self.db)
        LS.update_ledger(e1["id"], amount=600000, path=self.db)
        s3 = LS.money_summary("2026-12", path=self.db, manual_db=self.mdb)
        self.assertEqual(s3["expense"], 700000)
        self.assertEqual(s3["goals"][0]["spent"], 600000)

    def test_fixed_and_transfer(self):          # ★ 12-27 고정 지출 + 이체 받는 계정
        old_start, LS.FIXED_START_MONTH = LS.FIXED_START_MONTH, "2026-01"     # 시험은 12월에 — 시작 달 앞당김
        self.addCleanup(setattr, LS, "FIXED_START_MONTH", old_start)
        a = LS.add_fixed("전기-엄마집", None, "농협583", 15, "공과금", path=self.db)
        b = LS.add_fixed("보험료-KB", 70000, "하나은행주계좌", 25, "보험료", path=self.db)
        c = LS.add_fixed("현대카드 대금", None, "하나은행주계좌", 15, "카드대금", kind="이체", to_account="현대카드", path=self.db)
        self.assertTrue(a["ok"] and b["ok"] and c["ok"])
        self.assertFalse(LS.add_fixed("이상한", 1000, "아무계좌", 5, path=self.db)["ok"])
        LS.add_ledger("2026-12-01", "입금", 500000, "하나은행주계좌", path=self.db)
        LS.add_ledger("2026-12-03", "출금", 239000, "현대카드", "식비", path=self.db)
        s = LS.money_summary("2026-12", path=self.db, manual_db=self.mdb)
        F = s["fixed"]
        self.assertEqual((F["count"], F["done"], F["total_fixed"], F["unknown_amount"], F["left_known"]), (3, 0, 70000, 2, 70000))
        hana = [x for x in s["by_group"]["계좌"]["items"] if x["account"] == "하나은행주계좌"][0]
        self.assertEqual((hana["left"], hana["fixed_left"], hana["spendable"]), (500000, 70000, 430000))
        self.assertTrue(LS.pay_fixed(b["id"], 70000, "2026-12-26", path=self.db)["ok"])
        self.assertFalse(LS.pay_fixed(b["id"], 70000, "2026-12-27", path=self.db)["ok"])            # 같은 달 두 번 X
        self.assertTrue(LS.pay_fixed(c["id"], 239000, "2026-12-15", path=self.db)["ok"])           # 카드값 = 이체
        s2 = LS.money_summary("2026-12", path=self.db, manual_db=self.mdb)
        hana = [x for x in s2["by_group"]["계좌"]["items"] if x["account"] == "하나은행주계좌"][0]
        card = [x for x in s2["by_group"]["카드"]["items"] if x["account"] == "현대카드"][0]
        self.assertEqual(hana["left"], 500000 - 70000 - 239000)                                     # 보험 출금 + 카드값 이체 빠짐
        self.assertEqual((card["used"], card["paid"]), (239000, 239000))
        self.assertEqual(s2["expense"], 239000 + 70000)                                              # 카드값 이체는 지출에 안 겹침
        self.assertEqual(s2["fixed"]["done"], 2)
        self.assertFalse(LS.add_ledger("2026-12-20", "이체", 1000, "농협583", to_account="농협583", path=self.db)["ok"])
        # ★ 매달 바뀜: 지난달 실제로 어림 · 늘 같은데 금액 몰랐던 건 처음 낸 금액 기억
        v = LS.add_fixed("수도-테스트", None, "농협583", 30, "공과금", path=self.db, variable=True)
        LS.pay_fixed(v["id"], 12000, "2026-11-30", path=self.db)
        k = LS.add_fixed("KT-테스트", None, "농협583", 25, "통신", path=self.db)
        LS.pay_fixed(k["id"], 33000, "2026-11-25", path=self.db)
        F4 = {i["name"]: i for i in LS.money_summary("2026-12", path=self.db, manual_db=self.mdb)["fixed"]["items"]}
        self.assertEqual((F4["수도-테스트"]["last_actual"], F4["수도-테스트"]["estimate"]), (12000, 12000))
        self.assertEqual(F4["KT-테스트"]["amount"], 33000)
        LS.skip_fixed(a["id"], "2026-12", path=self.db)                                              # 이미 처리 표시
        F3 = LS.money_summary("2026-12", path=self.db, manual_db=self.mdb)["fixed"]
        self.assertEqual(F3["done"], 3); self.assertTrue([i for i in F3["items"] if i["id"] == a["id"]][0]["skipped"])
        LS.skip_fixed(a["id"], "2026-12", undo=True, path=self.db)
        self.assertEqual(LS.money_summary("2026-12", path=self.db, manual_db=self.mdb)["fixed"]["done"], 2)

    def test_fixed_not_started_before_jan(self):
        LS.add_fixed("전기-테스트", None, "농협583", 15, "공과금", path=self.db, variable=True)
        F = LS.money_summary("2026-12", path=self.db, manual_db=self.mdb)["fixed"]
        self.assertTrue(F["not_started"]); self.assertEqual((F["count"], F["registered"]), (0, 1))
        self.assertEqual(LS.money_summary("2027-01", path=self.db, manual_db=self.mdb)["fixed"]["count"], 1)

    def test_balance_is_cumulative(self):       # ★ 12-27 잔액 = 처음부터 누적(달이 바뀌어도 실제 통장과 맞게)
        LS.add_ledger("2026-12-22", "입금", 1000000, "농협583", path=self.db)
        LS.add_ledger("2026-12-24", "이체", 300000, "농협583", to_account="하나은행주계좌", path=self.db)
        LS.add_ledger("2027-01-05", "출금", 50000, "농협583", path=self.db)
        LS.add_ledger("2027-01-06", "출금", 20000, "현대카드", path=self.db)
        jan = {i["account"]: i for i in LS.money_summary("2027-01", path=self.db, manual_db=self.mdb)["by_group"]["계좌"]["items"]}
        self.assertEqual((jan["농협583"]["left"], jan["농협583"]["month_net"]), (650000, -50000))
        self.assertEqual(jan["하나은행주계좌"]["left"], 300000)
        dec = {i["account"]: i for i in LS.money_summary("2026-12", path=self.db, manual_db=self.mdb)["by_group"]["계좌"]["items"]}
        self.assertEqual(dec["농협583"]["left"], 700000)                                        # 12월 끝 잔액(1월 출금 안 들어감)
        card = LS.money_summary("2027-01", path=self.db, manual_db=self.mdb)["by_group"]["카드"]["items"][0]
        self.assertEqual((card["used"], card["unpaid"]), (20000, 20000))

    def test_farm_links_pnl_and_photos(self):
        pl = LS.add_plot("앞밭", 200, "고추", 2026, path=self.db)
        lg = LS.add_farm_log(
            "2026-05-03", "고추 정식", plot_id=pl["id"], crop="고추", stage="정식(아주심기)",
            material="모종", qty=300, unit="주", cost=120000,
            link_money=True, money_account="현대카드", link_todo=True, path=self.db,
        )
        self.assertTrue(lg["ok"] and lg["ledger_id"] and lg["todo_id"])
        self.assertEqual(LS.money_summary("2026-05", path=self.db, manual_db=self.mdb)["expense"], 120000)
        self.assertEqual(LS.list_todos(path=self.db, today="2026-05-01")["counts"]["soon"], 1)

        LS.add_farm_sale("2026-08-20", "고추", 520000, qty=20, unit="kg", buyer="농협", link_money=True, path=self.db)
        ov = LS.farm_overview(2026, path=self.db)
        self.assertEqual(ov["crop_pnl"][0]["profit"], 400000)

        # 사진 리사이즈·썸네일·비이미지 거부
        bad = LS.save_farm_photo(b"not an image", date="2026-05-03", path=self.db, pdir=self.pdir)
        self.assertFalse(bad["ok"])
        ph = LS.save_farm_photo(
            _make_jpeg(2600, 1300), date="2026-05-03", log_id=lg["id"], plot_id=pl["id"],
            tag="병충해", caption="잎 반점", path=self.db, pdir=self.pdir,
        )
        self.assertTrue(ph["ok"])
        self.assertEqual((ph["w"], ph["h"]), (2000, 1000))
        orig = LS.get_farm_photo_file(ph["id"], thumb=False, path=self.db, pdir=self.pdir)
        thumb = LS.get_farm_photo_file(ph["id"], thumb=True, path=self.db, pdir=self.pdir)
        self.assertIsNotNone(orig)
        self.assertIsNotNone(thumb)
        from PIL import Image
        with Image.open(thumb[0]) as im:
            self.assertLessEqual(max(im.size), 400)

        # 경로 탈출 차단
        con = sqlite3.connect(self.db)
        con.execute("UPDATE farm_photo SET path='../../etc/passwd' WHERE id=?", (ph["id"],))
        con.commit()
        con.close()
        self.assertIsNone(LS.get_farm_photo_file(ph["id"], thumb=False, path=self.db, pdir=self.pdir))

    def test_no_localstorage_in_life_views(self):
        for name, html in (("todo", LV.TODO_HTML), ("money", LV.MONEY_HTML), ("farm", LV.FARM_HTML), ("smartfarm", LV.SMARTFARM_HTML)):
            with self.subTest(page=name):
                self.assertNotIn("localStorage", html)
                self.assertNotIn("sessionStorage", html)


@unittest.skipIf(D is None or G is None, "flask 없음")
class LifeRoutesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old_db = os.environ.get("DAEJANG_LIFE_DB")
        self.old_pd = os.environ.get("DAEJANG_FARM_PHOTOS")
        os.environ["DAEJANG_LIFE_DB"] = os.path.join(self.tmp.name, "daejang_life.db")
        os.environ["DAEJANG_FARM_PHOTOS"] = os.path.join(self.tmp.name, "farm_photos")
        self.c = D.app.test_client()

    def tearDown(self):
        if self.old_db is None:
            os.environ.pop("DAEJANG_LIFE_DB", None)
        else:
            os.environ["DAEJANG_LIFE_DB"] = self.old_db
        if self.old_pd is None:
            os.environ.pop("DAEJANG_FARM_PHOTOS", None)
        else:
            os.environ["DAEJANG_FARM_PHOTOS"] = self.old_pd
        self.tmp.cleanup()

    def test_pages_home_and_pin_protection(self):
        home = self.c.get("/").get_data(as_text=True)
        # 12-31 개편: 홈엔 🏡 생활·🌾 농업 두 묶음, 옛 주소(/todo 등)는 그대로 열림
        for p in ("life", "agri"):
            self.assertIn(f'href="{p}"', home)
        for p in ("todo", "money", "farm", "smartfarm", "sugar", "life", "agri"):
            self.assertEqual(self.c.get(f"/{p}").status_code, 200)
        for g, t in (("life", "money"), ("life", "sugar"), ("agri", "smartfarm")):
            self.assertEqual(self.c.get(f"/{g}?t={t}").status_code, 200)
        self.assertIn("대장 할 일", home)
        self.assertIn("dtodo-pin", home)

        # PIN 없으면 전부 401
        with patch.object(D, "_pin_ok", side_effect=lambda d: d.get("pin") == "1234"):
            for ep in ("/api/pin_check", "/api/todo", "/api/todo/add", "/api/money", "/api/money/add",
                       "/api/farm/overview", "/api/farm/log/add", "/api/farm/photo/1", "/api/sugar", "/api/sugar/add",
                       "/api/money/fixed/add", "/api/money/fixed/pay",
                       "/api/sugar/del"):
                self.assertEqual(self.c.post(ep, json={"pin": "wrong"}).status_code, 401, ep)
            self.assertEqual(self.c.post("/api/pin_check", json={"pin": "1234"}).status_code, 200)
            self.assertTrue(self.c.post("/api/todo/add", json={"pin": "1234", "title": "테스트"}).get_json()["ok"])
            self.assertEqual(self.c.post("/api/todo", json={"pin": "1234"}).get_json()["counts"]["active"], 1)
            self.assertTrue(self.c.post("/api/sugar/add", json={"pin": "1234", "slot": "밤", "value": 140}).get_json()["ok"])
            self.assertEqual(self.c.post("/api/sugar", json={"pin": "1234"}).get_json()["rows"][0]["value"], 140)

    def test_guest_dashboard_has_no_life_routes(self):
        gc = G.app.test_client()
        ok = {"REMOTE_ADDR": "127.0.0.1"}
        for p in ("/todo", "/money", "/farm", "/smartfarm", "/sugar", "/api/sugar", "/api/pin_check",
                  "/api/todo", "/api/money", "/api/farm/overview", "/api/farm/photo/1"):
            self.assertEqual(gc.get(p, environ_base=ok).status_code, 404, p)
            self.assertEqual(gc.post(p, json={}, environ_base=ok).status_code, 404, p)


if __name__ == "__main__":
    unittest.main()
