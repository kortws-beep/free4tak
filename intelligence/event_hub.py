"""
event_hub.py — 이벤트 모으기·분류 허브 → 대시보드 📅 달력 (2026-11-28, 대장 "이벤트 수집 방법을 정해야 해")
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
대장: "0) 지난 2~3년 이벤트 정리 1) 세이브티커 자료의 이벤트 2) MTN 아침정리를 매일 수집해서 — 매년·매분기·매월 있는
이벤트인지, 특정(돌발) 이벤트인지 구분해 대응해야." + "대시보드에 1년치 달력 — 키움에서 '오늘 살 게 없네' 할 때
다가오는 이벤트를 보고 미리 선점."
저장소는 자금시장 날씨판의 이벤트 표(intelligence/money_weather.db · events, 출처 없으면 저장 안 함) 그대로 쓰고,
칸 3개를 더함: recurrence(주기: 매년·매분기·매월·매주·돌발) · sectors(관련 섹터) · origin(어디서 왔나) · detail(숫자·원문).
  ① 규칙 달력: intelligence/event_calendar.py(CES·블프·학회·연휴·실적시즌·연말배당…) → 매년/매분기
  ② 세이브티커 PDF(대장이 ~/다운로드에 받는 'YYYY년 M월 D일 (요일).pdf')의 [경제지표] — 전날 밤 미국 지표(★·실제/예상/이전).
     ⚠️ PDF 끝 '주요 일정' 칸은 11월 PDF에도 7월 13일 내용이 그대로라(세이브티커 틀 고정) 안 씀.
  ③ MTN 아침 받아쓰기(logs/mtn_morning/날짜.txt) → AI가 '방송에서 말한 일정·사건'만 뽑음(원문 문장을 출처로, 지어내기 금지).
  ④ 검증 결과(backtest/event_sector_validate.py --runup, 11-28): '미리 사기 창'(✅ 통과 · ❌ 피할 것)을 달력에 같이 표시.
매매 신호 아님 — 대장 판단 재료. 실행: venv/bin/python intelligence/event_hub.py [--rules] [--saveticker] [--mtn 날짜|all]
"""
import datetime
import glob
import json
import os
import re
import sqlite3
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_BASE = os.path.dirname(_HERE)
for _d in ("core", "intelligence"):
    if os.path.join(_BASE, _d) not in sys.path:
        sys.path.insert(0, os.path.join(_BASE, _d))

DB_PATH = os.path.join(_HERE, "money_weather.db")
PDF_DIR = os.path.expanduser("~/다운로드")
MTN_DIR = os.path.join(_BASE, "logs", "mtn_morning")
STATE = os.path.join(_HERE, "event_hub_state.json")
REC = {"yearly": "매년", "quarterly": "매분기", "monthly": "매월", "weekly": "매주", "oneoff": "돌발"}

# ④ 11-28 검증 결과(섹터 ETF 10년, KODEX200 대비, 가짜 날짜 대조) — (이벤트, 섹터, 매수 b거래일 전, 매도 s거래일 전, 판정, 근거)
WINDOWS = [
    ("CES", "반도체", 20, 3, "ok", "+3.3%p · 11년 중 9번 · 종목 단위(반도체_ 62종목)는 7/11"),
    ("CES", "IT", 10, 1, "ok", "+2.1%p · 11년 중 9번"),
    ("지스타", "게임", 10, 1, "ok", "+3.3%p · 9번 중 7번"),
    ("광군절", "아모레퍼시픽", 20, 3, "maybe", "평균 +6%p지만 이긴 해 8/12(몇 해 쏠림)"),
    ("JPM헬스케어", "헬스케어", 20, 3, "maybe", "평균 +3%p지만 이긴 해 6/11"),
    ("실적시즌", "반도체", 15, 3, "maybe", "+1%p · 47번 중 60%"),
    ("블랙프라이데이", "화장품·한국콜마", 15, 3, "avoid", "미리 사면 -3.6~-8%p(이긴 해 18~36%)"),
    ("광군절", "한국콜마", 15, 3, "avoid", "-2~-4%p(이긴 해 25~50%)"),
    # ★ 11-29 대장 경험칙 검증(광군제 12회) — 이벤트 '뒤' 창은 음수: -1 = 이벤트 뒤 첫 거래일 다음 날(이틀째)
    ("광군절", "아모레퍼시픽·실리콘투(브랜드·유통)", 5, 1, "maybe", "1주 전→전날 아모레 +1.4%p(8/12)·실리콘투 +3.0%p(4/6) — ODM(콜마)은 반대"),
    ("광군절", "화장품 전체(셀온)", 1, -1, "avoid", "직후 셀온: 전날→이틀째 화장품ETF -2.1·코스맥스 -3.4·실리콘투 -4.9%p, 이긴 해 2~5/12"),
    ("광군절", "화장품(재매수)", -1, -4, "maybe", "이틀째→닷새째 +0.6~+2.4%p(가짜 날짜보다 70~91%, 이긴 해 절반) — '아마존·티몰 1위' 기사 나오는 구간(대장)"),
    ("618", "화장품·아모레퍼시픽", 20, 3, "avoid", "-3.4~-7.4%p(이긴 해 8~36%)"),
    ("ESMO", "바이오·헬스케어", 10, 1, "avoid", "-3%p(이긴 해 10~20%)"),
    ("연말배당", "KT&G·KT·LG유플러스(배당락)", 10, 1, "avoid", "배당락 하루 -3~-8% — 단기 방패로 들지 말 것"),
]
RULE_REC = {"실적시즌": "quarterly"}
RULE_SECTORS = {"CES": "반도체·IT·로봇", "GTC": "반도체·로봇", "JPM헬스케어": "바이오·헬스케어", "AACR": "바이오",
                "ASCO": "바이오", "ESMO": "바이오", "블랙프라이데이": "화장품·의류OEM·유통", "광군절": "화장품·면세",
                "618": "화장품·면세", "지스타": "게임", "설연휴": "여행·유통", "추석연휴": "여행·유통",
                "연말배당": "은행·보험·통신·담배(배당락)", "실적시즌": "전 섹터(삼성전자 잠정실적 무렵)"}
ECON_REC = [(r"실업수당|EIA|시추기수|천연가스 재고|원유 재고", "weekly"), (r"GDP|분기", "quarterly"),
            (r"FOMC|금리 ?결정|베이지북|의사록", "monthly"),
            (r"CPI|PCE|PPI|고용|비농업|실업률|소매판매|PMI|ISM|주택|내구재|산업생산|소비자 ?신뢰|심리|JOLTS|무역", "monthly"),
            (r"국채 입찰", "weekly")]


def _conn():
    import money_weather
    c = money_weather._conn()
    cols = {r[1] for r in c.execute("PRAGMA table_info(events)")}
    for col in ("recurrence", "sectors", "origin", "detail", "stars", "reaction"):
        if col not in cols:
            c.execute(f"ALTER TABLE events ADD COLUMN {col} TEXT DEFAULT ''")
    c.commit()
    return c


def add(date, kind, title, source, recurrence="", sectors="", origin="", detail="", time_kst="", impact="",
        exact: bool = False) -> bool:
    """출처 없으면 저장 안 함(날씨판 규칙 그대로). 이미 있으면 빈 칸만 채움.
    exact=True면 제목이 똑같을 때만 같은 일정(★ 12-23 인포스탁 '○○ 추가상장(CB전환)'처럼 회사만 다른 줄이 비슷하다고 합쳐졌음)."""
    if not (date and kind and title and source):
        return False
    c = _conn()
    try:
        # ★ 12-14 대장 "월요일엔 대장 주간 캡처, 화요일부터 세이브 장전·MTN 07시 — 있는 건 스킵, 없는 건 추가":
        #   제목 글자가 달라도(예: '美 11월 PPI(생산자물가)'·'11월 PPI 상승률') 같은 날 같은 일정이면 새로 안 넣고 빈 칸(시각·분야·설명)만 채움
        if exact:
            r = c.execute("SELECT rowid FROM events WHERE date=? AND title=?", (date, title)).fetchone()
            same = r[0] if r else None
        else:
            same = _find_same(c, date, title, time_kst)
        if same:
            c.execute("UPDATE events SET time_kst=COALESCE(NULLIF(time_kst,''),?), recurrence=COALESCE(NULLIF(recurrence,''),?), "
                      "sectors=COALESCE(NULLIF(sectors,''),?), detail=COALESCE(NULLIF(detail,''),?), impact=COALESCE(NULLIF(impact,''),?) "
                      "WHERE rowid=?", (time_kst, recurrence, sectors, detail, impact, same))
            c.commit()
            return False
        cur = c.execute("INSERT OR IGNORE INTO events (date, time_kst, kind, title, scope, impact, source, created_at, recurrence, "
                        "sectors, origin, detail) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                        (date, time_kst, kind, title, sectors, impact, source,
                         datetime.datetime.now().isoformat(timespec="seconds"), recurrence, sectors, origin, detail))
        if cur.rowcount == 0:
            c.execute("UPDATE events SET recurrence=COALESCE(NULLIF(recurrence,''),?), sectors=COALESCE(NULLIF(sectors,''),?), "
                      "origin=COALESCE(NULLIF(origin,''),?), detail=COALESCE(NULLIF(detail,''),?) WHERE date=? AND kind=? AND title=?",
                      (recurrence, sectors, origin, detail, date, kind, title))
        c.commit()
        return cur.rowcount > 0
    finally:
        c.close()


# ── ① 규칙 달력 ─────────────────────────────────────────
def seed_rules(y0=None, y1=None) -> int:
    import event_calendar
    today = datetime.date.today()
    y0, y1 = y0 or today.year - 2, y1 or today.year + 1
    n = 0
    for name, dates in event_calendar.events(y0, y1).items():
        for d in dates:
            us = name in event_calendar.US_EVENTS
            n += add(event_calendar.kst(name, d).isoformat(), "정기", name, "event_calendar.py(규칙·공식 일정, 학회·전시는 ±수일)",
                     recurrence=RULE_REC.get(name, "yearly"), sectors=RULE_SECTORS.get(name, ""), origin="규칙", impact="중간",
                     detail=f"미국 현지 {d.month}/{d.day} → 한국 시간 다음 날 새벽부터" if us else "")
    try:   # FOMC·금통위도 주기 칸 채우기
        c = _conn()
        c.execute("UPDATE events SET recurrence='monthly', origin=COALESCE(NULLIF(origin,''),'매크로 일정') "
                  "WHERE kind IN ('FOMC','금통위') AND COALESCE(recurrence,'')=''")
        c.commit()
        c.close()
    except Exception as e:
        print(f"⚠️ FOMC 주기 채우기 실패: {e}")
    return n


# ── ② 세이브티커 PDF ────────────────────────────────────
def _pdf_date(path):
    m = re.search(r"(\d{4})년\s*(\d{1,2})월\s*(\d{1,2})일", os.path.basename(path))
    return datetime.date(int(m.group(1)), int(m.group(2)), int(m.group(3))) if m else None


def parse_saveticker(text: str, pdf_day: datetime.date) -> list:
    """[경제지표] 칸 → [(date, time, 제목, 별개수, detail)] — 12시 이후 발표는 PDF 전날 밤(한국 시각)."""
    out = []
    sec = re.search(r"\[경제지표\](.*?)(?:\n\s*\n\s*\n|전일 요약|오늘의 소식)", text, re.S)
    if not sec:
        return out
    for line in sec.group(1).splitlines():
        m = re.match(r"\s*(\d{1,2}):(\d{2})\s*[-–]\s*([^-–]+?)\s*[-–]\s*(.+?)\s*(★+)\s*(.*)$", line)
        if not m:
            continue
        hh, mm, country, title, stars, rest = m.groups()
        day = pdf_day - datetime.timedelta(days=1) if int(hh) >= 12 else pdf_day
        out.append((day.isoformat(), f"{int(hh):02d}:{mm}", f"{country.strip()} {re.sub(r'\\s+', ' ', title).strip()}",
                    len(stars), re.sub(r"\s+", " ", rest).strip()))
    return out


def _econ_rec(title):
    for pat, rec in ECON_REC:
        if re.search(pat, title):
            return rec
    return "monthly"


# ★ 12-10 대장 "세이브 PDF 32쪽 '이번 주 핵심 일정'에 CPI가 있는데 달력에 반영 안 됨" — 그 쪽은 '그림'이고 밑에 깔린 글자층만
#   7월 내용 그대로라, 11-28 누리가 글자만 보고 "매일 7월 13일 고정 → 안 씀"으로 잘못 판단했었음 → 그 쪽을 그림으로 읽음
#   (PDF당 그림 1장 하이쿠, 몇 원). 글자층의 'N월 N주 차 주요 일정' 문구로 쪽을 찾음.
WEEKLY_PROMPT = """증권 리포트의 '이번 주 핵심 일정(WEEKLY HIGHLIGHTS)' 그림이야. 그림에 보이는 것만 옮겨(추측 금지).
JSON 하나로만: {"start": "YYYY.MM.DD(그림의 기간 시작)", "end": "YYYY.MM.DD", "items": [
 {"kind": "실적|금리|경제지표|이벤트", "title": "이름 그대로(나라 표시가 있으면 포함)", "date": "MM.DD 또는 null",
  "dow": "요일 글자(월~금, '수~목'처럼 범위면 첫 요일) 또는 null", "time": "HH:MM 또는 null", "stars": 별 개수 0~3}]}"""
WEEKLY_KIND = {"실적": "실적", "금리": "통화정책", "경제지표": "경제지표", "이벤트": "기타"}


def weekly_page(path: str):
    """글자층에 'N월 N주 차 주요 일정'이 있는 쪽 번호(그 쪽 그림이 진짜 이번 주 일정). 없으면 None."""
    import subprocess
    try:
        n = int(re.search(r"Pages:\s+(\d+)", subprocess.run(["pdfinfo", path], capture_output=True, text=True).stdout).group(1))
    except Exception:
        return None
    for p in range(max(1, n - 8), n + 1):
        t = subprocess.run(["pdftotext", "-f", str(p), "-l", str(p), path, "-"], capture_output=True, text=True).stdout
        if re.search(r"\d+\s*월\s*\d+\s*주\s*차\s*주요\s*일정", t):
            return p
    return None


def weekly_items(js: dict) -> list:
    """그림 판독 JSON → [(date, time, kind, title, stars)] (요일만 있으면 기간 시작 주의 그 요일)."""
    out = []
    try:
        start = datetime.datetime.strptime(js.get("start", ""), "%Y.%m.%d").date()
    except ValueError:
        return out
    dows = "월화수목금토일"
    for it in js.get("items") or []:
        title = re.sub(r"\s*·\s*", "·", re.sub(r"\s+", " ", str(it.get("title") or ""))).strip()   # '3 · 10' = '3·10'
        kind = WEEKLY_KIND.get(str(it.get("kind") or "").strip())
        if not title or not kind:
            continue
        d = None
        m = re.match(r"(\d{1,2})\.(\d{1,2})", str(it.get("date") or ""))
        if m:
            d = datetime.date(start.year + (1 if int(m.group(1)) < start.month else 0), int(m.group(1)), int(m.group(2)))
        elif it.get("dow") and str(it["dow"])[0] in dows:
            d = start + datetime.timedelta(days=(dows.index(str(it["dow"])[0]) - start.weekday()) % 7)
        if not d:
            continue
        if kind == "통화정책" and not re.search(r"금리|FOMC|통화", title):
            title += " 기준금리 결정"            # 그림엔 '캐나다'만 적혀 있음
        tm = str(it.get("time") or "")
        out.append((d.isoformat(), tm if re.fullmatch(r"\d{2}:\d{2}", tm) else "", kind, title, int(it.get("stars") or 0)))
    return out


def ingest_weekly(path: str, read=None) -> int:
    """PDF 하나의 '이번 주 핵심 일정' 그림 → 달력. read(png경로) → JSON dict (기본: 하이쿠)."""
    import subprocess
    import tempfile
    p = weekly_page(path)
    if not p:
        return 0
    with tempfile.TemporaryDirectory() as td:
        subprocess.run(["pdftoppm", "-f", str(p), "-l", str(p), "-r", "110", "-png", path, os.path.join(td, "w")], check=False)
        pngs = glob.glob(os.path.join(td, "w*.png"))
        if not pngs:
            return 0
        js = (read or _read_weekly_png)(pngs[0])
    n = 0
    src = f"세이브티커 {os.path.basename(path)} 이번 주 핵심 일정(그림)"
    for date, tm, kind, title, stars in weekly_items(js or {}):
        n += add(date, kind, title, src, origin="세이브티커 주간", time_kst=tm,
                 impact="높음" if stars >= 3 else ("중간" if stars == 2 else ""), detail=f"별 {stars}개" if stars else "")
    return n


def _read_weekly_png(png: str) -> dict:
    import base64
    import anthropic
    from common_utils import extract_claude_text
    b64 = base64.standard_b64encode(open(png, "rb").read()).decode()
    res = anthropic.Anthropic().messages.create(
        model="claude-haiku-5-5", max_tokens=8000, output_config={"effort": "low"},
        messages=[{"role": "user", "content": [{"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": b64}},
                                               {"type": "text", "text": WEEKLY_PROMPT}]}])
    txt = extract_claude_text(res)
    try:
        return json.loads(txt[txt.find("{"): txt.rfind("}") + 1])
    except ValueError:
        return {}


def ingest_saveticker(pdf_dir=PDF_DIR) -> int:
    st = _state()
    done = set(st.get("pdf", []))
    wdone = set(st.get("weekly", []))
    if "weekly" not in st:                 # ★ 12-10 처음 켤 때는 최근 7일 PDF만 그림 읽기(옛 주는 지나간 일정이라 안 읽음)
        cut = (datetime.date.today() - datetime.timedelta(days=7)).isoformat()
        wdone = {os.path.basename(p) for p in glob.glob(os.path.join(pdf_dir, "*년*월*일*.pdf"))
                 if (_pdf_date(p) or datetime.date.min).isoformat() < cut}
    n = 0
    import saveticker_files
    paths = sorted(glob.glob(os.path.join(pdf_dir, "*년*월*일*.pdf")))
    paths += [p for _, p in saveticker_files.close_files(pdf_dir) if p not in paths]   # ★ 11-29 마감 리포트(ODT)도
    for path in paths:
        base = os.path.basename(path)
        day = _pdf_date(path) or saveticker_files.date_in_name(path)
        if base.endswith(".pdf") and base not in wdone and "마감" not in base:
            try:
                n += ingest_weekly(path)
            except Exception as e:
                print(f"⚠️ [이벤트 허브] 이번 주 핵심 일정 그림 읽기 실패 {base}: {e}")
            wdone.add(base)
        if not day or base in done:
            continue
        if "마감" in base:
            day = day + datetime.timedelta(days=1)     # 마감 리포트 날짜 = 미국 장 날 → 한국에서 보는 다음 날 기준으로 시각 계산
        text = saveticker_files.text_of(path)
        if not text:
            continue
        for date, tm, title, stars, detail in parse_saveticker(text, day):
            if stars < 2:
                continue
            n += add(date, "경제지표", title, f"세이브티커 {base}", recurrence=_econ_rec(title), origin="세이브티커",
                     detail=detail, time_kst=tm, impact="높음" if stars >= 3 else "중간")
        done.add(base)
    st["pdf"] = sorted(done)
    st["weekly"] = sorted(wdone)
    _save_state(st)
    return n


# ── ③ MTN 아침 받아쓰기 ─────────────────────────────────
def mtn_prompt(text: str, today: str) -> str:
    return (
        f"오늘은 {today}(한국 시각)야. 아래는 MTN 아침 증시 방송을 받아쓴 원문이야(음성 인식이라 오타 있음).\n"
        "★ 날짜는 전부 **한국 시간** 기준으로 적어 — 미국 일정(FOMC·실적·지표·청문회 등)은 한국에서 결과를 보는 날로: "
        "미국 장 마감 뒤·미국 낮~밤 발표면 한국 날짜로 다음 날(예: 美 12/9 FOMC 발표 → 12-10). 방송이 이미 한국 시간으로 말했으면 그대로.\n"
        "방송에서 **실제로 말한** 시장 일정·사건만 뽑아 JSON 배열로만 답해. 설명 문장 없이 JSON만.\n"
        "각 항목: {\"date\":\"YYYY-MM-DD\"(방송에서 말한 날짜 — '오늘'은 위 날짜, '이번 주 목요일'처럼 말하면 계산. "
        "★ 이 글에서 날짜·요일을 직접 말하지 않았으면 추측하지 말고 null),"
        " \"title\":\"짧은 이름(예: 엔비디아 실적 발표, 美 10월 CPI, 젠슨황 복귀)\","
        " \"kind\":\"실적|경제지표|통화정책|정책·규제|학회·전시|쇼핑|IPO·상장|돌발|기타\","
        " \"recurrence\":\"yearly|quarterly|monthly|weekly|oneoff\"(정해진 주기로 반복되면 그 주기, 그때만 일어난 사건이면 oneoff),"
        " \"sectors\":\"관련 섹터(방송이 말한 것만, 없으면 빈 문자열)\","
        " \"quote\":\"근거가 된 원문 문장 그대로(40자 안팎)\"}\n"
        "★ 방송의 '이번 주 일정'·'주목할 이슈'·'주간 일정' 코너에 나온 항목은 하나도 빼지 말고 전부(실적·물가·금리 결정·청문회·락업·출시·만기 등). "
        "방송이 '오늘'이라고 한 일정은 오늘 날짜로.\n"
        "규칙: 방송에 없는 일정·날짜는 절대 지어내지 마. 광고·회원 모집은 빼. 이미 지나간 사건도 방송이 그날 시장 재료로 말했으면 넣어.\n"
        "같은 일정이 여러 번 나오면 한 번만. 없으면 [].\n\n[받아쓰기]\n" + text[:60000])


def _ask(prompt: str) -> str:
    import anthropic
    from common_utils import extract_claude_text
    client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
    # ★ 11-28 실측: 받아쓰기 4.8만 토큰 입력에 6000이면 생각(thinking)만 하다 끝남(본문 0) → 넉넉히 + 스트리밍(긴 응답 타임아웃 방지)
    with client.messages.stream(model=os.getenv("ANTHROPIC_MODEL", "claude-sonnet-5"), max_tokens=20000,
                                messages=[{"role": "user", "content": prompt}]) as stream:
        res = stream.get_final_message()
    return extract_claude_text(res)


def parse_items(raw: str) -> list:
    m = re.search(r"\[.*\]", raw or "", re.S)
    if not m:
        return []
    try:
        items = json.loads(m.group(0))
    except ValueError:
        return []
    return [x for x in items if isinstance(x, dict) and x.get("title") and x.get("quote")]


MTN_MIN_AHEAD = 14          # ★ 2027-01-01 대장: MTN은 2주 넘는 장기 일정만


def archive_mtn_near(db: str = None) -> int:
    """★ 2027-01-01 예전 규칙으로 들어온 MTN '2주 안' 일정(돌발 빼고)을 events_mtn_archive로 옮김(지우지 않음 — 되돌릴 수 있게).
    방송 날 = 기준(source 'MTN 아침 YYYY-MM-DD'), 그날~13일 뒤 날짜. 지난 뉴스·장기 일정·다른 출처는 그대로."""
    c = sqlite3.connect(db, timeout=30) if db else _conn()
    try:
        c.execute("CREATE TABLE IF NOT EXISTS events_mtn_archive AS SELECT *, '' AS archived_at, '' AS why FROM events WHERE 0")
        rows = c.execute("SELECT rowid, date, kind, source FROM events WHERE origin='MTN' AND kind<>'돌발'").fetchall()
        ids = []
        for rid, date, kind, src in rows:
            m = re.search(r"MTN 아침 (\d{4}-\d{2}-\d{2})", src or "")
            if not m:
                continue
            gap = (datetime.date.fromisoformat(date) - datetime.date.fromisoformat(m.group(1))).days
            if 0 <= gap < MTN_MIN_AHEAD:
                ids.append(rid)
        now = datetime.datetime.now().isoformat(timespec="seconds")
        for rid in ids:
            c.execute("INSERT INTO events_mtn_archive SELECT *, ?, 'MTN 2주 안 일정(2027-01-01 규칙)' FROM events WHERE rowid=?", (now, rid))
            c.execute("DELETE FROM events WHERE rowid=?", (rid,))
        c.commit()
        return len(ids)
    finally:
        c.close()


def ingest_mtn(day: str, ask=None) -> int:
    files = [f for f in glob.glob(os.path.join(MTN_DIR, f"{day}*.txt")) if "전문가" not in f]
    if not files:
        return 0
    with open(files[0], encoding="utf-8") as f:
        text = f.read()
    if len(text) < 2000:
        return 0
    # ★ 12-14 대장 — 받아쓰기 한 번에 넣으면 '이번 주 일정' 코너 항목(오라클·마이크론·PPI·BOJ…)을 많이 빠뜨림 → 2만 자씩 나눠(앞뒤 2천 자 겹침)
    #   여러 번 뽑고, 같은 일정은 add()의 _find_same이 하나로 합침(있는 건 빈 칸만 채움)
    items = []
    step, over = 20000, 2000
    for i in range(0, len(text), step):
        items += parse_items((ask or _ask)(mtn_prompt(text[max(0, i - over):i + step], day)))
    # 날짜 없는 항목이 날짜 있는 같은 일정과 겹치면 버림(안 그러면 '오늘'로 잘못 들어감 — 12-14 PPI·BOJ·미중정상회담 실측)
    dated = [x for x in items if x.get("date")]
    items = dated + [x for x in items if not x.get("date") and not any(_same(x, y) for y in dated)]
    n = 0
    d0 = datetime.date.fromisoformat(day)
    for x in items:
        # ★ 2027-01-01 대장 "MTN은 받아쓰기라 그 일정이 올 때까지 매일 언급 → 산만·부정확 — MTN은 2주 넘는 장기 일정, 세이브는 월요일 1주·당일, 인포스탁은 다음 날":
        #   ① 날짜 못 뽑은 항목은 버림(예전엔 '방송 날'로 넣어 CES 2027이 언급된 날 7곳에 찍혔음) — 돌발 뉴스만 그날로
        #   ② 2주 안 일정은 안 받음(세이브·인포스탁 몫) — 돌발(이미 난 뉴스)은 계속 받음(대장 "얘 때문에 달리는구나" 참조용)
        date = x.get("date")
        if not date or not re.match(r"\d{4}-\d{2}-\d{2}$", str(date)):
            if x.get("kind") != "돌발":
                continue
            date = day
        if x.get("kind") != "돌발" and 0 <= (datetime.date.fromisoformat(date) - d0).days < MTN_MIN_AHEAD:
            continue
        rec = x.get("recurrence") if x.get("recurrence") in REC else "oneoff"
        if x.get("kind") in ("경제지표", "통화정책") and any(re.search(p, str(x["title"])) for p, _ in ECON_REC):
            rec = _econ_rec(str(x["title"]))      # FOMC·CPI·고용 같은 정기 지표를 AI가 '돌발'로 붙이는 실수 바로잡기
        n += add(date, x.get("kind") or "기타", str(x["title"])[:80], f"MTN 아침 {day}: \"{str(x['quote'])[:80]}\"",
                 recurrence=rec, sectors=str(x.get("sectors") or "")[:60], origin="MTN", impact="중간")
    st = _state()
    st.setdefault("mtn", [])
    if day not in st["mtn"]:
        st["mtn"].append(day)
    _save_state(st)
    return n


def pending_mtn_days() -> list:
    done = set(_state().get("mtn", []))
    days = sorted({os.path.basename(f)[:10] for f in glob.glob(os.path.join(MTN_DIR, "*.txt")) if "전문가" not in f})
    return [d for d in days if d not in done]


# ── 상태·조회 ───────────────────────────────────────────
def _state() -> dict:
    try:
        with open(STATE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _save_state(st: dict):
    tmp = STATE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False)
    os.replace(tmp, STATE)


def windows(today: datetime.date = None, ahead: int = 120) -> list:
    """앞으로 ahead일 안 이벤트의 '미리 사기 창' [{event, date, sector, buy, sell, verdict, why}] — 거래일 근사(주말 빼기)."""
    import event_calendar
    today = today or datetime.date.today()
    evs = event_calendar.events(today.year, today.year + 1)
    out = []
    for ev, sec, b, s, verdict, why in WINDOWS:
        for d in evs.get(ev, []):
            if not (today - datetime.timedelta(days=5) <= d <= today + datetime.timedelta(days=ahead)):
                continue
            anchor = event_calendar.kst(ev, d)             # ★ 2027-01-02 美 행사는 한국 반응일(다음 날) 기준 — 전엔 현지 날짜라 창이 하루 일찍(VBT #56과 맞춤)
            if ev == "연말배당":
                anchor = d - datetime.timedelta(days=1)
            out.append({"event": ev, "date": event_calendar.kst(ev, d).isoformat(), "sector": sec, "verdict": verdict, "why": why,
                        "buy": _shift(anchor, b).isoformat(), "sell": _shift(anchor, s).isoformat(), "after": b < 0})
    return sorted(out, key=lambda x: x["buy"])


# 한국장 쉬는 날(주말 외) — 미리 사기 창 날짜 계산용. ★ 2027-01-02 2027년 전부 채움(대체공휴일 포함 — KRX 확정 공지 나오면 대조)
KR_CLOSED = {"2026-12-25", "2026-12-31", "2027-01-01",
             "2027-02-08", "2027-02-09",                  # 설(2/7 일) 연휴 월 + 대체 화
             "2027-03-01", "2027-05-05", "2027-05-13",    # 삼일절 · 어린이날 · 부처님오신날(목)
             "2027-08-16",                                # 광복절(일) 대체
             "2027-09-14", "2027-09-15", "2027-09-16",    # 추석 연휴(화~목)
             "2027-10-04", "2027-10-11",                  # 개천절(일)·한글날(토) 대체
             "2027-12-27", "2027-12-31"}                  # 성탄절(토) 대체 · 연말 휴장


def _shift(d: datetime.date, n: int) -> datetime.date:
    """n>0: n거래일 전(_back) · n<=0: d 당일(휴장이면 다음 거래일)에서 |n|거래일 뒤 — 이벤트 '뒤' 창(11-29 광군제 셀온·재매수)."""
    if n > 0:
        return _back(d, n)
    cur = d
    while cur.weekday() >= 5 or cur.isoformat() in KR_CLOSED:
        cur += datetime.timedelta(days=1)
    k = 0
    while k < -n:
        cur += datetime.timedelta(days=1)
        if cur.weekday() < 5 and cur.isoformat() not in KR_CLOSED:
            k += 1
    return cur


def _back(d: datetime.date, n: int) -> datetime.date:
    """d 기준 n거래일 전(주말·KR_CLOSED 빼기)."""
    cur, k = d, 0
    while k < n:
        cur -= datetime.timedelta(days=1)
        if cur.weekday() < 5 and cur.isoformat() not in KR_CLOSED:
            k += 1
    return cur


# ── 영향 별표(사후 측정) ─────────────────────────────────
# ★ 11-28 대장 "계속 수집하면서 증시(섹터) 영향도에 따라 별표를 주자 — 지금은 수집 단계, 연결 섹터·종목 표시는 나중에"
#   이벤트 날(한국장 첫 거래일 D)과 다음 날(D+1) 중 더 크게 움직인 날 기준:
#   관련 섹터(이벤트 sectors 글자 → 대장 관심그룹) 평균 - 시장 평균(전 종목) 초과폭, 섹터 없으면 시장 자체 움직임.
#   ★★★ 3%p↑ · ★★ 1.5%p↑ · ★ 0.7%p↑ · ☆ 그 아래. D+1 데이터가 생기면 확정(그 전엔 매일 다시 잼).
SECTOR_GROUPS = [(r"반도체|HBM|메모리|AI ?반도체|D램|낸드", "반도체_"), (r"로봇|휴머노이드", "로봇_"),
                 (r"바이오|제약|헬스|신약|비만", "바이오_"), (r"2차전지|배터리|전고체|리튬", "2차전지_"), (r"ESS|신재생|태양광", "신재생_ESS"),
                 (r"화장품|뷰티|K-?뷰티", "화장품"), (r"미용|의료기기", "미용의료기기"), (r"원전|원자력|SMR", "원전_"),
                 (r"전력|변압기|전선|AI ?인프라|데이터센터", "전력_"), (r"조선|해운", "조선"), (r"방산|국방", "방산"), (r"우주|위성", "우주"),
                 (r"철강", "철강"), (r"엔터|콘텐츠|K-?팝", "엔터"), (r"여행|항공|면세|카지노", "여행레저"),
                 (r"가상자산|코인|비트코인|블록체인", "코인"), (r"보안", "보안"), (r"통신|광통신|5G", "통신"),
                 (r"유통|소비|의류", "방패_유통패션"), (r"금융|은행|증권|보험", "방패_보험금융"), (r"식음료|음식료|식품", "방패_식음료")]
KR_DB = os.path.join(_BASE, "lina_bot", "kr_theme_finance.db")


def _groups_for(sectors: str) -> list:
    import kr_heatmap
    try:
        with open(kr_heatmap.GROUP_CACHE, encoding="utf-8") as f:
            g = json.load(f)["groups"]
    except (OSError, ValueError):
        return []
    out = []
    for pat, pre in SECTOR_GROUPS:
        if re.search(pat, sectors or ""):
            out += [n for n in g if n.startswith(pre) and n not in out]
    return [(n, [nm for _, nm in g[n]]) for n in out]


def _day_moves(c, dates: list) -> dict:
    """{date: {종목: 등락%}} — 그날과 바로 전 거래일 종가로."""
    all_d = [d for (d,) in c.execute("SELECT DISTINCT date FROM kr_stock_daily_data ORDER BY date")]
    out = {}
    for d in dates:
        if d not in all_d or all_d.index(d) == 0:
            continue
        prev = all_d[all_d.index(d) - 1]
        px = {}
        for n, dd, cl in c.execute("SELECT stock_name, date, close_price FROM kr_stock_daily_data WHERE date IN (?,?)", (prev, d)):
            if cl:
                px.setdefault(n, {})[dd] = float(cl)
        out[d] = {n: (v[d] / v[prev] - 1) * 100 for n, v in px.items() if prev in v and d in v and v[prev] > 0
                  and abs(v[d] / v[prev] - 1) < 0.31}
    return out


def _stars(z: float) -> int:
    return 3 if z >= 2.5 else 2 if z >= 1.8 else 1 if z >= 1.2 else 0


def score_impacts(days_back: int = 45, today: datetime.date = None) -> int:
    """지난 이벤트에 영향 별표(stars)·반응(reaction) 채움. 반환: 확정한 개수.
    ★ 11-28 1차(시장 크게 움직인 날 이벤트가 전부 ★★★ — 요즘 하루 ±4%라 원인 구분 불가) → 기준 바꿈:
      · 섹터 연결된 이벤트만 별표 — 관련 관심그룹의 '시장 대비 초과폭'이 그 그룹 최근 20거래일 평소 출렁임(표준편차)의 몇 배인지
        ★★★ 2.5배↑ · ★★ 1.8배↑ · ★ 1.2배↑ · ☆ 그 아래(평소 수준). 여러 그룹이면 가장 크게 튄 그룹.
      · 섹터 없으면 별표 없이 '그날 시장 ±%'만(원인 못 가림).
      · 반응한 날 = 한국장 마감(15:30) 뒤 발표면 다음 거래일, 아니면 그날(그날이 휴장이면 다음 거래일) — 둘 중 큰 날 고르기는 부풀림이라 안 함."""
    import statistics as st
    today = today or datetime.date.today()
    c = _conn()
    rows = c.execute("SELECT id, date, time_kst, title, sectors FROM events WHERE date BETWEEN ? AND ? "
                     "AND (reaction IS NULL OR reaction='' OR reaction LIKE '(잠정)%')",
                     ((today - datetime.timedelta(days=days_back)).isoformat(), (today - datetime.timedelta(days=1)).isoformat())).fetchall()
    if not rows:
        c.close()
        return 0
    k = sqlite3.connect(f"file:{KR_DB}?mode=ro", uri=True)
    tdays = [d for (d,) in k.execute("SELECT DISTINCT date FROM kr_stock_daily_data WHERE date >= ? ORDER BY date",
                                     ((today - datetime.timedelta(days=days_back + 45)).isoformat(),))]
    mv = _day_moves(k, tdays)
    k.close()
    mkt = {d: st.mean(m.values()) for d, m in mv.items() if len(m) > 500}
    ex_cache = {}

    def gex(gname, names, d):
        key = (gname, d)
        if key not in ex_cache:
            m = mv.get(d) or {}
            v = [m[n] for n in names if n in m]
            ex_cache[key] = (st.mean(v) - mkt[d]) if len(v) >= 2 and d in mkt else None
        return ex_cache[key]
    done = 0
    for rid, d, tm, title, sectors in rows:
        after = bool(tm) and tm >= "15:30"
        i = next((j for j, x in enumerate(tdays) if (x > d if after else x >= d)), None)
        if i is None or tdays[i] not in mkt:
            continue
        rd = tdays[i]
        gs = _groups_for(sectors or "")
        best = None
        for gname, names in gs:
            ex = gex(gname, names, rd)
            hist = [x for x in (gex(gname, names, h) for h in tdays[max(0, i - 20):i]) if x is not None]
            if ex is None or len(hist) < 10:
                continue
            sd = st.pstdev(hist) or 1.0
            z = abs(ex) / sd
            if best is None or z > best[0]:
                best = (z, f"{gname} {ex:+.1f}%p(평소의 {z:.1f}배) · {rd[5:]} 시장 {mkt[rd]:+.1f}%")
        if best:
            stars, react = str(_stars(best[0])), best[1]
        else:
            stars, react = "", f"섹터 연결 없음 · {rd[5:]} 시장 {mkt[rd]:+.1f}%"
        c.execute("UPDATE events SET stars=?, reaction=? WHERE id=?", (stars, react, rid))
        done += 1
    c.commit()
    c.close()
    return done

# ── 비슷한 이벤트 묶기(화면용 — 원본은 그대로) ─────────────────
# ★ 11-28 대장 "앞으로 30일 정리가 필요" — MTN이 며칠 동안 같은 일정을 이름만 바꿔 반복 언급(젠슨황 청문회 6~7줄, 사이버먼데이 2줄)
STOP = {"美", "미국", "한국", "발표", "예정", "관련", "시행", "행사", "개막", "결정", "공개", "지수", "및", "등", "첫", "본격", "기대"}
ORIGIN_RANK = {"매크로 일정": 0, "규칙": 1, "세이브티커": 2, "MTN": 3}


def _tokens(title: str) -> set:
    t = title.replace("미국", "美").replace("젠슨 황", "젠슨황").replace("·", " ").replace("(", " ").replace(")", " ")
    t = t.replace("일본은행", "BOJ 일본").replace("기준금리", "금리").replace("금리결정", "금리")     # ★ 12-14 같은 일정 다른 이름
    return {w for w in re.split(r"[\s,/]+", t) if len(w) >= 2 and w not in STOP}


def _find_same(c, date: str, title: str, time_kst: str = ""):
    """같은 날 이미 있는 비슷한 일정의 rowid(없으면 None). 둘 다 시각이 있고 1시간 넘게 다르면 다른 일정(예: 보우먼 발언 하루 두 번)."""
    def mins(t):
        try:
            h, m = (t or "").split(":")[:2]
            return int(h) * 60 + int(m)
        except ValueError:
            return None
    for rid, ti, tm in c.execute("SELECT rowid, title, time_kst FROM events WHERE date=?", (date,)):
        if ti == title:
            return rid
        # ★ 12-15 같은 날·같은 시각에 한쪽 이름이 다른 쪽에 들어 있으면 같은 일정('오라클' 06:10 = '오라클 실적(장후)' 06:10)
        if time_kst and tm and time_kst == tm and (ti in title or title in ti):
            return rid
        a, b = mins(time_kst), mins(tm)
        if a is not None and b is not None and abs(a - b) > 60:
            continue
        if _same({"title": title}, {"title": ti}):
            return rid
    return None


def _same(a: dict, b: dict) -> bool:
    import difflib
    na, nb = re.sub(r"[\s美]", "", a["title"].replace("미국", "")), re.sub(r"[\s美]", "", b["title"].replace("미국", ""))
    if na == nb or difflib.SequenceMatcher(None, na, nb).ratio() >= 0.6:
        return True
    return len(_tokens(a["title"]) & _tokens(b["title"])) >= 2


def cluster(events: list, days: int = 3) -> list:
    """날짜 days일 안 + 이름 비슷 → 한 묶음(서로 이어지면 다 같은 묶음, 순서 무관).
    [{title(가장 많이 겹치는 이름), start, end, n, recurrence, sectors, kind, members}] 날짜순."""
    ev = sorted(events, key=lambda x: (x["date"], ORIGIN_RANK.get(x.get("origin"), 9)))
    par = list(range(len(ev)))

    def find(i):
        while par[i] != i:
            par[i] = par[par[i]]
            i = par[i]
        return i
    dd = [datetime.date.fromisoformat(e["date"]) for e in ev]
    for i in range(len(ev)):
        for j in range(i + 1, len(ev)):
            if (dd[j] - dd[i]).days > days:
                break
            if _same(ev[i], ev[j]):
                par[find(j)] = find(i)
    groups = {}
    for i, e in enumerate(ev):
        groups.setdefault(find(i), []).append(e)
    out = []
    for ms in groups.values():
        tk = [_tokens(m["title"]) for m in ms]
        best = max(range(len(ms)), key=lambda k: (sum(len(tk[k] & tk[o]) for o in range(len(ms)) if o != k),
                                                  -ORIGIN_RANK.get(ms[k].get("origin"), 9), -len(ms[k]["title"])))
        rep = ms[best]
        secs = []
        for m in ms:
            for x in re.split(r"[,·]", m.get("sectors") or ""):
                if x.strip() and x.strip() not in secs:
                    secs.append(x.strip())
        title = re.sub(r"\s*\(.*?\)", "", rep["title"]).strip() if len(ms) > 1 else rep["title"]   # 묶음 이름엔 (비공개) 같은 꼬리 빼기
        out.append({"title": title or rep["title"], "start": min(m["date"] for m in ms), "end": max(m["date"] for m in ms),
                    "n": len(ms), "kind": rep.get("kind"), "recurrence": rep.get("recurrence"), "impact": rep.get("impact"),
                    "sectors": "·".join(secs[:4]), "members": [m["title"] for m in ms],
                    "stars": max((int(m["stars"]) for m in ms if str(m.get("stars") or "").isdigit()), default=None),
                    "reaction": next((m["reaction"] for m in sorted(ms, key=lambda m: -int(m["stars"]) if str(m.get("stars") or "").isdigit() else 1)
                                      if m.get("reaction")), "")})
    return sorted(out, key=lambda g: (g["start"], -g["n"]))


def upcoming_grouped(events: list, today: str, days: int = 30) -> list:
    end = (datetime.date.fromisoformat(today) + datetime.timedelta(days=days)).isoformat()
    pick = [e for e in events if today <= e["date"] <= end
            and (e.get("impact") == "높음" or e.get("recurrence") in ("yearly", "quarterly", "oneoff"))]
    return cluster(pick)


def calendar_data(start: str = None, end: str = None) -> dict:
    today = datetime.date.today()
    start = start or (today - datetime.timedelta(days=60)).isoformat()
    end = end or (today + datetime.timedelta(days=366)).isoformat()
    c = _conn()
    try:
        rows = c.execute("SELECT date, time_kst, kind, title, impact, source, recurrence, sectors, origin, detail, stars, reaction FROM events "
                         "WHERE date BETWEEN ? AND ? ORDER BY date, time_kst", (start, end)).fetchall()
    finally:
        c.close()
    keys = ("date", "time", "kind", "title", "impact", "source", "recurrence", "sectors", "origin", "detail", "stars", "reaction")
    evs = [dict(zip(keys, r)) for r in rows]
    by_day = {}
    for e in evs:
        by_day.setdefault(e["date"], []).append(e)
    day_groups = {d: cluster(v, days=0) for d, v in by_day.items()}      # 달력 칸: 같은 날 같은 일은 한 줄
    return {"today": today.isoformat(), "start": start, "end": end, "events": evs, "day_groups": day_groups,
            "upcoming": upcoming_grouped(evs, today.isoformat()), "windows": windows(today), "rec_names": REC}


def run_daily(ask=None) -> str:
    """리나 루프에서: 세이브티커 새 PDF + MTN 안 한 날(오늘 포함) — 결과 한 줄."""
    a = ingest_saveticker()
    m = 0
    for d in pending_mtn_days():
        try:
            m += ingest_mtn(d, ask=ask)
        except Exception as e:
            print(f"⚠️ MTN 이벤트 추출 실패 {d}: {e}")
    try:
        sc = score_impacts()
    except Exception as e:
        print(f"⚠️ 영향 별표 실패: {e}")
        sc = 0
    return f"세이브티커 {a}건 · MTN {m}건 · 별표 확정 {sc}건"


def dedupe_brief(ev: list) -> list:
    """(time_kst, kind, title) 목록 → 08:58 리나 브리핑용으로 같은 일정 합침.
    ★ 12-09 같은 일정이 MTN 받아쓰기로 여러 번 들어옴(12-10 FOMC 12줄·동시만기 3줄) → 08:58 브리핑엔 하나만.
    제목 첫 핵심 단어(美·한국·국내·N월 빼고, 괄호 뺌) + 종류가 같으면 한 줄, 시각 있는 쪽을 남김. 전체는 대시보드 📅 달력."""
    best, order = {}, []
    for t, k, ti in ev:
        ti = ti or ""
        words = [w for w in re.split(r"[\s—·,]+", re.sub(r"\([^)]*\)", " ", ti))
                 if w and w not in ("美", "미국", "한국", "국내", "韓") and not re.fullmatch(r"\d+월", w)]
        key = ("통화정책", "FOMC") if "FOMC" in ti else (k, words[0] if words else ti)
        if key not in best:
            best[key] = (t, k, ti)
            order.append(key)
        elif not (best[key][0] or "").strip() and (t or "").strip():
            best[key] = (t, k, ti)
    return sorted((best[x] for x in order), key=lambda r: (r[0] or "").strip())


if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv(os.path.join(_BASE, ".env"))
    args = sys.argv[1:]
    if "--rules" in args:
        print("규칙 달력", seed_rules(), "건")
    if "--saveticker" in args:
        print("세이브티커", ingest_saveticker(), "건")
    if "--mtn" in args:
        v = args[args.index("--mtn") + 1] if len(args) > args.index("--mtn") + 1 else "all"
        for d in (pending_mtn_days() if v == "all" else [v]):
            print("MTN", d, ingest_mtn(d), "건")
    if not args:
        print(run_daily())
