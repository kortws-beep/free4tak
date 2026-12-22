"""★ 12-15 대장 '📥 붙여넣기' — 인포스탁 특징주 자르기·장부 저장(중복 막기)·세이브 마감 리포트 날짜·저장·덮어쓰기·PIN."""
import datetime
import os
import sqlite3
import sys
import tempfile
import unittest

_B = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for d in ("interface", "intelligence", "core"):
    sys.path.insert(0, os.path.join(_B, d))
import paste_ingest as P  # noqa: E402

SAMPLE = """제목 : 오전장 특징주★(코스피)

특징종목 이슈요약

유수홀딩스
(000700) 스틱인베스트먼트 공개매수 후 상장폐지에 상한가
▷공개매수설명서 전자공시. 주당 1만3,000원에 공개매수할 예정.
▷아울러 최대주주 변경 공시.
OCI홀딩스
(010060) 비중국 태양광 소재 장기공급계약 확대에 상승
▷투자의견 : BUY[신규], 목표주가 : 270,000원[신규]
(인포스탁 제공)
제목 : 오후장 특징주★(코스닥)
E8	(418620) 온톨로지 AI '넥시스' 기반 보안 시장공략 소식에 급등
▷동사는 언론을 통해 보안형 AI 시장 공략.
클래시스
(214150)
볼뉴머, 중국 NMPA 3등급 허가 소식에 급등
▷중국 프리미엄 RF 시장 진출.
Copyright ⓒ True&Live 증시뉴스점유율1위, 인포스탁
"""


# ★ 12-16 한투 HTS가 저장한 HTML(실제 파일 20261215_144355.html 모양 축소, CP949)
HANTU_HTML = ("<STYLE TYPE=\"TEXT/CSS\">BODY,TABLE,TD,TR{FONT-SIZE:10PT;}</STYLE>\r\n<table><tr><td>제목 :  오후장 특징주★(코스닥)</td></tr>"
              "<tr><td>특징종목</td><td>이슈요약</td></tr>"
              "<tr><td>액스비스<br>(0011A0)</td><td>FC-BGA 기판용 레이저 드릴링 장비 공급 계약 체결 소식에&nbsp; 급등<br>"
              "▷일부 언론에 따르면 단독 공급사로 채택.</td></tr>"
              "<tr><td>우양에이치씨<br>(101970)</td><td>10억원 규모 자사주 취득 신탁계약 체결 결정에  급등<br>▷공시.</td></tr>"
              "<tr><td>(인포스탁 제공)<br>Copyright ⓒ True&amp;Live 증시뉴스 점유율1위</td></tr></table>")


def _ledger(path):
    c = sqlite3.connect(path)
    c.execute("CREATE TABLE manual_feature (row_no INTEGER PRIMARY KEY, date TEXT, session TEXT, name TEXT, code TEXT, "
              "value_mil REAL, pct REAL, reason TEXT, target TEXT, source TEXT)")
    c.execute("INSERT INTO manual_feature VALUES (5,'2025-02-19','정규장','x','000001',NULL,NULL,'r',NULL,'대장 수기')")
    c.commit()
    c.close()


class Features(unittest.TestCase):
    def test_parse(self):
        r = P.parse_features(SAMPLE)
        self.assertEqual([(x["name"], x["code"], x["label"]) for x in r],
                         [("유수홀딩스", "000700", "오전장(코스피)"), ("OCI홀딩스", "010060", "오전장(코스피)"),
                          ("E8", "418620", "오후장(코스닥)"), ("클래시스", "214150", "오후장(코스닥)")])
        self.assertTrue(r[0]["reason"].startswith("스틱인베스트먼트 공개매수 후 상장폐지에 상한가 ▷공개매수설명서"))
        self.assertIn("▷아울러 최대주주 변경 공시.", r[0]["reason"])
        self.assertNotIn("OCI", r[0]["reason"])                                 # 다음 종목 이름이 상세로 안 섞임
        self.assertNotIn("인포스탁 제공", r[1]["reason"])
        self.assertEqual(r[3]["head"], "볼뉴머, 중국 NMPA 3등급 허가 소식에 급등")   # 이유가 코드 아랫줄로 떨어진 복사본
        self.assertNotIn("Copyright", r[3]["reason"])
        self.assertEqual(P.parse_features(""), [])

    def test_save_dedupe(self):
        d = tempfile.mkdtemp()
        db = os.path.join(d, "l.db")
        _ledger(db)
        rows = P.parse_features(SAMPLE)
        res = P.save_features(rows, "2026-12-14", db=db, master_db=os.path.join(d, "none.db"))
        self.assertEqual((res["saved"], res["skipped"]), (4, 0))
        res = P.save_features(rows, "2026-12-14", db=db, master_db=os.path.join(d, "none.db"))
        self.assertEqual((res["saved"], res["skipped"]), (0, 4))               # 같은 날 두 번 붙여도 한 번만
        c = sqlite3.connect(db)
        self.assertEqual(c.execute("SELECT MIN(row_no), COUNT(*) FROM manual_feature WHERE date='2026-12-14'").fetchone(), (6, 4))
        self.assertIn("오후장(코스닥)", c.execute("SELECT source FROM manual_feature WHERE code='418620'").fetchone()[0])
        with self.assertRaises(ValueError):
            P.save_features(rows, "12/14", db=db)


    def test_hantu_html(self):
        raw = HANTU_HTML.encode("cp949")
        self.assertRaises(UnicodeDecodeError, raw.decode, "utf-8")
        txt = P.html_to_text(P.decode_html_bytes(raw))
        self.assertNotIn("FONT-SIZE", txt)
        r = P.parse_features(txt)
        self.assertEqual([(x["name"], x["code"], x["label"]) for x in r],
                         [("액스비스", "0011A0", "오후장(코스닥)"), ("우양에이치씨", "101970", "오후장(코스닥)")])
        self.assertIn("▷일부 언론에 따르면", r[0]["reason"])
        self.assertNotIn("Copyright", r[1]["reason"])
        self.assertEqual(P.decode_html_bytes("가".encode("utf-8")), "가")
        self.assertEqual(P.date_from_filename("C:/x/20261215_144355.html"), "2026-12-15")
        self.assertIsNone(P.date_from_filename("특징주.html"))
        self.assertIsNone(P.date_from_filename("20261399_1.html"))
        d = tempfile.mkdtemp()
        db = os.path.join(d, "l.db")
        _ledger(db)
        P.save_features(r, "2026-12-15", db=db, master_db=os.path.join(d, "none.db"), via="한투")
        c = sqlite3.connect(db)
        self.assertIn("대장 한투 인포스탁", c.execute("SELECT source FROM manual_feature WHERE code='0011A0'").fetchone()[0])


class Close(unittest.TestCase):
    def test_date(self):
        self.assertEqual(P.guess_close_date("SAVE PICK\n·종합\nSAVE 마감 리포트｜ 26년 12월 14일 (월) - 텍스트\n금일"),
                         datetime.date(2026, 12, 14))
        self.assertIsNone(P.guess_close_date("날짜 없음"))
        self.assertEqual(P.default_close_date("날짜 없음", datetime.date(2026, 12, 15)), datetime.date(2026, 12, 14))
        self.assertEqual(P.default_close_date("x", datetime.date(2026, 12, 14)), datetime.date(2026, 12, 11))   # 월요일 → 금요일

    def test_save_and_overwrite(self):
        d = tempfile.mkdtemp()
        day = datetime.date(2026, 12, 14)
        body = "SAVE 마감 리포트 26년 12월 14일\n" + "금일 미국 증시는 하락 마감했습니다. " * 20
        self.assertFalse(P.save_close("짧음", day, pdf_dir=d)["ok"])
        self.assertTrue(P.save_close(body, day, pdf_dir=d)["ok"])
        self.assertTrue(os.path.exists(os.path.join(d, "20261214마감.txt")))
        r = P.save_close(body + "추가", day, pdf_dir=d)
        self.assertFalse(r["ok"]); self.assertEqual(r["exists"], ["20261214마감.txt"])
        open(os.path.join(d, "20261211마감.odt"), "w").write("x")
        self.assertTrue(P.save_close(body, datetime.date(2026, 12, 11), pdf_dir=d, overwrite=True)["ok"])
        self.assertTrue(os.path.exists(os.path.join(d, "20261211마감.odt.old")))    # 옛 파일은 치워서 둘이 안 섞임
        import saveticker_files
        self.assertEqual(saveticker_files.latest_close(datetime.date(2026, 12, 15), pdf_dir=d)[0], day)   # 날씨판이 읽음


class Routes(unittest.TestCase):
    def test_dashboard_paste_and_guest_absent(self):
        try:
            import dashboard as D
            import guest_dashboard as G
        except Exception as e:
            self.skipTest(str(e))
        d = tempfile.mkdtemp()
        db = os.path.join(d, "l.db")
        _ledger(db)
        old = (P.LEDGER_DB, P.MASTER_DB, os.environ.get("DASHBOARD_PIN"))
        P.LEDGER_DB, P.MASTER_DB = db, os.path.join(d, "none.db")
        os.environ["DASHBOARD_PIN"] = "4321"
        try:
            c = D.app.test_client()
            self.assertEqual(c.get("/paste").status_code, 200)
            r = c.post("/api/paste/features/preview", json={"text": SAMPLE, "date": "2026-12-14"}).get_json()
            self.assertEqual((len(r["rows"]), r["dup"]), (4, 0))
            self.assertFalse(c.post("/api/paste/features/save", json={"text": SAMPLE, "date": "2026-12-14", "pin": "0"}).get_json()["ok"])
            r = c.post("/api/paste/features/save", json={"text": SAMPLE, "date": "2026-12-14", "pin": "4321"}).get_json()
            self.assertEqual(r["saved"], 4)
            self.assertEqual(c.post("/api/paste/features/preview", json={"text": SAMPLE, "date": "2026-12-14"}).get_json()["dup"], 4)
            r = c.post("/api/paste/features/fromhtml", json={"files": [{"name": "20261215_144355.html", "html": HANTU_HTML}]}).get_json()
            self.assertEqual((r["date"], len(P.parse_features(r["text"]))), ("2026-12-15", 2))
            m = c.post("/api/paste/features/fromhtml", json={"files": [{"name": "20261215_1.html", "html": HANTU_HTML},
                                                                        {"name": "20261209_1.html", "html": HANTU_HTML},
                                                                        {"name": "빈.html", "html": "<p></p>"}]}).get_json()
            self.assertEqual([(f["name"], f["date"]) for f in m["files"]], [("20261215_1.html", "2026-12-15"), ("20261209_1.html", "2026-12-09")])
            self.assertEqual(m["dates"], ["2026-12-09", "2026-12-15"])          # 여러 날짜 → 파일마다 자기 날짜(화면이 날짜별로 저장)
            r = c.post("/api/paste/features/save", json={"text": r["text"], "date": "2026-12-15", "pin": "4321", "via": "한투"}).get_json()
            self.assertEqual(r["saved"], 2)
            self.assertEqual(sqlite3.connect(db).execute("SELECT COUNT(*) FROM manual_feature WHERE source LIKE '대장 한투%'").fetchone()[0], 2)
            r = c.post("/api/paste/close/preview", json={"text": "SAVE 마감 리포트｜ 26년 12월 14일 (월)"}).get_json()
            self.assertEqual((r["date"], r["guessed"]), ("2026-12-14", True))
        finally:
            P.LEDGER_DB, P.MASTER_DB = old[0], old[1]
            if old[2] is None:
                os.environ.pop("DASHBOARD_PIN", None)
            else:
                os.environ["DASHBOARD_PIN"] = old[2]
        g = G.app.test_client()
        ok = {"REMOTE_ADDR": "100.100.1.1"}
        self.assertEqual(g.get("/paste", environ_base=ok).status_code, 404)                       # 손님 화면엔 없음
        self.assertEqual(g.post("/api/paste/features/save", json={}, environ_base=ok).status_code, 404)
        self.assertFalse(any("paste" in str(r) for r in G.app.url_map.iter_rules()))



class ThemeTrend(unittest.TestCase):                  # ★ 12-21 인포스탁 테마동향(왜 올랐나/떨어졌나)
    TXT = """제목 :  오전장★테마동향
테마 동향
주 요 테 마
강세 테마
보안주(정보), S7(삼성전자/SK하이닉스 등), 원자력발전 등...
약세 테마
알래스카 LNG 관련주, 철강 중소형 등...
(인포스탁 제공)
특징 테마
이 슈 요 약
보안주(정보)/ 양자암호
금융권 잇단 해킹 속 해킹 우려 지속 등에 상승
▷최근 금융권 해킹.
▷이 같은 소식 속 금일 안랩, 드림시큐리티, 엑스게이트 등 보안주(정보)/ 양자암호 테마가 상승.
알래스카 LNG 관련주
한미 정상회담 소화 속 알래스카 LNG 불확실성 등에 하락
▷이 같은 소식에 KBI동양철관, 하이스틸 등 알래스카 LNG 관련주가 하락."""

    def test_parse_and_save(self):
        secs = P.parse_theme_trend(self.TXT)
        self.assertEqual(len(secs), 1)
        s = secs[0]
        self.assertEqual(s["session"], "오전장")
        self.assertEqual(s["strong"], ["보안주(정보)", "S7(삼성전자/SK하이닉스 등)", "원자력발전"])   # 괄호 안 쉼표·'등...' 처리
        self.assertEqual([(i["theme"], i["direction"]) for i in s["issues"]], [("보안주(정보)/ 양자암호", "상승"), ("알래스카 LNG 관련주", "하락")])
        self.assertEqual(s["issues"][0]["stocks"], ["안랩", "드림시큐리티", "엑스게이트"])
        self.assertEqual(P.parse_features(self.TXT), [])                                          # 특징주로 잘못 안 잘림
        db = os.path.join(tempfile.mkdtemp(), "l.db")
        self.assertEqual(P.save_theme_trend(secs, "2026-12-21", db=db), {"saved_secs": 1, "saved_issues": 2})
        self.assertEqual(P.save_theme_trend(secs, "2026-12-21", db=db)["saved_issues"], 2)        # 다시 올려도 덮어씀(중복 X)
        import sqlite3
        self.assertEqual(sqlite3.connect(db).execute("SELECT COUNT(*) FROM theme_issue").fetchone()[0], 2)

    def test_code_only_issue_gets_name(self):
        """★ 12-23 대장 — 개별 종목 이슈 '(011170)'에 종목명(마스터)을 붙임. 테마 이름·마스터에 없는 코드는 그대로."""
        import sqlite3
        mdb = os.path.join(tempfile.mkdtemp(), "m.db")
        c = sqlite3.connect(mdb); c.execute("CREATE TABLE kr_stock_master (code TEXT, name TEXT)")
        c.execute("INSERT INTO kr_stock_master VALUES ('011170', '롯데케미칼')"); c.commit(); c.close()
        self.assertEqual(P.code_theme_name("(011170)", mdb), "롯데케미칼(011170)")
        self.assertEqual(P.code_theme_name("(999999)", mdb), "(999999)")
        self.assertEqual(P.code_theme_name("원자력발전", mdb), "원자력발전")


if __name__ == "__main__":
    unittest.main()
