"""
paste_ingest.py — 대시보드 '📥 붙여넣기' 화면의 뒷단 (2026-12-15, 대장)
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
대장: "세이브 마감 자료하고 특징주 자료를 대시보드에 붙여 넣을 공간을 만들면 내가 바로 거기로 붙여 넣으면 되잖아"
  ① 인포스탁 특징주 — 키움 HTS [0700] 종합시황뉴스의 '오전장/오후장 특징주★(코스피/코스닥)' 본문을 붙여 넣으면
     종목마다 (이름 · 코드 · 한 줄 이유 + ▷상세)로 잘라 intelligence/news_ledger.db manual_feature(대장 2년치 특징주 장부)에 이어 붙임.
     한투·키움 API는 제목만 줘서(본문 못 받음) 대장이 장 끝나고 2분 붙여넣기 → 프로그램이 자름(AI 안 씀, 무료).
     같은 날·같은 종목코드는 두 번 안 들어감.
     ★ 12-16 대장: 한투 HTS는 같은 인포스탁 특징주를 HTML로 저장 가능(키움은 안 됨) → 화면에 파일 끌어다 놓기(A).
       html_to_text()로 글로 풀어 같은 자르기에 태움. 한투 파일은 CP949 인코딩, 파일 이름 '20261215_144355.html' = 장 날짜.
       다음 단계(C)는 Syncthing으로 한투 저장 폴더 자동 동기화 → 서버가 폴더를 읽음.
  ② 세이브티커 마감 리포트 — 붙여 넣으면 ~/다운로드/YYYYMMDD마감.txt(미국 장 날짜)로 저장 → 날씨판(saveticker_files)이 원래 읽던 자리.
     날짜는 본문 '26년 12월 14일'에서 먼저 찾고, 없으면 '어젯밤 미국 장'(주말 건너뜀). ★ 12-15 대장이 주말 끼어 12일로 저장한 실수가 계기.
매매와 무관(기록만).
"""
import datetime
import os
import re
import sqlite3

_HERE = os.path.dirname(os.path.abspath(__file__))
_BASE = os.path.dirname(_HERE)
LEDGER_DB = os.path.join(_HERE, "news_ledger.db")
MASTER_DB = os.path.join(_BASE, "lina_bot", "kr_theme_finance.db")

HEAD_RE = re.compile(r"제목\s*:\s*(.+?특징주[^\n]*)")
CODE_LINE = re.compile(r"^\s*(?:(?P<name>[^\n()▷]{1,40}?)\s*)?\((?P<code>[0-9A-Z]{6})\)\s*(?P<head>.*)$")
SKIP = re.compile(r"^\s*(특징종목\s*이슈요약|특징종목|이슈요약|\(인포스탁 제공\)|Copyright|ⓒ)")


def _label(head: str) -> str:
    """'오전장 특징주★(코스피)' → '오전장(코스피)'."""
    h = head.replace("★", "").replace("특징주", "").strip()
    return re.sub(r"\s+", "", h)


def parse_features(text: str) -> list:
    """붙여 넣은 글 → [{name, code, head, reason, label}] — 'reason' = 한 줄 이유 + ▷상세(줄 이어 붙임).
    형식: [제목 : 오전장 특징주★(코스피)] · 종목명 줄 · '(코드) 한 줄 이유' 줄 · ▷상세 줄들 (이름과 코드가 한 줄이어도 됨)."""
    lines = [ln.strip() for ln in (text or "").replace("\r", "").split("\n")]
    lines = [ln for ln in lines if ln and not SKIP.match(ln)]
    heads, starts = {}, []                  # heads: 줄 번호 → 구역 이름 / starts: (이름 줄, 코드 줄, 이름, 코드, 한 줄 이유)
    for i, s in enumerate(lines):
        h = HEAD_RE.search(s)
        if h:
            heads[i] = _label(h.group(1))
            continue
        m = CODE_LINE.match(s)
        if not m or s.startswith("▷"):
            continue
        name = (m.group("name") or "").strip()
        ni = i
        if not name and i > 0 and i - 1 not in heads and not lines[i - 1].startswith("▷"):
            name, ni = lines[i - 1], i - 1           # 이름이 바로 윗줄
        if name:
            starts.append((ni, i, re.sub(r"\s+", " ", name), m.group("code"), m.group("head").strip()))
    out = []
    for k, (ni, ci, name, code, head) in enumerate(starts):
        end = starts[k + 1][0] if k + 1 < len(starts) else len(lines)
        label = next((heads[j] for j in sorted(heads, reverse=True) if j < ni), "")
        body = [lines[j] for j in range(ci + 1, end) if j not in heads]
        if not head and body and not body[0].startswith("▷"):
            head, body = body[0], body[1:]           # 한 줄 이유가 코드 아랫줄로 떨어진 복사본
        out.append({"name": name, "code": code, "head": head, "label": label,
                    "reason": re.sub(r"\s+", " ", (head + " " + " ".join(body)).strip())})
    return out


_BLOCK_END = re.compile(r"(?i)<br\s*/?>|</p>|</tr>|</div>|</td>|</th>|</li>|</h\d>")


def decode_html_bytes(b: bytes) -> str:
    """한투 HTS 저장 파일은 CP949(옛 한글 인코딩) — UTF-8로 먼저 읽어 보고 안 되면 CP949."""
    try:
        return b.decode("utf-8")
    except UnicodeDecodeError:
        return b.decode("cp949", "replace")


def html_to_text(src: str) -> str:
    """HTML → 줄 나뉜 글(칸·줄 끝마다 줄바꿈). 특징주 자르기(parse_features)에 그대로 넣을 수 있게."""
    import html as _html
    t = re.sub(r"(?is)<(style|script)\b.*?</\1>", "", src or "")
    t = _BLOCK_END.sub("\n", t)
    t = _html.unescape(re.sub(r"<[^>]+>", "", t)).replace("\xa0", " ")
    return "\n".join(ln.strip() for ln in t.replace("\r", "").split("\n") if ln.strip())


def date_from_filename(name: str):
    """'20261215_144355.html' → '2026-12-15' (한투 HTS 저장 이름). 못 찾으면 None."""
    m = re.search(r"(20\d{2})(\d{2})(\d{2})", os.path.basename(name or ""))
    if not m:
        return None
    try:
        return datetime.date(int(m.group(1)), int(m.group(2)), int(m.group(3))).isoformat()
    except ValueError:
        return None


def _master_name(code: str, db: str = None) -> str:
    db = db or MASTER_DB
    try:
        c = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=5)
        r = c.execute("SELECT name FROM kr_stock_master WHERE code=?", (code,)).fetchone()
        c.close()
        return r[0] if r else ""
    except Exception:
        return ""


def save_features(rows: list, date: str, db: str = None, master_db: str = None, via: str = "키움") -> dict:
    """→ {saved, skipped(이미 있던 같은 날·코드), names}. date = 'YYYY-MM-DD'(특징주가 나온 장 날짜)."""
    if not re.match(r"\d{4}-\d{2}-\d{2}$", date or ""):
        raise ValueError("날짜 형식(YYYY-MM-DD)")
    db = db or LEDGER_DB          # ★ 기본값을 부를 때 읽음(시험이 경로를 바꾸면 그쪽으로 — 진짜 장부에 새지 않게)
    c = sqlite3.connect(db, timeout=10)
    try:
        have = {r[0] for r in c.execute("SELECT code FROM manual_feature WHERE date=? AND code IS NOT NULL", (date,))}
        nxt = (c.execute("SELECT MAX(row_no) FROM manual_feature").fetchone()[0] or 0) + 1
        saved, skipped, names = 0, 0, []
        for r in rows:
            if r["code"] in have:
                skipped += 1
                continue
            have.add(r["code"])
            nm = _master_name(r["code"], master_db) or r["name"]
            how = "HTML 파일 올리기" if via == "한투" else "붙여넣기"
            src = f"대장 {via} 인포스탁 {r.get('label') or ''} 특징주(대시보드 {how})".replace("  ", " ")
            c.execute("INSERT INTO manual_feature VALUES (?,?,?,?,?,?,?,?,?,?)",
                      (nxt, date, "정규장", nm, r["code"], None, None, r["reason"], None, src))
            nxt += 1
            saved += 1
            names.append(nm)
        c.commit()
        return {"saved": saved, "skipped": skipped, "names": names}
    finally:
        c.close()


# ── ② 세이브티커 마감 리포트 ─────────────────────────────
def guess_close_date(text: str):
    """본문 '26년 12월 14일' / '2026. 12. 14' → date 또는 None (리포트 머리 쪽만 봄)."""
    t = (text or "")[:600]
    m = re.search(r"마감\s*리포트[^\n]*?(\d{2,4})\s*년\s*(\d{1,2})\s*월\s*(\d{1,2})\s*일", t) \
        or re.search(r"(\d{2,4})\s*년\s*(\d{1,2})\s*월\s*(\d{1,2})\s*일", t)
    if not m:
        return None
    y = int(m.group(1))
    y = y + 2000 if y < 100 else y
    try:
        return datetime.date(y, int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None


def default_close_date(text: str, today: datetime.date = None) -> datetime.date:
    import saveticker_files
    return guess_close_date(text) or saveticker_files.prev_us_day(today or datetime.date.today())


def close_exists(day: datetime.date, pdf_dir: str = None) -> list:
    import saveticker_files
    pdf_dir = pdf_dir or saveticker_files.PDF_DIR
    return [p for d, p in saveticker_files.close_files(pdf_dir) if d == day]


def save_close(text: str, day: datetime.date, pdf_dir: str = None, overwrite: bool = False) -> dict:
    """~/다운로드/YYYYMMDD마감.txt 저장. 같은 날짜 마감 파일이 이미 있으면 overwrite=True일 때만."""
    import saveticker_files
    pdf_dir = pdf_dir or saveticker_files.PDF_DIR
    text = (text or "").strip()
    if len(text) < 200:
        return {"ok": False, "msg": "글이 너무 짧아요(마감 리포트 전체를 붙여 주세요)"}
    have = close_exists(day, pdf_dir)
    if have and not overwrite:
        return {"ok": False, "exists": [os.path.basename(p) for p in have],
                "msg": f"{day:%m-%d} 마감 파일이 이미 있어요 — 덮어쓰려면 '덮어쓰기'"}
    path = os.path.join(pdf_dir, f"{day:%Y%m%d}마감.txt")
    for p in have:                              # 덮어쓰기: 같은 날짜 옛 파일(odt 등)은 치워서 둘이 섞이지 않게
        if p != path:
            os.replace(p, p + ".old")
    with open(path, "w", encoding="utf-8") as f:
        f.write(text + "\n")
    return {"ok": True, "path": os.path.basename(path), "msg": f"✅ {day:%m-%d}(미국 장) 마감 리포트 저장 — 날씨판이 읽음"}


# ★ 12-21 대장 — 인포스탁 '오전장/오후장 테마동향'(한투 HTS HTML): 강세·약세 테마 + 특징 테마별 '왜 올랐나/떨어졌나'
#   대장 "섹터(테마) 수집에서 왜 오른지/떨어지는지 이유도 수집 중이니?" → 지금 섹터 감시는 숫자만 → 이걸로 이유 장부.
#   같은 📥 HTML 올리기에 섞여 들어와도 알아서 골라 news_ledger.db theme_trend(목록)·theme_issue(이유)에 저장.
THEME_HEAD_RE = re.compile(r"제목\s*:\s*(오전장|오후장|장마감|장전)?\s*★?\s*테마\s*동향")
_DIR_RE = re.compile(r"(상승|하락|강세|약세|급등|급락)\s*$")


def _split_list(line: str) -> list:
    t = re.sub(r"\s*등\.{2,}\s*$", "", line or "").strip()
    out, depth, cur = [], 0, ""
    for ch in t:                                    # 괄호 안 쉼표(S7(삼성전자/SK하이닉스 등))는 안 자름
        depth += ch == "("
        depth -= ch == ")"
        if ch == "," and depth <= 0:
            out.append(cur.strip()); cur = ""
        else:
            cur += ch
    out.append(cur.strip())
    return [x for x in out if x]


_CODE_ONLY = re.compile(r"^\(([0-9A-Z]{6})\)$")


def code_theme_name(theme: str, master_db: str = None) -> str:
    """'(011170)' → '롯데케미칼(011170)'(마스터에 없으면 그대로). 테마 이름이면 그대로."""
    m = _CODE_ONLY.match((theme or "").strip())
    if not m:
        return theme
    nm = _master_name(m.group(1), master_db)
    return f"{nm}({m.group(1)})" if nm else theme


def parse_theme_trend(text: str) -> list:
    """글 안의 테마동향 구역들 → [{session, strong:[..], weak:[..], issues:[{theme, direction, head, body, stocks}]}]."""
    lines = [ln.strip() for ln in (text or "").split("\n")]
    heads = [i for i, ln in enumerate(lines) if THEME_HEAD_RE.search(ln)]
    out = []
    for k, h in enumerate(heads):
        end = heads[k + 1] if k + 1 < len(heads) else len(lines)
        seg = lines[h:end]
        m = THEME_HEAD_RE.search(seg[0])
        sec = {"session": (m.group(1) or "") if m else "", "strong": [], "weak": [], "issues": []}
        i = 1
        while i < len(seg):
            ln = seg[i]
            if ln == "강세 테마" and i + 1 < len(seg):
                sec["strong"] = _split_list(seg[i + 1]); i += 2; continue
            if ln == "약세 테마" and i + 1 < len(seg):
                sec["weak"] = _split_list(seg[i + 1]); i += 2; continue
            if ln.replace(" ", "") == "이슈요약":
                i += 1
                while i < len(seg):
                    if (i + 1 < len(seg) and not seg[i].startswith("▷") and _DIR_RE.search(seg[i + 1])
                            and not seg[i + 1].startswith("▷")):
                        theme, head = seg[i], seg[i + 1]
                        # ★ 12-23 대장 "종목이 들어가는 부분은 종목명도" — 개별 종목 이슈는 원문에 '(011170)'처럼 코드만 남음
                        #   (이름은 링크라 HTML을 풀면 떨어져 나감) → 종목 마스터에서 이름을 찾아 '롯데케미칼(011170)'로
                        theme = code_theme_name(theme)
                        body, j = [], i + 2
                        while j < len(seg) and seg[j].startswith("▷"):
                            body.append(seg[j]); j += 1
                        last = body[-1] if body else ""
                        sm = re.search(r"(?:금일|소식에|속)\s*(.+?)\s*등\s", last)
                        stocks = [re.sub(r"^(금일|이에|이)\s+", "", x).replace(" ", "") for x in (_split_list(sm.group(1)) if sm else [])]
                        d = _DIR_RE.search(head).group(1)
                        sec["issues"].append({"theme": theme, "direction": "하락" if d in ("하락", "약세", "급락") else "상승",
                                              "head": head, "body": "\n".join(body)[:6000], "stocks": stocks[:40]})
                        i = j
                    else:
                        i += 1
                break
            i += 1
        if sec["strong"] or sec["weak"] or sec["issues"]:
            out.append(sec)
    return out


def save_theme_trend(secs: list, date: str, db: str = None, via: str = "한투") -> dict:
    """→ {saved_secs, saved_issues}. 같은 날·같은 장(오전/오후)은 덮어씀(나중 것이 최신)."""
    import json as _json
    c = sqlite3.connect(db or LEDGER_DB, timeout=10)
    c.execute("CREATE TABLE IF NOT EXISTS theme_trend (date TEXT, session TEXT, strong TEXT, weak TEXT, src TEXT, saved_at TEXT, "
              "PRIMARY KEY(date, session))")
    c.execute("CREATE TABLE IF NOT EXISTS theme_issue (date TEXT, session TEXT, theme TEXT, direction TEXT, head TEXT, body TEXT, "
              "stocks TEXT, PRIMARY KEY(date, session, theme))")
    now = datetime.datetime.now().isoformat(timespec="seconds")
    ni = 0
    try:
        for s in secs:
            c.execute("INSERT OR REPLACE INTO theme_trend VALUES (?,?,?,?,?,?)",
                      (date, s["session"], _json.dumps(s["strong"], ensure_ascii=False), _json.dumps(s["weak"], ensure_ascii=False),
                       f"대장 {via} 인포스탁 {s['session']} 테마동향(대시보드 HTML)", now))
            for it in s["issues"]:
                c.execute("INSERT OR REPLACE INTO theme_issue VALUES (?,?,?,?,?,?,?)",
                          (date, s["session"], it["theme"], it["direction"], it["head"], it["body"],
                           _json.dumps(it["stocks"], ensure_ascii=False)))
                ni += 1
        c.commit()
    finally:
        c.close()
    return {"saved_secs": len(secs), "saved_issues": ni}



# ============================================================
# ★ 12-23 ③ 인포스탁 '내일의 이슈&테마 스케줄' (대장 한투 HTS 저장 HTML — 테마동향·특징주와 같은 화면에 끌어다 놓기)
#   → 📅 이벤트 달력(intelligence/event_hub · money_weather.db events)에 한 줄씩. 출처 = 인포스탁 스케줄(원문 그대로).
#   종류는 글자로만 나눔(AI 안 씀): 나라 표시(美)·日)…)+지표 → 경제지표 · 중앙은행·의사록 → 통화정책 · 신규 상장 → IPO·상장 ·
#   추가상장·변경상장·보호예수 해제 → 물량(상장·보호예수) · 정부·정책 → 정책·규제 · 실적 → 실적 · 나머지 기타.
# ============================================================
SCHED_HEAD_RE = re.compile(r"제목\s*:\s*[^\n]*이슈\s*&\s*테마\s*스케줄")
SCHED_DAY_RE = re.compile(r"(\d{1,2})월\s*(\d{1,2})일")
SCHED_ITEM_RE = re.compile(r"^\s*(\d{1,3})\.\s*(.+)$")
_SCHED_KIND = [
    (r"(FOMC|BOJ|ECB|일본은행|연준|금통위|중앙은행|금융정책|통화정책|의사록|기준금리)", "통화정책"),
    (r"신규\s*상장", "IPO·상장"),
    (r"(추가상장|변경상장|보호예수|의무보유)", "물량(상장·보호예수)"),
    (r"^(美|日|中|英|獨|佛|유로|EU|韓)\)|지수|지표|GDP|CPI|PCE|PPI|고용|소득|소비|주택|재고|내구재|MBA|PMI|ISM|인구동향|수출입|무역", "경제지표"),
    (r"(실적|잠정|어닝)", "실적"),
    (r"(정부|국회|정책|규제|발표|법안|공공기관|금융위|기재부|산업부)", "정책·규제"),
    (r"(학회|전시|컨퍼런스|포럼|CES|박람회)", "학회·전시"),
]


def schedule_kind(title: str) -> str:
    for pat, kind in _SCHED_KIND:
        if re.search(pat, title):
            return kind
    return "기타"


def parse_schedule(text: str, file_date: str = None) -> list:
    """글 안의 '내일의 이슈&테마 스케줄' 구역들 → [{date, items:[{no, title, kind}]}].
    날짜는 본문 'M월 D일'(연도는 파일 날짜 기준, 12월 파일에 1월 일정이면 다음 해)."""
    lines = [ln.strip() for ln in (text or "").split("\n")]
    heads = [i for i, ln in enumerate(lines) if SCHED_HEAD_RE.search(ln)]
    base = None
    try:
        base = datetime.date.fromisoformat(file_date) if file_date else None
    except ValueError:
        base = None
    out = []
    for k, h in enumerate(heads):
        end = heads[k + 1] if k + 1 < len(heads) else len(lines)
        day, items = None, []
        for ln in lines[h + 1:end]:
            if ln.startswith("※") or "Copyright" in ln:
                break
            if day is None:
                m = SCHED_DAY_RE.search(ln)
                if m:
                    y = (base or datetime.date.today()).year
                    mo, d = int(m.group(1)), int(m.group(2))
                    if base and mo < base.month - 6:
                        y += 1
                    try:
                        day = datetime.date(y, mo, d).isoformat()
                    except ValueError:
                        day = None
                    continue
            m = SCHED_ITEM_RE.match(ln)
            if m and day:
                t = re.sub(r"\s+", " ", m.group(2)).strip()
                items.append({"no": int(m.group(1)), "title": t, "kind": schedule_kind(t)})
        if day and items:
            out.append({"date": day, "items": items})
    return out


def save_schedule(secs: list, add=None) -> dict:
    """→ {saved_sched, sched_dates}. 이벤트 허브 add()가 같은 날 같은 일정은 새로 안 넣고 빈 칸만 채움."""
    if add is None:
        import sys as _sys
        if _HERE not in _sys.path:
            _sys.path.insert(0, _HERE)
        import event_hub
        add, rec = event_hub.add, event_hub._econ_rec
    else:
        rec = lambda t: ""   # noqa: E731
    n = 0
    for s in secs:
        for it in s["items"]:
            kind = it["kind"]
            # '(현지시간)'은 칸 설명으로 — 제목에 남으면 서로 다른 미국 지표끼리 비슷하다고 합쳐짐(원유재고=MBA 모기지)
            local = "(현지시간)" in it["title"]
            title = it["title"].replace("(현지시간)", "").strip()
            recurrence = rec(title) if kind == "경제지표" else ("oneoff" if kind != "통화정책" else "monthly")
            n += bool(add(s["date"], kind, title, f"인포스탁 내일의 이슈&테마 스케줄 {s['date']} #{it['no']}",
                          recurrence=recurrence, origin="인포스탁 스케줄", detail="현지시간" if local else "",
                          exact=kind not in ("경제지표", "통화정책")))   # 회사 일정은 제목이 같을 때만 합침
    return {"saved_sched": n, "sched_dates": [s["date"] for s in secs]}
