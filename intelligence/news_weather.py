"""
news_weather.py — 날씨판 뉴스 층: 판단 시각 직전 뉴스를 읽어 시장 변동 반영 (2026-11-17, 대장 "기본 데이터만 말고 뉴스도")
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
대장: "1차 판정 때 전일 12시~당일 07시 뉴스, 2차는 07시~11시30분 뉴스를 반영하자 — 기본 데이터만으로 판단하지 말고 시장 변동도."
→ 그 시간 창의 시장 뉴스를 모아 Claude(Haiku)에게 읽혀 '오늘 우리 시장에 미칠 영향'을 -2~+2 점과 이유로 받는다.
  재료(줄마다 출처):
   · 네이버 뉴스 검색(시장 키워드 — 증시·코스피·뉴욕증시·연준·금리·환율·유가·외국인·엔비디아·반도체·관세·전쟁·중국 등, 최신순)
   · [특징주] 뉴스(feature_news.db, 리나 수집)
   · MTN 아침 방송 요약(mtn_morning.db — 1차만, 05:54 받아쓰기)
   · ★ 11-29 대장 세이브티커 마감 리포트(ODT)·장전 리포트(PDF) — 대장이 새벽 5~6시 ~/다운로드에 받아 두면 1차만(saveticker_files.py)
  결과는 money_weather.db news_board(날짜·차수·창·점수·요약·사건·뜨는/식는 분야·건수·출처)에 남김.
날씨판 반영(검증 전이라 보수적): 1차 뉴스 점수 ≤ -2(분명한 악재)면 주식·코인 태세를 한 칸 더 조심. 좋은 뉴스로 올려 주지는 않음.
2차(11:30 창)는 기록·표시만(2차 점검 자체가 아직 봇 제어 안 함). 점수 기록이 쌓이면 지수 성적과 맞춰 검증 후 비중을 정함.
실행: venv/bin/python intelligence/news_weather.py [1|2]   (지금 시각 기준 해당 차수 창으로 한 번)
"""
import datetime
import email.utils
import json
import os
import re
import sqlite3
import sys

import requests

_HERE = os.path.dirname(os.path.abspath(__file__))
_BASE = os.path.dirname(_HERE)
MW_DB = os.path.join(_HERE, "money_weather.db")
FEATURE_DB = os.path.join(_HERE, "feature_news.db")
MTN_DB = os.path.join(_HERE, "mtn_morning.db")
SAVE_DB = os.path.join(_HERE, "save_alerts.db")      # ★ 2027-01-02 세이브 속보(리나가 크롬 알림에서 받아 둔 것)
MODEL = os.getenv("NEWS_WEATHER_MODEL", "claude-haiku-5-5")
KST = datetime.timezone(datetime.timedelta(hours=9))   # 모든 창·시각은 한국시간(대장: "가끔 미국 기준으로 넣어 문제")
# ★ 12-12 아라 발견: 하루 600~670건을 모으는데 앞에서 220건만 AI에 넣어, 키워드 순서상 뒤쪽(엔비디아·반도체·관세·전쟁…)과
#   맨 끝에 붙는 [특징주]가 거의 매일 잘렸음 → 시각순으로 섞어 정렬하고 상한을 900건으로(하이쿠 5.5라 1회 1센트 미만).
MAX_ITEMS = 900
KEYWORDS = ["증시", "코스피", "코스닥", "뉴욕증시", "나스닥", "연준", "금리", "환율", "유가", "외국인 순매도", "외국인 순매수",
            "엔비디아", "반도체", "관세", "전쟁", "중국 경기", "비트코인", "공매도", "금융위", "IPO"]


def window(phase: int, now: datetime.datetime = None) -> tuple:
    """1차: 전일 12:00 ~ 당일 07:00 · 2차: 당일 07:00 ~ 11:30 (대장 지정).
    ★ 12-12 아라: 월요일 아침이 일요일 12:00부터라 금요일 오후·토요일 새벽(금요일 미국장 결과) 뉴스가 빠짐
      → 1차 시작 = 직전 평일 12:00(월요일이면 금요일 — saveticker_files.prev_us_day와 같은 셈법)."""
    now = now or datetime.datetime.now()
    d = now.date()
    if phase == 3:                       # ★ 2027-01-02 휴일 저녁(20:00) — 그날 07:00 ~ 지금(기록·표시만, 봇 태세 X)
        return datetime.datetime.combine(d, datetime.time(7, 0)), now.replace(second=0, microsecond=0)
    if phase == 1:
        # ★ 12-31 대장 "우리장은 쉬지만 미장은 해": 직전 '평일'이 아니라 직전 '우리 장 날' 12:00부터 — 1-4(월)이면 12-30 12:00
        #   (예전 셈법이면 1-1 12:00부터라 12-30 오후~12-31 미국 장 뉴스가 빠졌음). 평소엔 어제(월요일이면 금요일) 그대로.
        try:
            import saveticker_files
            p = saveticker_files.last_kr_day(d)
        except Exception:
            p = d - datetime.timedelta(days=1)
            while p.weekday() >= 5:
                p -= datetime.timedelta(days=1)
        return datetime.datetime.combine(p, datetime.time(12, 0)), \
            datetime.datetime.combine(d, datetime.time(7, 0))
    return datetime.datetime.combine(d, datetime.time(7, 0)), datetime.datetime.combine(d, datetime.time(11, 30))


def _clean(s: str) -> str:
    s = re.sub(r"<[^>]+>", "", s or "")
    return (s.replace("&quot;", '"').replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
            .replace("&apos;", "'").strip())


def naver_news(start, end) -> list:
    cid, sec = os.getenv("NAVER_CLIENT_ID"), os.getenv("NAVER_CLIENT_SECRET")
    if not (cid and sec):
        return []
    seen, out = set(), []
    for kw in KEYWORDS:
        try:
            r = requests.get("https://openapi.naver.com/v1/search/news.json",
                             headers={"X-Naver-Client-Id": cid, "X-Naver-Client-Secret": sec},
                             params={"query": kw, "display": 50, "sort": "date"}, timeout=10).json()
        except Exception as e:
            print(f"⚠️ [뉴스층] '{kw}' 검색 실패: {e}")
            continue
        for it in r.get("items", []):
            try:
                # ★ 한국시간으로 명시 변환(네이버는 +0900을 주지만, 다른 시간대가 섞여도 창 비교가 틀리지 않게) — 서버도 KST
                t = email.utils.parsedate_to_datetime(it.get("pubDate")).astimezone(KST).replace(tzinfo=None)
            except Exception:
                continue
            title = _clean(it.get("title"))
            key = re.sub(r"\W", "", title)[:40]
            if start <= t < end and key and key not in seen:
                seen.add(key)
                out.append((t.strftime("%m-%d %H:%M"), title, _clean(it.get("description"))[:120], f"네이버뉴스({kw})"))
    return out


def feature_news(start, end) -> list:
    try:
        c = sqlite3.connect(f"file:{FEATURE_DB}?mode=ro", uri=True, timeout=5)
        rows = c.execute("SELECT pub_ts, title FROM news WHERE pub_ts >= ? AND pub_ts < ? ORDER BY pub_ts",
                         (start.strftime("%Y-%m-%d %H:%M"), end.strftime("%Y-%m-%d %H:%M"))).fetchall()
        c.close()
        return [(str(ts)[5:16], t, "", "[특징주](feature_news)") for ts, t in rows]
    except Exception:
        return []


def save_news(start, end, db: str = None) -> list:
    """★ 2027-01-02 대장 "이런 빅 뉴스(토요일 이란 공격)를 놓치면 정규장 시작 때 날씨에서 놓친다 — 세이브 속보와 네이버 뉴스 중심으로":
    세이브 속보(kind='뉴스', 세이브 자체 리포트 알림은 뺌) 제목 → [(MM-DD HH:MM, 제목, '', '세이브 속보')]. '(카더라)'는 제목 그대로."""
    try:
        c = sqlite3.connect(f"file:{db or SAVE_DB}?mode=ro", uri=True, timeout=5)
        rows = c.execute("SELECT ts, coalesce(headline, summary) FROM alerts WHERE kind='뉴스' AND ts>=? AND ts<? ORDER BY ts",
                         (start.strftime("%Y-%m-%dT%H:%M"), end.strftime("%Y-%m-%dT%H:%M"))).fetchall()
        c.close()
    except Exception:
        return []
    out, seen = [], set()
    for ts, t in rows:
        k = re.sub(r"\W", "", t or "")[:40]
        if k and k not in seen:
            seen.add(k)
            out.append((str(ts)[5:16].replace("T", " "), t, "", "세이브 속보"))
    return out


def holiday_flow(day: datetime.date, db: str = None) -> str:
    """★ 2027-01-02 대장 "휴일에도 날씨 판정 — 흐름이 끊기지 않게": 직전 우리 장 날 다음 ~ 어제까지(휴일·주말) 이미 한 뉴스 판정 요약 줄.
    평소(어제가 장 날)엔 ''. 개장일 1차 판정에 '휴일 동안 흐름'으로 붙임."""
    try:
        import saveticker_files
        last = saveticker_files.last_kr_day(day)
    except Exception:
        return ""
    if (day - last).days <= 1:
        return ""
    try:
        c = sqlite3.connect(f"file:{db or MW_DB}?mode=ro", uri=True, timeout=5)
        rows = c.execute("SELECT date, phase, score, summary FROM news_board WHERE date>? AND date<? ORDER BY date, phase",
                         (last.isoformat(), day.isoformat())).fetchall()
        c.close()
    except Exception:
        return ""
    if not rows:
        return ""
    ph = {1: "아침", 2: "낮", 3: "저녁"}
    return "휴일 동안 날씨 흐름(이미 판정한 것 — 시간순):\n" + "\n".join(
        f"- {d[5:]} {ph.get(p, p)} {s:+d}: {(sm or '')[:220]}" for d, p, s, sm in rows)


def mtn_summary(day: str) -> str:
    try:
        c = sqlite3.connect(f"file:{MTN_DB}?mode=ro", uri=True, timeout=5)
        r = c.execute("SELECT summary FROM mtn_morning WHERE date=?", (day,)).fetchone()
        c.close()
        return (r[0] or "")[:2500] if r else ""
    except Exception:
        return ""


def judge(items: list, mtn: str, phase: int, start, end, save: str = "", flow: str = "") -> dict:
    """Claude Haiku로 영향 판단 → dict. 실패하면 {"score": 0, "error": ...}."""
    if not items and not mtn and not save and not flow:
        return {"score": 0, "summary": "창 안 뉴스 없음", "events": [], "hot": [], "cold": []}
    lines = "\n".join(f"- [{t}] {title}" + (f" — {d}" if d else "") + f" ({src})" for t, title, d, src in items[:MAX_ITEMS])
    today = datetime.date.today()
    prompt = f"""오늘은 {today.isoformat()}({'월화수목금토일'[today.weekday()]})이야. 한국 주식 자동매매 봇의 '시장 날씨' 판단을 돕는 중이야.
아래는 {start:%m-%d %H:%M} ~ {end:%m-%d %H:%M} 사이 뉴스 제목(출처 포함){'와 MTN 아침 방송 요약' if mtn else ''}{'와 세이브티커 장전·마감 리포트' if save else ''}이야.
이 뉴스들이 '오늘 한국 증시(코스피·코스닥)'에 미칠 영향을 판단해 줘(코인 시장 얘기는 빼 — 12-09 코인 봇 접음).
- 점수: -2(분명한 큰 악재: 전쟁·폭락·긴급 규제·대형 쇼크) · -1(악재 우세) · 0(혼재·영향 작음) · +1(호재 우세) · +2(분명한 큰 호재)
- 현 연준 의장은 케빈 워시(파월 아님). 오늘 새벽에 이미 나온 결과(FOMC·실적 등)는 '앞으로 볼 일'이 아니라 결과로 판단해.
- 개별 종목 소식은 시장 전체 영향이 클 때만. 스포츠·연예 등 무관한 뉴스는 무시. 뉴스에 없는 내용은 지어내지 마.
- '(세이브 속보)'는 속보 알림 제목이라 빠르고 굵직한 사건 위주 — 제목에 '(카더라)'가 붙은 건 확인 안 된 말로 낮게 봐.
- 오늘이 한국 휴장일·주말이면 '다음 개장일'에 미칠 영향으로 판단해. '휴일 동안 날씨 흐름'이 있으면 그 흐름을 이어서(새 사건이 더 커졌나·풀렸나) 봐.
JSON만 답해: {{"score": 정수, "summary": "한두 문장", "events": [{{"title": "핵심 사건", "impact": "+ 또는 -", "source": "뉴스 출처 표기 그대로"}}] (최대 5개),
"hot": ["오늘 주목받을 분야"] (최대 4), "cold": ["약할 분야"] (최대 4)}}

뉴스:
{lines}
""" + (f"\nMTN 아침 방송 요약:\n{mtn}\n" if mtn else "") + (f"\n{save}\n" if save else "") + (f"\n{flow}\n" if flow else "")
    try:
        import anthropic
        res = anthropic.Anthropic().messages.create(model=MODEL, max_tokens=4000, output_config={"effort": "medium"},
                                                    messages=[{"role": "user", "content": prompt}])
        try:
            import ai_usage
            ai_usage.record(res, "news_weather:날씨판 뉴스 층")
        except Exception:
            pass
        if res.stop_reason == "refusal":
            return {"score": 0, "error": "거절"}
        txt = "".join(b.text for b in res.content if b.type == "text")
        m = re.search(r"\{.*\}", txt, re.S)
        d = json.loads(m.group(0)) if m else {}
        d["score"] = max(-2, min(2, int(d.get("score", 0))))
        return d
    except Exception as e:
        return {"score": 0, "error": str(e)[:200]}


def run(phase: int, now: datetime.datetime = None, upto_now: bool = False) -> dict:
    """upto_now: ★ 12-02 대장 08:55 최종 판정 — 1차 창 끝을 07:00 대신 지금까지(늦게 올라온 세이브 마감 리포트·08시대 뉴스 포함)."""
    now = now or datetime.datetime.now()
    start, end = window(phase, now)
    if upto_now and now > end:
        end = now
    items = sort_items(naver_news(start, end) + feature_news(start, end) + save_news(start, end), start)
    mtn = mtn_summary(now.date().isoformat()) if phase == 1 else ""
    save = ""
    if phase == 1:
        try:
            import saveticker_files
            save = saveticker_files.morning_material(now.date())
            saveticker_files.archive_close()
            saveticker_files.archive_preopen()
        except Exception as e:
            print(f"⚠️ 세이브티커 자료 읽기 실패(빼고 진행): {e}")
    flow = holiday_flow(now.date()) if phase == 1 else ""
    d = judge(items, mtn, phase, start, end, save, flow)
    d.update(phase=phase, start=start.strftime("%m-%d %H:%M"), end=end.strftime("%m-%d %H:%M"), n=len(items),
             sources=sorted({s.split("(")[0] for *_, s in items} | ({"MTN 아침 요약"} if mtn else set())
                            | ({"세이브티커 리포트"} if save else set()) | ({"휴일 흐름"} if flow else set())))
    try:
        c = sqlite3.connect(MW_DB, timeout=10)
        c.execute("CREATE TABLE IF NOT EXISTS news_board (date TEXT, phase INTEGER, win TEXT, score INTEGER, summary TEXT, "
                  "detail TEXT, n INTEGER, sources TEXT, model TEXT, created_at TEXT, PRIMARY KEY(date, phase))")
        c.execute("INSERT OR REPLACE INTO news_board VALUES (?,?,?,?,?,?,?,?,?,?)",
                  (now.date().isoformat(), phase, f"{d['start']}~{d['end']}", d.get("score", 0), d.get("summary", ""),
                   json.dumps({k: d.get(k) for k in ("events", "hot", "cold", "error")}, ensure_ascii=False), d["n"],
                   ", ".join(d["sources"]), MODEL, now.isoformat(timespec="seconds")))
        c.commit()
        c.close()
    except Exception as e:
        print(f"⚠️ [뉴스층] 기록 실패: {e}")
    try:                                 # ★ 12-12 대장 "자료 수집은 빠짐없이" — 읽은 기사 목록도 장부에(전엔 점수만 남기고 버림)
        import news_ledger
        news_ledger.save_weather_items(now.date().isoformat(), phase, items, min(len(items), MAX_ITEMS))
    except Exception as e:
        print(f"⚠️ [뉴스층] 뉴스 장부 저장 실패: {e}")
    return d


def sort_items(items: list, start: datetime.datetime) -> list:
    """[(‘MM-DD HH:MM’, 제목, 요약, 출처)] → 시각순(연말·연초 넘어가도 맞게 start 연도 기준)."""
    def key(it):
        try:
            m = int(it[0][:2])
            y = start.year + (1 if m < start.month else 0)
            return f"{y}-{it[0]}"
        except (ValueError, TypeError):
            return ""
    return sorted(items, key=key)


def today_score(day: str, phase: int = 1):
    try:
        c = sqlite3.connect(f"file:{MW_DB}?mode=ro", uri=True, timeout=5)
        r = c.execute("SELECT score, summary FROM news_board WHERE date=? AND phase=?", (day, phase)).fetchone()
        c.close()
        return r
    except Exception:
        return None


def format_news(d: dict) -> str:
    ev = "\n".join(f"   {'＋' if e.get('impact') == '+' else '－'} {e.get('title', '')} ({e.get('source', '')})"
                   for e in (d.get("events") or [])[:5])
    hc = (f"\n   🔥 주목: {', '.join(d.get('hot') or [])}" if d.get("hot") else "") + \
         (f"  · 🧊 약세: {', '.join(d.get('cold') or [])}" if d.get("cold") else "")
    err = f"\n   ⚠️ 판단 실패: {d['error']}" if d.get("error") else ""
    return (f"📰 **뉴스 층 {d.get('phase')}차** ({d.get('start')}~{d.get('end')}, 뉴스 {d.get('n', 0)}건 · 출처 "
            f"{', '.join(d.get('sources') or []) or '-'}) — 점수 {d.get('score', 0):+d}\n   {d.get('summary', '')}"
            + (f"\n{ev}" if ev else "") + hc + err)


if __name__ == "__main__":
    sys.path.insert(0, os.path.join(_BASE, "core"))
    from dotenv import load_dotenv
    load_dotenv(os.path.join(_BASE, ".env"))
    ph = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1] in ("1", "2", "3") else 1
    print(format_news(run(ph)))
