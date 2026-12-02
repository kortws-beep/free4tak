"""
save_alerts.py — 세이브티커 알림 받기 → 원래 기사 역추적 → 저장 (2026-12-01, 대장)
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
대장: "애초 설계는 너가 세이브를 못 읽어서 시작한 편법 — 세이브 알림을 역추적해 원소스에서 수집하자. 반영은 지금 안 하더라도
역추적한 원소스 내용을 저장하는 것까지 해야 맞아. 어느 정도 진행된 뒤 정확도·중요도를 분석해서 날씨·달력에 반영."
  ① 서버 화면(크롬)에 뜨는 세이브티커 알림을 데스크톱 알림 통로(D-Bus)에서 엿들어 저장 — 세이브 서버엔 요청 안 함(11-30 시험 OK)
     같은 알림이 통로를 두 번 지나 2줄로 찍혀서 30초 안 같은 내용은 하나로.
  ② 알림 제목(헤드라인)으로 원래 기사 찾기: 네이버 뉴스 API(원문 주소 줌) + 구글 뉴스 RSS(출처 이름) → 상위 몇 개 저장,
     첫 원문은 본문 앞부분(설명·문단)까지 저장. '(카더라)' 표시는 그대로 살림. 세이브 자체 리포트(장 전·마감·일정)는 역추적 안 함.
  ③ ★12-01 알림·원문에 나온 종목을 연결(alert_stocks) — 대장 "삼성중공업 부유식 데이터센터 = 삼중 호재, 날씨·달력용만이 아님"
  ④ 날씨판·달력·봇 반영은 아직 안 함(대장: 쌓인 뒤 정확도·중요도 분석 먼저).
저장: intelligence/save_alerts.db (alerts · sources). 리나가 켜질 때 듣기 스레드를 띄움. 실행(시험): venv/bin/python intelligence/save_alerts.py
"""
import datetime
import html
import os
import re
import sqlite3
import subprocess
import threading
import time
import urllib.parse

_HERE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(_HERE, "save_alerts.db")
BUS = "unix:path=/run/user/1000/bus"
RULE = "interface='org.freedesktop.Notifications',member='Notify'"
SELF_REPORT = re.compile(r"리포트|주요 일정|SAVE PICK|이번 주|오늘의 소식|라이브")
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64)"}


def _conn(db: str = None):
    c = sqlite3.connect(db or DB_PATH, timeout=15)
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("CREATE TABLE IF NOT EXISTS alerts (id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, app TEXT, summary TEXT, body TEXT, "
              "headline TEXT, kind TEXT, rumor INTEGER, traced INTEGER DEFAULT 0, trace_note TEXT)")
    cols = {r[1] for r in c.execute("PRAGMA table_info(alerts)")}
    for col, typ in (("tries", "INTEGER DEFAULT 0"), ("last_try", "TEXT")):
        if col not in cols:
            c.execute(f"ALTER TABLE alerts ADD COLUMN {col} {typ}")
    c.execute("CREATE TABLE IF NOT EXISTS sources (alert_id INTEGER, rank INTEGER, via TEXT, outlet TEXT, title TEXT, url TEXT, "
              "published TEXT, summary TEXT, text TEXT, PRIMARY KEY(alert_id, via, rank))")
    # ★ 12-01 대장 "삼성중공업 부유식 데이터센터 같은 건 삼중한테 호재 — 날씨·달력용만이 아님" → 알림·원문에 나온 종목 연결
    c.execute("CREATE TABLE IF NOT EXISTS alert_stocks (alert_id INTEGER, code TEXT, name TEXT, where_ TEXT, PRIMARY KEY(alert_id, code))")
    return c


# ── ① 알림 받기 ─────────────────────────────────────────
def parse_monitor(lines) -> list:
    """dbus-monitor 출력 줄들 → [(app, summary, body)] — Notify 호출의 문자열 인자 1(앱)·3(제목)·4(본문)."""
    out, cur, buf, inq = [], None, "", False
    for ln in lines:
        if "member=Notify" in ln and "method call" in ln:
            if cur is not None and len(cur) >= 4:
                out.append((cur[0], cur[2], cur[3]))
            cur, buf, inq = [], "", False
            continue
        if cur is None:
            continue
        if not inq:
            m = re.match(r'\s*string "(.*)$', ln)
            if not m:
                continue
            buf = m.group(1)
            inq = True
        else:
            buf += "\n" + ln
        if re.search(r'(?<!\\)"\s*$', buf):
            cur.append(buf[:buf.rstrip().rfind('"')].replace('\\"', '"'))
            inq, buf = False, ""
    if cur is not None and len(cur) >= 4:
        out.append((cur[0], cur[2], cur[3]))
    return out


DUP_SEC = 6 * 3600


def headline_of(summary: str, body: str) -> str:
    lines = [x.strip() for x in (body or "").splitlines() if x.strip() and "saveticker.com" not in x]
    return " ".join(lines) or (summary or "")


def save_alert(app, summary, body, db: str = None, now: datetime.datetime = None):
    """세이브 알림만 저장(같은 제목 6시간 안이면 하나). 반환: 새 alert id 또는 None."""
    if "saveticker" not in (body or "") and not (summary or "").startswith("SAVE"):
        return None
    now = now or datetime.datetime.now()
    head = headline_of(summary, body)
    rumor = 1 if "카더라" in head else 0
    kind = "세이브 자체" if SELF_REPORT.search(head) else "뉴스"
    c = _conn(db)
    try:
        # ★ 12-01 세이브가 같은 소식을 5~15분 뒤 한 번 더 보냄(첫날 46건 중 22건이 재발송) → 같은 제목은 6시간 안이면 하나
        #   (매일 오는 '금일 백악관 일정' 같은 제목은 다음 날엔 새로 저장)
        r = c.execute("SELECT id, ts FROM alerts WHERE headline=? ORDER BY id DESC LIMIT 1", (head,)).fetchone()
        if r and (now - datetime.datetime.fromisoformat(r[1])).total_seconds() < DUP_SEC:
            return None
        cur = c.execute("INSERT INTO alerts (ts, app, summary, body, headline, kind, rumor, traced) VALUES (?,?,?,?,?,?,?,?)",
                        (now.isoformat(timespec="seconds"), app, summary, body, head, kind, rumor, 1 if kind != "뉴스" else 0))
        c.commit()
        return cur.lastrowid
    finally:
        c.close()


def listen_forever(stop: threading.Event = None):
    """D-Bus 알림 듣기(끊기면 30초 뒤 다시). 리나 스레드에서."""
    env = dict(os.environ, DBUS_SESSION_BUS_ADDRESS=BUS)
    while not (stop and stop.is_set()):
        try:
            p = subprocess.Popen(["dbus-monitor", "--session", RULE], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                 text=True, env=env)
            block = []

            def flush():
                for app, s, b in parse_monitor(block):
                    aid = save_alert(app, s, b)
                    if aid:
                        print(f"🔔 [세이브 알림] {headline_of(s, b)[:60]}")

            # ★ 12-03 버그: 예전엔 '다음 Notify'가 와야 앞 알림을 저장 → 시각이 한 칸씩 밀리고 마지막 알림은 다음 것 올 때까지 묶임.
            #   줄 읽기는 따로 돌리고, 새 메시지 머리가 오거나 2초 동안 새 줄이 없으면(한 메시지는 한꺼번에 찍힘) 바로 처리.
            import queue
            q = queue.Queue()

            def _reader():
                for _ln in p.stdout:
                    q.put(_ln)
                q.put(None)

            threading.Thread(target=_reader, daemon=True).start()
            while True:
                try:
                    ln = q.get(timeout=2)
                except queue.Empty:
                    if block:
                        flush()
                        block = []
                    continue
                if ln is None:
                    break
                if block and re.match(r"(method call|signal|method return|error) ", ln):
                    flush()
                    block = []
                block.append(ln)
                if len(block) > 80:          # 한 알림은 짧음 — 너무 길면 끊어서 처리
                    flush()
                    block = []
            if block:
                flush()
        except Exception as e:
            print(f"⚠️ [세이브 알림] 듣기 오류: {e}")
        time.sleep(30)


# ── ② 원래 기사 역추적 ───────────────────────────────────
def _clean_query(head: str) -> str:
    q = re.sub(r"\((?:카더라|속보|단독)[^)]*\)|\[[^\]]*\]|[\"'“”‘’…·|]", " ", head)
    q = re.sub(r"\s+", " ", q).strip()
    return q[:60]


def _strip(s: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", s or "")).strip()


def naver_search(q: str, n: int = 5) -> list:
    import requests
    cid, sec = os.getenv("NAVER_CLIENT_ID"), os.getenv("NAVER_CLIENT_SECRET")
    if not (cid and sec):
        return []
    r = requests.get("https://openapi.naver.com/v1/search/news.json", params={"query": q, "display": n, "sort": "sim"},
                     headers={"X-Naver-Client-Id": cid, "X-Naver-Client-Secret": sec}, timeout=10)
    out = []
    for it in (r.json().get("items") or [])[:n]:
        url = it.get("originallink") or it.get("link")
        out.append({"outlet": urllib.parse.urlparse(url).netloc, "title": _strip(it.get("title")), "url": url,
                    "published": it.get("pubDate", ""), "summary": _strip(it.get("description"))})
    return out


def google_news(q: str, n: int = 5) -> list:
    import requests
    t = requests.get("https://news.google.com/rss/search", params={"q": q, "hl": "ko", "gl": "KR", "ceid": "KR:ko"},
                     headers=UA, timeout=10).text
    out = []
    for it in re.findall(r"<item>(.*?)</item>", t, re.S)[:n]:
        g = lambda k: _strip((re.search(f"<{k}[^>]*>(.*?)</{k}>", it, re.S) or [None, ""])[1])
        out.append({"outlet": g("source"), "title": g("title"), "url": g("link"), "published": g("pubDate"), "summary": ""})
    return out


def article_text(url: str, limit: int = 3000) -> str:
    """원문 앞부분 — og:description + 본문 문단(태그 걷어냄). 막히면 ''."""
    import requests
    try:
        r = requests.get(url, headers=UA, timeout=10)
        r.encoding = r.apparent_encoding or r.encoding
        t = r.text
    except Exception:
        return ""
    desc = re.search(r'<meta[^>]+property="og:description"[^>]+content="([^"]*)"', t)
    t = re.sub(r"(?is)<(script|style|noscript|header|footer|nav)[^>]*>.*?</\1>", " ", t)
    paras = [_strip(p) for p in re.findall(r"(?is)<p[^>]*>(.*?)</p>", t)]
    paras = [p for p in paras if len(p) > 30]
    body = "\n".join(paras) or _strip(re.sub(r"\s+", " ", t))[:limit]
    return ((html.unescape(desc.group(1)) + "\n") if desc else "") + body[:limit]


STOPW = {"추진", "발표", "관련", "검토", "전망", "확대", "강화", "미국", "한국", "중국", "세계", "최초", "대규모", "속보", "단독", "카더라"}


def _keys(text: str) -> set:
    return {w for w in re.findall(r"[가-힣A-Za-z0-9]{2,}", text or "") if w not in STOPW}


def relevant(head: str, title: str) -> bool:
    """★ 12-01 헤드라인 핵심 단어가 기사 제목과 충분히 겹치나(삼성중공업 속보에 '주요 제조업 전망'이 걸렸던 것 거르기)."""
    k = _keys(_clean_query(head))
    if not k:
        return False
    hit = k & _keys(title)
    return len(hit) >= 2 or len(hit) / len(k) >= 0.5


RETRY_MIN, MAX_TRIES = 20, 6        # 못 찾으면 20분마다 다시, 6번(약 2시간) — 해외 속보는 한국 기사가 늦게 나옴


def trace_pending(db: str = None, limit: int = 10, search=None, now: datetime.datetime = None) -> int:
    """역추적 안 한 '뉴스' 알림 → 관련 있는 원래 기사만 저장. 못 찾으면 20분 뒤 다시(최대 6번). 반환: 처리한 알림 수."""
    now = now or datetime.datetime.now()
    c = _conn(db)
    try:
        todo = c.execute("SELECT id, headline, COALESCE(tries,0), last_try FROM alerts WHERE traced=0 AND kind='뉴스' "
                         "ORDER BY id LIMIT ?", (limit,)).fetchall()
    finally:
        c.close()
    n = 0
    for aid, head, tries, last in todo:
        if last and (now - datetime.datetime.fromisoformat(last)).total_seconds() < RETRY_MIN * 60:
            continue
        q = _clean_query(head)
        found = []
        for via, fn in (search or (("naver", naver_search), ("google", google_news))):
            try:
                found += [(via, i, s) for i, s in enumerate([x for x in fn(q) if relevant(head, x.get("title", "") + " " + x.get("summary", ""))])]
            except Exception as e:
                print(f"⚠️ 역추적 {via} 실패: {e}")
        if not found and tries + 1 < MAX_TRIES:
            c = _conn(db)
            c.execute("UPDATE alerts SET tries=?, last_try=? WHERE id=?", (tries + 1, now.isoformat(timespec="seconds"), aid))
            c.commit()
            c.close()
            try:
                link_stocks(aid, db)
            except Exception:
                pass
            continue
        c = _conn(db)
        try:
            for via, i, s in found:
                txt = article_text(s["url"]) if (via == "naver" and i == 0 and s.get("url")) else ""
                c.execute("INSERT OR REPLACE INTO sources VALUES (?,?,?,?,?,?,?,?,?)",
                          (aid, i, via, s["outlet"], s["title"], s["url"], s["published"], s["summary"], txt))
            c.execute("UPDATE alerts SET traced=1, trace_note=COALESCE(trace_note || ' · ', '') || ? WHERE id=?",
                      (f"검색어 '{q}' → {len(found)}건", aid))
            c.commit()
        finally:
            c.close()
        try:
            link_stocks(aid, db)
        except Exception as e:
            print(f"⚠️ 종목 연결 실패: {e}")
        n += 1
        time.sleep(0.5)
    return n


# ── ③ 종목 연결(재료 장부) ───────────────────────────────
_NAMES = {}


def _names() -> dict:
    """{이름: 코드} — 종목 마스터(두 글자 이하·ETF 이름은 빼서 헛걸림 줄임)."""
    if _NAMES.get("day") != datetime.date.today().isoformat():
        m = {}
        try:
            k = sqlite3.connect(f"file:{os.path.join(os.path.dirname(_HERE), 'lina_bot', 'kr_theme_finance.db')}?mode=ro", uri=True)
            for code, name in k.execute("SELECT code, name FROM kr_stock_master"):
                n = (name or "").strip()
                if len(n) >= 3 and not re.match(r"(KODEX|TIGER|RISE|ACE|SOL|PLUS|KBSTAR|HANARO|KOSEF)\b", n):
                    m[n] = code
            k.close()
        except sqlite3.Error:
            pass
        _NAMES.clear()
        _NAMES.update(day=datetime.date.today().isoformat(), m=m)
    return _NAMES["m"]


def stocks_in(text: str) -> list:
    """글에 나온 종목 [(코드, 이름)] — 긴 이름 먼저(삼성중공업이 삼성보다 먼저)."""
    t = text or ""
    found, used = [], []
    for n in sorted(_names(), key=len, reverse=True):
        if n in t and not any(n in u for u in used):
            found.append((_names()[n], n))
            used.append(n)
    return found


def link_stocks(aid: int, db: str = None) -> int:
    c = _conn(db)
    try:
        head = (c.execute("SELECT headline FROM alerts WHERE id=?", (aid,)).fetchone() or [""])[0]
        texts = [("헤드라인", head)] + [("원문", (t or "") + " " + (ti or "")) for t, ti in
                                        c.execute("SELECT text, title FROM sources WHERE alert_id=? AND via='naver' AND rank=0", (aid,))]
        n = 0
        for where, t in texts:
            for code, name in stocks_in(t):
                n += c.execute("INSERT OR IGNORE INTO alert_stocks VALUES (?,?,?,?)", (aid, code, name, where)).rowcount
        c.commit()
        return n
    finally:
        c.close()


def add_manual(ts: str, headline: str, outlet: str = "", body: str = "", db: str = None) -> int:
    """대장이 붙여 준 세이브 속보(알림 놓친 것) 저장 → 종목 연결."""
    c = _conn(db)
    try:
        cur = c.execute("INSERT INTO alerts (ts, app, summary, body, headline, kind, rumor, traced, trace_note) VALUES (?,?,?,?,?,?,?,?,?)",
                        (ts, "대장 붙여넣기", "SAVE PICK - 속보", body, headline, "뉴스", 1 if "카더라" in headline else 0, 0,
                         f"세이브 표기 출처: {outlet}" if outlet else None))
        c.commit()
        aid = cur.lastrowid
    finally:
        c.close()
    if body:
        c = _conn(db)
        c.execute("INSERT OR REPLACE INTO sources VALUES (?,?,?,?,?,?,?,?,?)", (aid, 0, "세이브(대장)", outlet, headline, "", ts, "", body[:3000]))
        c.commit()
        c.close()
    return aid


def recent(n: int = 20, db: str = None) -> list:
    c = _conn(db)
    try:
        return c.execute("SELECT a.ts, a.kind, a.rumor, a.headline, (SELECT COUNT(*) FROM sources s WHERE s.alert_id=a.id), "
                         "(SELECT outlet || ' · ' || title FROM sources s WHERE s.alert_id=a.id ORDER BY via='naver' DESC, rank LIMIT 1) "
                         "FROM alerts a ORDER BY a.id DESC LIMIT ?", (n,)).fetchall()
    finally:
        c.close()


if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv(os.path.join(os.path.dirname(_HERE), ".env"))
    print("역추적", trace_pending())
    for r in recent(10):
        print(r)
