"""11-28 이벤트 허브 — 세이브티커 [경제지표] 해석, MTN 추출(가짜 AI), 출처 없으면 저장 안 함, 미리 사기 창 날짜, 달력 데이터."""
import datetime
import json
import os
import tempfile
import unittest

from _helpers import use_temp_cwd

_td = use_temp_cwd()
_tmp = _td.name
import money_weather  # noqa: E402
import event_hub      # noqa: E402

money_weather.DB_PATH = os.path.join(_tmp, "mw.db")
event_hub.STATE = os.path.join(_tmp, "state.json")

PDF_TXT = """[에너지]
WTI 81.69 → 84.15 ▲

[경제지표]
22:30 - 미국 - 10월 PCE가격지수 ★★★ 3.8% = (예상: 3.8% 이전: 3.6%)
22:30 – 미국 – 신규실업수당청구건수★★★ 189K ▼ (예상: 200K 이전: 203K)
00:00 – 미국 – 10월 신규주택판매★★★701K ▲ (예상: 650K 이전: 676K)
02:00 – 미국 – EIA 천연가스 재고 ★ - 24 ▼
04:00 - 미국 - 연준 베이지북 ★★★
 전일 요약
"""


class Hub(unittest.TestCase):
    def test_parse_saveticker(self):
        rows = event_hub.parse_saveticker(PDF_TXT, datetime.date(2026, 11, 27))
        self.assertEqual(rows[0][:4], ("2026-11-26", "22:30", "미국 10월 PCE가격지수", 3))      # 22:30 = PDF 전날 밤
        self.assertEqual(rows[2][:2], ("2026-11-27", "00:00"))                                  # 자정 넘으면 PDF 날
        self.assertEqual(len(rows), 5)
        self.assertEqual(event_hub._econ_rec("미국 신규실업수당청구건수"), "weekly")
        self.assertEqual(event_hub._econ_rec("미국 10월 PCE가격지수"), "monthly")
        self.assertEqual(event_hub._econ_rec("미국 3분기 실질GDP성장률"), "quarterly")

    def test_add_needs_source_and_fills(self):
        self.assertFalse(event_hub.add("2026-12-01", "기타", "제목", ""))
        self.assertTrue(event_hub.add("2026-12-01", "기타", "제목", "출처"))
        self.assertFalse(event_hub.add("2026-12-01", "기타", "제목", "출처", recurrence="oneoff"))  # 중복 → 빈 칸만 채움
        e = [x for x in event_hub.calendar_data("2026-11-01", "2026-12-31")["events"] if x["title"] == "제목"][0]
        self.assertEqual(e["recurrence"], "oneoff")

    def test_mtn_fake_ai(self):
        d = os.path.join(_tmp, "mtn")
        os.makedirs(d, exist_ok=True)
        event_hub.MTN_DIR = d
        with open(os.path.join(d, "2026-11-27.txt"), "w", encoding="utf-8") as f:
            f.write("방송 " * 1500)
        with open(os.path.join(d, "2026-11-27_전문가.txt"), "w", encoding="utf-8") as f:
            f.write("x")
        fake = lambda p: "설명\n" + json.dumps([
            {"date": "2026-12-16", "title": "美 12월 FOMC", "kind": "통화정책", "recurrence": "oneoff", "sectors": "", "quote": "12월 16일 FOMC"},
            {"date": "2026-12-02", "title": "美 11월 ISM", "kind": "경제지표", "recurrence": "monthly", "sectors": "", "quote": "다음 주 ISM"},
            {"date": None, "title": "젠슨 황 청문회", "kind": "돌발", "recurrence": "oneoff", "sectors": "반도체", "quote": "청문회"},
            {"date": "2026-12-01", "title": "출처 없는 것", "kind": "기타", "recurrence": "x"}], ensure_ascii=False)
        self.assertEqual(event_hub.pending_mtn_days(), ["2026-11-27"])
        self.assertEqual(event_hub.ingest_mtn("2026-11-27", ask=fake), 2)          # quote 없는 건 버림 · ★ 01-01 2주 안(ISM 5일 뒤)은 안 받음
        self.assertEqual(event_hub.pending_mtn_days(), [])
        ev = {e["title"]: e for e in event_hub.calendar_data("2026-11-01", "2026-12-31")["events"]}
        self.assertEqual(ev["美 12월 FOMC"]["recurrence"], "monthly")              # AI '돌발' 실수 바로잡음
        self.assertNotIn("美 11월 ISM", ev)                                          # ★ 01-01 대장: MTN은 2주 넘는 장기 일정만(가까운 건 세이브·인포스탁)
        self.assertEqual(ev["젠슨 황 청문회"]["date"], "2026-11-27")                 # 날짜 없는 건 '돌발' 뉴스만 방송 날로
        self.assertIn("MTN 아침 2026-11-27", ev["젠슨 황 청문회"]["source"])

    def test_mtn_chunks_and_undated_twin(self):          # ★ 12-14 긴 받아쓰기는 나눠 뽑고, 날짜 없는 같은 일정은 오늘로 넣지 않음
        d = os.path.join(_tmp, "mtn2")
        os.makedirs(d, exist_ok=True)
        event_hub.MTN_DIR = d
        with open(os.path.join(d, "2026-12-14.txt"), "w", encoding="utf-8") as f:
            f.write("가" * 45000)
        calls = []

        def fake(p):
            calls.append(len(p))
            if len(calls) == 1:
                return json.dumps([{"date": "2027-01-23", "title": "BOJ 금리 결정", "kind": "통화정책", "recurrence": "monthly", "quote": "1월 비오제이"}], ensure_ascii=False)
            return json.dumps([{"date": None, "title": "일본은행 금리 결정", "kind": "통화정책", "recurrence": "monthly", "quote": "비오제이 금리 결정"},
                               {"date": None, "title": "CES 2027", "kind": "학회·전시", "recurrence": "yearly", "quote": "CES 기대감"},
                               {"date": None, "title": "AI 에이전트 국내 출시", "kind": "기타", "recurrence": "oneoff", "quote": "AI 에이전트 출시"}], ensure_ascii=False)
        event_hub.ingest_mtn("2026-12-14", ask=fake)
        self.assertEqual(len(calls), 3)                                    # 4.5만 자 → 2만 자씩 3번
        ev = event_hub.calendar_data("2026-12-01", "2027-01-31")["events"]
        boj = [e["date"] for e in ev if "금리 결정" in e["title"]]
        self.assertEqual(boj, ["2027-01-23"])                              # 오늘(12-14)로 잘못 안 들어감
        # ★ 2027-01-01 대장: 날짜 없는 언급은 방송 날로 넣지 않음(CES 2027이 언급된 날마다 찍혔던 것)
        self.assertNotIn("2026-12-14", [e["date"] for e in ev if e["title"] in ("AI 에이전트 국내 출시", "CES 2027")])

    def test_archive_mtn_near(self):                     # ★ 2027-01-01 예전 규칙으로 들어온 MTN 2주 안 일정 → 보관 표(지우지 않음)
        import sqlite3
        db = os.path.join(_tmp, "arch.db")
        c = sqlite3.connect(db)
        c.execute("CREATE TABLE events (id INTEGER PRIMARY KEY AUTOINCREMENT, date TEXT, time_kst TEXT, kind TEXT, title TEXT, scope TEXT, impact TEXT, "
                  "source TEXT, created_at TEXT, recurrence TEXT DEFAULT '', sectors TEXT DEFAULT '', origin TEXT DEFAULT '', detail TEXT DEFAULT '', "
                  "stars TEXT DEFAULT '', reaction TEXT DEFAULT '')")
        rows = [("2026-12-17", "학회·전시", "CES 2027", "MTN 아침 2026-12-17: \"CES\"", "MTN"),           # 방송 날 = 날짜 → 옮김
                ("2026-12-20", "실적", "마이크론 실적", "MTN 아침 2026-12-14: \"마이크론\"", "MTN"),         # 6일 뒤 → 옮김
                ("2027-01-06", "학회·전시", "CES 2027 개막", "MTN 아침 2026-11-28: \"CES\"", "MTN"),        # 39일 뒤 장기 → 둠
                ("2026-12-02", "돌발", "워렌버핏 별세", "MTN 아침 2026-12-03: \"버핏\"", "MTN"),            # 돌발 → 둠
                ("2026-12-17", "경제지표", "美 PPI", "세이브티커 장전", "세이브티커")]                       # 다른 출처 → 둠
        c.executemany("INSERT INTO events (date, kind, title, source, origin) VALUES (?,?,?,?,?)", rows)
        c.commit(); c.close()
        self.assertEqual(event_hub.archive_mtn_near(db), 2)
        c = sqlite3.connect(db)
        self.assertEqual(sorted(r[0] for r in c.execute("SELECT title FROM events")), ["CES 2027 개막", "美 PPI", "워렌버핏 별세"])
        self.assertEqual(sorted(r[0] for r in c.execute("SELECT title FROM events_mtn_archive")), ["CES 2027", "마이크론 실적"])
        c.close()
        self.assertEqual(event_hub.archive_mtn_near(db), 0)                # 두 번 해도 그대로

    def test_windows_ces(self):
        w = [x for x in event_hub.windows(datetime.date(2026, 11, 28)) if x["event"] == "CES" and x["sector"] == "반도체"][0]
        self.assertEqual((w["date"], w["buy"], w["sell"], w["verdict"]), ("2027-01-06", "2026-12-04", "2026-12-30", "ok"))   # 표시·창 모두 한국 시간(美 1/5 → 1/6) 기준 — ★ 01-02 창도 1/6부터 셈(12-25·31·1-1 휴장 빼기)


    def test_cluster_same_events(self):
        E = lambda d, t, o="MTN": {"date": d, "title": t, "origin": o, "sectors": "반도체", "recurrence": "oneoff", "impact": "중간", "kind": "돌발"}
        ev = [E("2026-11-30", "美 사이버먼데이"), E("2026-11-30", "미국 사이버먼데이"),
              E("2026-12-01", "美 하원 젠슨황 비공개 조사"), E("2026-12-01", "젠슨 황 美 상하원 청문회"),
              E("2026-12-01", "젠슨황 하원 청문회"), E("2026-12-03", "美 상원은행위원회 젠슨황 청문회"),
              E("2026-12-01", "엔비디아 GTC 행사 개막"), E("2026-12-09", "젠슨황 하원 청문회")]   # 6일 뒤는 다른 묶음
        g = event_hub.cluster(ev)
        self.assertEqual([x["n"] for x in g], [2, 4, 1, 1])
        jh = g[1]
        self.assertEqual((jh["start"], jh["end"]), ("2026-12-01", "2026-12-03"))
        self.assertIn("젠슨", jh["title"])


    def test_stars_scale(self):
        self.assertEqual([event_hub._stars(z) for z in (0.5, 1.2, 1.9, 2.6)], [0, 1, 2, 3])


    def test_kst_dates(self):
        import event_calendar
        self.assertEqual(event_calendar.kst("CES", datetime.date(2027, 1, 5)), datetime.date(2027, 1, 6))
        self.assertEqual(event_calendar.kst("광군절", datetime.date(2026, 11, 11)), datetime.date(2026, 11, 11))
        self.assertIn("한국 시간", event_hub.mtn_prompt("x", "2026-11-28"))


    def test_after_windows_gwanggun(self):
        ws = {x["sector"]: x for x in event_hub.windows(datetime.date(2027, 10, 20)) if x["event"] == "광군절"}
        sell_on, rebuy = ws["화장품 전체(셀온)"], ws["화장품(재매수)"]
        self.assertEqual((sell_on["buy"], sell_on["sell"], sell_on["verdict"]), ("2027-11-10", "2027-11-12", "avoid"))  # 27-11-11 목
        self.assertEqual((rebuy["buy"], rebuy["sell"], rebuy["after"]), ("2027-11-12", "2027-11-17", True))


class SameEvent(unittest.TestCase):       # ★ 12-14 대장 '있는 건 스킵, 없는 건 추가' — 제목 달라도 같은 날 같은 일정은 하나로
    def test_skip_similar(self):
        self.assertTrue(event_hub.add("2030-12-15", "경제지표", "美 11월 PPI(생산자물가)", "세이브 주간", time_kst="22:30"))
        self.assertFalse(event_hub.add("2030-12-15", "경제지표", "11월 PPI 상승률", "세이브 장전", time_kst="22:30"))
        self.assertTrue(event_hub.add("2030-12-15", "경제지표", "美 11월 소매판매", "세이브 주간", time_kst="22:30"))   # 다른 지표
        self.assertTrue(event_hub.add("2030-12-18", "통화정책", "일본 기준금리 결정(BOJ)", "세이브 주간", time_kst="12:00"))
        self.assertFalse(event_hub.add("2030-12-18", "통화정책", "일본은행 금리 결정", "MTN"))
        self.assertTrue(event_hub.add("2030-12-16", "통화정책", "연준 보우먼 부의장 발언", "세이브 주간", time_kst="00:00"))
        self.assertTrue(event_hub.add("2030-12-16", "통화정책", "연준 보우먼 부의장 발언(3)", "세이브 주간", time_kst="23:00"))  # 같은 날 두 번
        self.assertTrue(event_hub.add("2030-12-17", "실적", "마이크론 실적", "MTN"))
        self.assertFalse(event_hub.add("2030-12-17", "실적", "마이크론 실적 발표", "세이브 장전", time_kst="06:00", sectors="메모리"))
        import sqlite3
        r = sqlite3.connect(money_weather.DB_PATH).execute("SELECT time_kst, sectors FROM events WHERE date='2030-12-17'").fetchall()
        self.assertEqual(r, [("06:00", "메모리")])                     # 있는 일정은 빈 칸만 채움
        # ★ 12-15 같은 날·같은 시각 + 이름 포함('오라클' = '오라클 실적(장후)') — 세이브 PDF 그림·대장 주간 캡처가 둘 다 들어왔었음
        self.assertTrue(event_hub.add("2030-12-15", "실적", "오라클 실적(장후)", "세이브 주간", time_kst="06:10"))
        self.assertFalse(event_hub.add("2030-12-15", "실적", "오라클", "세이브 PDF", time_kst="06:10"))
        self.assertTrue(event_hub.add("2030-12-15", "실적", "오라클", "세이브 PDF", time_kst="23:00"))   # 시각 다르면 따로

if __name__ == "__main__":
    unittest.main()
