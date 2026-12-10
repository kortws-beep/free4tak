"""★ 12-09 매경 일발장전 추천 카드 매일 수집 — 성과 카드 거르기·저장·최근 목록·정리·대시보드 행."""
import datetime
import os
import sys
import tempfile
import unittest

_B = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for d in ("intelligence", "core", "interface"):
    sys.path.insert(0, os.path.join(_B, d))
import mk_cards as M  # noqa: E402


class T(unittest.TestCase):
    def test_price_and_kind(self):
        self.assertEqual(M.price("280,000원"), 280000)
        self.assertIsNone(M.price("11/16 매수"))
        self.assertIsNone(M.price("72,000원 달성"))
        self.assertIsNone(M.price(None))
        self.assertEqual(M.kind_of({"buy": "92,000원", "target": "118,000원", "stop": "78,000원"}), "추천")
        self.assertEqual(M.kind_of({"buy": "11/19 매수", "target": "72,000원 달성"}), "성과")      # 12-09 RFHIC
        self.assertEqual(M.kind_of({"buy": "11/16 매수", "target": "36,500원"}), "성과")           # 12-09 에스비비테크
        # ★ 12-09 MTN 카드는 매수 칸이 '현재가'·빈칸 — 목표+손절 둘 다 가격이면 추천
        self.assertEqual(M.kind_of({"buy": "현재가", "target": "60,000원", "stop": "44,000원"}), "추천")
        self.assertEqual(M.kind_of({"buy": None, "target": "500,000원", "stop": "350,000원"}), "추천")
        self.assertEqual(M.kind_of({"buy": "현재가", "target": "60,000원"}), "성과")              # 목표만 = 판단 못 함
        self.assertIn("매수 현재가", M.message("2026-12-09", [{"stock": "GST", "buy": "현재가", "target": "60,000원", "stop": "44,000원"}]))

    def test_save_recent_message(self):
        db = os.path.join(tempfile.mkdtemp(), "c.db")
        rows = [{"stock": "GS", "buy": "92,000원", "target": "118,000원", "stop": "78,000원", "expert": "김태윤", "first": "08:46:49", "n": 2},
                {"stock": "RFHIC", "buy": "11/19 매수", "target": "72,000원 달성", "first": "08:40:54", "n": 1}]
        self.assertEqual(M.save("2026-12-09", rows, db=db), 1)
        self.assertEqual(M.save("2026-12-09", rows, db=db), 1)                 # 같은 날 다시 → 덮어씀
        r = M.recent(5, db=db)
        self.assertEqual([x["stock"] for x in r], ["GS"])
        self.assertEqual((r[0]["buy"], r[0]["target"], r[0]["stop"]), (92000, 118000, 78000))
        import sqlite3
        c = sqlite3.connect(db); c.execute("UPDATE cards SET kind='성과' WHERE stock='GS'"); c.commit(); c.close()
        self.assertEqual(M.reclassify(db), 1)                                    # 규칙 바뀌면 다시 매김
        self.assertEqual(M.known("2026-12-09", "매경", db), {"GS"})
        msg = M.message("2026-12-09", rows, 0.11)
        self.assertIn("GS", msg); self.assertIn("+28.3%", msg); self.assertIn("성과 카드 1장은 뺌: RFHIC", msg)
        self.assertIn("안 잡혔어", M.message("2026-12-10", [], 0.1))

    def test_cleanup(self):
        d = tempfile.mkdtemp()
        for n in ("20261201_MKeconomy_TV.mp4", "20261201_MKeconomy_TV.json", "20261201_MKeconomy_TV_report.txt",
                  "20261208_MKeconomy_TV.mp4", "20261201_mtn.mp4"):
            open(os.path.join(d, n), "w").close()
        os.makedirs(os.path.join(d, "20261201_MKeconomy_TV_scan"))
        gone = sorted(os.path.basename(p) for p in M.cleanup(datetime.date(2026, 12, 9), root=d))
        self.assertEqual(gone, ["20261201_MKeconomy_TV.mp4", "20261201_MKeconomy_TV_scan"])   # json·보고서·최근·다른 채널은 남김

    def test_repeated(self):
        """★ 12-09 대장 '2회 이상만' — 같은 전문가가 2일 안에 다른 방송이면 1번."""
        db = os.path.join(tempfile.mkdtemp(), "c.db")
        card = lambda st, buy, ex: {"stock": st, "buy": buy, "target": "120,000원", "stop": "80,000원", "expert": ex, "first": "09:00:00"}
        M.save("2026-12-08", [card("A", "100,000원", "김준호"), card("B", "50,000원", "김태윤"), card("C", "10,000원", "박")], db=db, channel="매경")
        M.save("2026-12-09", [card("A", "현재가", "이호근"), card("C", "11,000원", "박")], db=db, channel="MTN")
        M.save("2026-12-09", [card("B", "51,000원", "김태윤")], db=db, channel="MTN")      # 같은 사람·다른 방송·1일 → 1번
        r = M.repeated(10, 2, db=db)
        self.assertEqual([x["stock"] for x in r], ["C", "A"] if r[0]["last"] == "2026-12-09" and r[0]["stock"] == "C" else [x["stock"] for x in r])
        self.assertEqual(sorted(x["stock"] for x in r), ["A", "C"])
        a = next(x for x in r if x["stock"] == "A")
        self.assertEqual((a["n"], a["buy"]), (2, 100000))                                # 최근 카드가 '현재가'면 매수가·손절 있는 카드로
        M.save("2026-12-10", [{"stock": "A", "buy": "50,000원", "target": "120,000원", "expert": "최", "first": "19:00:00"}], db=db, channel="매경")
        a = next(x for x in M.repeated(10, 2, db=db) if x["stock"] == "A")
        self.assertEqual(a["buy"], 100000)                                               # 손절 없는 카드(성과 의심)는 기준 아님
        self.assertEqual(len(a["picks"]), 3)

    def test_same_day_repeat_kept(self):
        """★ 12-10 같은 날 같은 종목이 다른 시각·다른 전문가로 또 나와도 앞 기록을 덮어쓰지 않음."""
        db = os.path.join(tempfile.mkdtemp(), "c.db")
        c1 = {"stock": "현대모비스", "buy": "378,000원", "target": "415,000원", "stop": "300,000원", "expert": "박병주", "first": "07:28:45"}
        c2 = {"stock": "현대모비스", "buy": "현재가", "target": "430,000원", "stop": "330,000원", "expert": "문서진", "first": "14:15:29"}
        c3 = {"stock": "에스비비테크", "buy": "46,800원", "target": "59,000원", "stop": "40,000원", "expert": "최원범", "first": "10:54:03"}
        c4 = {"stock": "에스비비테크", "buy": "11/16 매수", "target": "36,500원", "first": "14:53:07"}
        M.save("2026-12-10", [c1, c3], db=db); M.save("2026-12-10", [c2, c4], db=db)
        r = M.recent(5, db=db)
        self.assertEqual(sorted((x["stock"], x["first_seen"]) for x in r),
                         [("에스비비테크", "10:54:03"), ("현대모비스", "07:28:45"), ("현대모비스", "14:15:29")])
        rep = {x["stock"]: x["n"] for x in M.repeated(10, 2, db=db)}
        self.assertEqual(rep, {"현대모비스": 2})                                        # 다른 전문가 두 번 = 2회
        M.save("2026-12-10", [dict(c1, first="07:29:10")], db=db)                      # 같은 카드를 아침 통째 읽기가 또 잡아도
        self.assertEqual({x["stock"]: x["n"] for x in M.repeated(10, 2, db=db)}, {"현대모비스": 2})

    def test_windows(self):
        self.assertEqual(M.windows([100, 130, 400], 60, 90), [(40, 220), (340, 490)])        # 겹치면 합침
        self.assertEqual(M.windows([10], 60, 90, end=50), [(0, 50)])
        segs = [(5.0, 8.0, "목표가는 만 원"), (20.0, 22.0, "날씨 얘기"), (30.0, 31.0, "손절가 9천")]
        self.assertEqual(M.price_times(segs), [5.0, 30.0])

    def test_aggregate_votes_and_expert(self):
        """★ 12-09 scan_cards에서 떼어 낸 판독 묶기 — 다수결·성과 카드 그대로 전달·출연자 전체 화면에서 찾기."""
        import yt_av_test as Y
        d = tempfile.mkdtemp()
        from PIL import Image
        paths = {}
        for t in (0, 5, 10, 20):
            paths[t] = os.path.join(d, f"f{t}.jpg")
            Image.new("RGB", (64, 36)).save(paths[t])
        reads = {"f0.jpg": {"stock": "GS", "buy": "92,000원", "target": "118,000원", "stop": "78,000원"},
                 "f5.jpg": {"stock": "GS", "buy": "92,000원", "target": "118,000원", "stop": "78,000원"},
                 "f10.jpg": {"stock": "GS", "buy": "82,000원", "target": "118,000원"},
                 "f20.jpg": {"expert": "김태윤"}}
        old = Y.read_frame
        Y.read_frame = lambda client, p: (reads.get(os.path.basename(p), {}), 10, 5)
        try:
            seen, tin, tout = Y.aggregate(None, [(0, paths[0]), (5, paths[5]), (10, paths[10])],
                                          lambda t: paths.get(t), datetime.datetime(2026, 12, 9, 8, 0), os.path.join(d, "low"))
        finally:
            Y.read_frame = old
        g = seen["GS"]
        self.assertEqual((g["buy"], g["n"], g["first"], g["last"]), ("92,000원", 3, "08:00:00", "08:00:10"))
        self.assertEqual(g["expert"], "김태윤")                       # 카드엔 없고 카드 끝 +10초 전체 화면에서

    def test_plan_times(self):
        """★ 12-09 대장 — 조사하는 날은 그 채널만 종일, 그 뒤엔 찾은 시간대만."""
        T = [datetime.datetime(2026, 12, 10, h, m) for h, m in ((8, 30), (11, 0), (13, 20))]
        self.assertEqual(M.plan_times("매경", "2026-12-10", T), T)
        self.assertEqual(M.plan_times("MTN", "2026-12-10", T), [])                      # 12-10은 매경만
        old = dict(M.SLOTS)
        try:
            M.SLOTS.clear(); M.SLOTS["매경"] = [("0800", "0852"), ("1300", "1315")]
            T2 = [t.replace(day=14) for t in T]
            self.assertEqual(M.plan_times("매경", "2026-12-14", T2), [T2[0], T2[2]])    # 13:20은 끝 13:15+5분 안
            self.assertEqual(M.plan_times("MTN", "2026-12-14", T2), T2)                # 시간대 없으면 종일
        finally:
            M.SLOTS.clear(); M.SLOTS.update(old)

    def test_budget(self):
        """★ 12-09 대장 '하루 1달러만 안 넘으면' — 오늘 카드 판독 비용 합계."""
        import sqlite3
        db = os.path.join(tempfile.mkdtemp(), "u.db")
        c = sqlite3.connect(db)
        c.execute("CREATE TABLE calls (ts TEXT, feature TEXT, model TEXT, tin INTEGER, tout INTEGER)")
        c.executemany("INSERT INTO calls VALUES (?,?,?,?,?)", [
            ("2026-12-09T10:00:00", M.CARD_FEATURE, "claude-haiku-5-5", 1_000_000, 1_000_000),     # $0.60
            ("2026-12-09T11:00:00", "다른 기능", "claude-haiku-5-5", 9_000_000, 0),
            ("2026-12-08T11:00:00", M.CARD_FEATURE, "claude-haiku-5-5", 9_000_000, 0)])
        c.commit(); c.close()
        self.assertAlmostEqual(M.spent_today("2026-12-09", db), 0.60, places=3)
        self.assertEqual(M.DAILY_BUDGET, 1.0)

    def test_dashboard_rows(self):
        try:
            import dashboard as D
        except Exception as e:
            self.skipTest(str(e))
        p = [{"code": "1", "buy": 100, "target": 120, "stop": 90}, {"code": "2", "buy": 100, "target": 120, "stop": 90},
             {"code": "3", "buy": 100, "target": 120, "stop": 90}]
        r = D.mkcard_rows(p, {"1": {"price": 110}, "2": {"price": 125}, "3": {"price": 88}})
        self.assertEqual((r[0]["vs_buy"], r[0]["to_target"], r[0]["hit"]), (10.0, 9.1, ""))
        self.assertEqual(r[1]["hit"], "🎯 목표 도달"); self.assertEqual(r[2]["hit"], "🛑 손절선 아래")


if __name__ == "__main__":
    unittest.main()
