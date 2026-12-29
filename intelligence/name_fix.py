"""
name_fix.py — 받아쓰기(Whisper) 종목명 보정: 소리 비슷한 실제 종목으로 (2026-12-07, 대장)
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
대장(12-07): MTN 전문가 전략에 "탄일전기·사면·암호텍"이 나옴 → 실제는 산일전기·삼현·아모텍. "종목명은 더 정확해야, 보정이 필요해."
  ① 요약문에서 종목 이름처럼 보이는 것을 하이쿠가 뽑음(어떤 분야 얘기였는지 같이)
  ② 실제 상장 종목(kr_stock_master)에 그대로 있으면 통과
  ③ 없으면 '소리' 기준으로 비슷한 종목 후보를 찾음 — 글자를 자음·모음으로 쪼개 비교(암호텍=ㅇㅏㅁㅎㅗ.. ↔ 아모텍=ㅇㅏㅁㅗ..)
     → 후보와 각 후보의 테마(분야)를 하이쿠에 주고, 방송 맥락에 맞는 하나를 고르게 함(못 고르면 '(확인 필요)')
  ④ 요약문에서 바꿔 씀: "아모텍" (원래 받아쓰기 이름은 끝에 '종목명 보정' 한 줄로 남김)
실패하면 원문 그대로(보정이 요약을 막지 않음).
"""
import json
import os
import re
import sqlite3

_BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
THEME_DB = os.path.join(_BASE, "lina_bot", "kr_theme_finance.db")
MODEL = "claude-haiku-5-5"
MAX_DIST = 2
_NAMES = {"list": None}
# ★ 12-14 대장이 확인해 준 받아쓰기 → 실제 종목(AI가 짧은 이름이라 확신 못 해 '?'로 넘기던 것). 대장 확인분만 여기 추가.
KNOWN = {"사면": "삼현", "CNS": "LG씨엔에스", "LG CNS": "LG씨엔에스", "LGCNS": "LG씨엔에스", "삼성 STS": "삼성에스디에스",
         "삼성STS": "삼성에스디에스",
         # ★ 12-15 MTN 요약에서 '?'로 남은 것 — 맥락 확인분(비만약 DND·G2G, 메타 AI글라스 디비하이텍, 신규상장 보안주)
         "디비하이텍": "DB하이텍", "DND": "디앤디파마텍", "G2G": "지투지바이오", "NQ화이트해트": "엔키화이트햇",
         "신성에스텍": "신성에스티",
         "에스페리스": "엑스페릭스",                  # ★ 12-15 대장 확인(핵융합 인수설)
         # ★ 12-17 대장 확인(자율주행 묶음) — 영어 약칭으로 적힌 것, 정식 이름은 마스터 기준
         "MOTREX": "모트렉스", "MCNEX": "엠씨넥스", "ADTechnology": "에이디테크놀로지", "AD테크놀로지": "에이디테크놀로지",
         "하이비전시스템": "하이비젼시스템", "TSE": "티에스이", "SOS랩": "에스오에스랩", "TLB": "티엘비",
         # ★ 12-18 대장 확인(MTN 2부) — 받아쓰기·구사명·약칭 → 마스터 정식 이름
         "윈스": "윈스테크넷", "하나손보": "한화손해보험", "G2바이오": "지투지바이오",
         "지엘파마": "지엘팜텍", "IT센글로벌": "아이티센글로벌", "EV첨단소재": "이브이첨단소재",
         # ★ 12-22 대장 확인 — 영문 약칭·사명 변경
         "PSK홀딩스": "피에스케이홀딩스", "LIG넥스원": "LIG디펜스앤에어로스페이스", "SL": "에스엘",
         # ★ 12-23 대장 확인 — 영문 약칭·줄임말 → 마스터 정식 이름 (한전→한컴은 안 넣음: '한전'은 보통 한국전력이라 늘 바꾸면 틀림)
         "PSK": "피에스케이", "WCP": "더블유씨피", "한화에어로": "한화에어로스페이스", "BHI": "비에이치아이",
         "JS링크": "제이에스링크", "유니온머티리얼즈": "유니온머티리얼", "티플렉스": "티플랙스", "에피스": "삼성에피스홀딩스",
         "SM": "에스엠", "JYP": "JYP Ent.", "YG엔터": "와이지엔터테인먼트", "YG플러스": "YG PLUS",
         "TSA": "티에스이",
         # ★ 12-24 대장 확인 — 받아쓰기 갈림(룬이=누리 추정: 방송 '2년 전에도 경영진이…' 문맥 · 삼성바이오에피스=상장사는 삼성에피스홀딩스,
         #   방송이 '삼성바이오에피스, 삼성바이오로직스'를 나란히 말해 로직스로 바꾸면 두 종목이 하나로 합쳐짐)
         "G2파워": "지투파워", "LS코에너지": "LS에코에너지", "3미금속": "삼미금속", "룬이": "루닛",
         "삼성바이오에피스": "삼성에피스홀딩스",
         # ★ 12-24 대장 정정: JS링크 = 제이에스링크(유전체 분석 + 로봇용 영구자석 100억 공급계약, 12-23 희토류 상한가) — 12-23에 와이제이링크로 잘못 넣었음
         # ★ 12-24 재뉴·재논 = 제논(12-24 신규 상장 AI 테마주 — 이벤트 달력 'MTN 제논 신규 상장'으로 확인, 마스터엔 아직 없음)
         "재뉴": "제논", "재논": "제논",
         # ★ 12-28 대장 확인(아침 방송 요약) — 풀네임·영문 약칭·받아쓰기 갈림
         "한국전력기술": "한전기술", "SBB테크": "에스비비테크", "CMTX": "씨엠티엑스", "진이너스": "지니너스",
         "GC지놈": "지씨지놈", "고려화연": "고려아연",
         # ★ 12-30 아침 보정 줄(대장 공유) — 맞게 고친 것 굳히기(AI 안 묻게): 영문·약칭·받아쓰기
         "LS일렉트릭": "LS ELECTRIC", "나라스페이스": "나라스페이스테크놀로지", "AhnLab": "안랩",
         "앤키화이트햇": "엔키화이트햇", "LNF": "엘앤에프", "L&F": "엘앤에프", "하나시스템": "한화시스템"}   # 하나시스템 = 대장 확인(상장사 없음)   # TSA = 누리 추정(12-23 MTN '인텍플러스나 PSK, 테스, TSA 일제히 하락' — 반도체 소켓 TSE)
# ★ 12-18 외국계(950xxx)·당일 신규상장 등 마스터에 아직 없지만 실제 상장 확인된 이름 — '(확인 필요)' 꼬리표만 뗌
KEEP_REAL = {"소마젠", "다비오", "제논"}   # ★ 12-24 제논: 그날 신규 상장(마스터 반영 전)
# ★ 12-28 대장 확인 — 상장사가 아니라 비상장 회사로 보이는 이름: '?' 대신 '(비상장)'으로 적고 AI에 안 물음
NOT_LISTED = {"한솔일텍"}
NOT_LISTED_TAG = "(비상장)"
# ★ 12-17 종목명이 아니어도 늘 틀리는 받아쓰기 낱말 — 본문에서 그대로 바꿈(AI에 안 물음)
TYPOS = {"대안항공": "대한항공", "이조호": "이주호", "히토류": "희토류"}   # ★ 12-23 대장: 이코노보이스 이주호 대표(전문가 이름 받아쓰기)
# ★ 12-16 마스터엔 영문인데 방송·글에선 한글로 부르는 게 자연스러운 이름 — 고치지 않고 꼬리표만 뗌(요약에 '네이버→?'가 붙었음)
KEEP = {"네이버": "NAVER"}
TAG = "(확인 필요)"


def jamo(s: str) -> list:
    out = []
    for ch in s.replace(" ", ""):
        c = ord(ch) - 0xAC00
        if 0 <= c < 11172:
            out += [chr(0x1100 + c // 588), chr(0x1161 + (c % 588) // 28)] + ([chr(0x11A7 + c % 28)] if c % 28 else [])
        else:
            out.append(ch.upper())
    return out


def lev(a, b) -> int:
    p = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        q = [i]
        for j, y in enumerate(b, 1):
            q.append(min(p[j] + 1, q[j - 1] + 1, p[j - 1] + (x != y)))
        p = q
    return p[-1]


def all_names(db: str = THEME_DB) -> list:
    if _NAMES["list"] is None:
        try:
            c = sqlite3.connect(db, timeout=5)
            _NAMES["list"] = [r[0] for r in c.execute("SELECT name FROM kr_stock_master") if r[0]]
            c.close()
        except Exception as e:
            print(f"⚠️ [종목명 보정] 종목 목록 오류: {e}")
            _NAMES["list"] = []
    return _NAMES["list"]


def is_real(name: str, names: list) -> bool:
    n = name.replace(" ", "")
    return any(n == x.replace(" ", "") for x in names)


_LETTER = {"A": "에이", "B": "비", "C": "씨", "D": "디", "E": "이", "F": "에프", "G": "지", "H": "에이치", "I": "아이", "J": "제이",
           "K": "케이", "L": "엘", "M": "엠", "N": "엔", "O": "오", "P": "피", "Q": "큐", "R": "알", "S": "에스", "T": "티", "U": "유",
           "V": "브이", "W": "더블유", "X": "엑스", "Y": "와이", "Z": "지"}
_DIGIT = {"0": ("영", "제로"), "1": ("일", "원"), "2": ("이", "투"), "3": ("삼", "쓰리"), "4": ("사", "포"), "5": ("오", "파이브"),
          "6": ("육", "식스"), "7": ("칠", "세븐"), "8": ("팔", "에잇"), "9": ("구", "나인")}


def sound_variants(name: str) -> list:
    """★ 12-24 대장 "비슷하게 받아쓰니 비슷한 이름을 찾아봐야" — 영문·숫자를 소리로 읽은 변형들(G2파워 → 지투파워·지이파워,
    JS링크 → 제이에스링크, 3미금속 → 삼미금속). 원래 이름도 포함."""
    outs = [""]
    for ch in name.replace(" ", ""):
        u = ch.upper()
        if u in _LETTER:
            outs = [o + _LETTER[u] for o in outs]
        elif ch in _DIGIT:
            outs = [o + v for o in outs for v in _DIGIT[ch]]
        else:
            outs = [o + ch for o in outs]
        outs = outs[:16]
    return list(dict.fromkeys([name.replace(" ", "")] + outs))


def candidates(name: str, names: list, k: int = 5) -> list:
    """소리 비슷한 실제 종목 [(거리, 이름)] — 짧은 이름(2글자)은 1글자 길이 차까지만. ★ 12-24 영문·숫자 소리 변형까지."""
    best = {}
    for v in sound_variants(name):
        jw, n = jamo(v), len(v)
        for x in names:
            if abs(len(x) - n) > 1:
                continue
            d = lev(jw, jamo(x))
            if d <= MAX_DIST and d < best.get(x, 99):
                best[x] = d
    return sorted((d, x) for x, d in best.items())[:k]


def todays_new_listings(day: str = None) -> list:
    """★ 12-24 그날 신규 상장(이벤트 달력) — 마스터에 아직 없어 '확인 필요'가 되던 것(제논) 후보에 넣기."""
    import datetime as _dt
    day = day or _dt.date.today().isoformat()
    try:
        c = sqlite3.connect(f"file:{os.path.join(_BASE, 'intelligence', 'money_weather.db')}?mode=ro", uri=True, timeout=5)
        rows = [r[0] for r in c.execute("SELECT title FROM events WHERE date=? AND kind LIKE 'IPO%'", (day,))]
        c.close()
    except Exception:
        return []
    out = []
    for t in rows:
        m = re.match(r"(?:신규상장주\s*)?([가-힣A-Za-z0-9]+)\s*(?:신규\s*상장|상장|IPO|데뷔)", t)
        if m and m.group(1) not in ("신규", "신규상장주", "예정", "댄스팀"):
            out.append(m.group(1))
    return list(dict.fromkeys(out))


def themes_of(name: str, db: str = THEME_DB) -> str:
    try:
        c = sqlite3.connect(db, timeout=5)
        rows = c.execute("SELECT DISTINCT theme_name FROM kr_theme_stocks WHERE stock_name LIKE ? LIMIT 4",
                         (f"{name}KOS%",)).fetchall()
        c.close()
        return ", ".join(r[0] for r in rows)
    except Exception:
        return ""


def _ask(prompt: str, max_tokens: int = 6000) -> str:
    import anthropic
    from common_utils import extract_claude_text
    res = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY")).messages.create(
        model=MODEL, max_tokens=max_tokens, messages=[{"role": "user", "content": prompt}])
    return extract_claude_text(res)


def _json(text: str):
    m = re.search(r"[\[{].*[\]}]", text or "", re.S)
    return json.loads(m.group(0)) if m else None


def extract(text: str, ask=_ask) -> list:
    """→ [{"name": 받아쓴 이름, "ctx": 어떤 분야·맥락}]."""
    r = _json(ask("아래 증권 방송 요약에서 '한국 상장 종목 이름'으로 쓰인 것만 전부 뽑아. 음성인식이라 틀린 이름도 그대로 적어. "
                  "지수·업종·해외 종목·회사 아닌 말은 빼.\n"
                  'JSON 배열만: [{"name":"요약에 적힌 그대로","ctx":"그 종목을 말한 분야·맥락 10자 안팎"}]\n\n' + text))
    return [x for x in (r or []) if isinstance(x, dict) and x.get("name")]


def resolve(items: list, ask=_ask) -> dict:
    """items [{"name","ctx","cands":[(이름, 테마)]}] → {받아쓴 이름: 고른 실제 이름 또는 ""}."""
    if not items:
        return {}
    lines = []
    for it in items:
        cs = " / ".join(f"{n}({t or '테마 정보 없음'})" for n, t in it["cands"]) or "후보 없음"
        lines.append(f"- 받아쓴 이름 '{it['name']}' · 맥락: {it.get('ctx', '')} · 소리 비슷한 실제 종목: {cs}")
    r = _json(ask("증권 방송 음성인식에서 종목 이름이 틀리게 적혔어. 각 이름마다 소리가 비슷한 실제 종목 후보와 그 테마를 줄게. "
                  "테마 정보가 없으면 네가 아는 그 회사의 실제 사업으로 판단해. 맥락(분야)에 맞는 실제 종목 하나를 골라. "
                  "맥락에 맞는 게 없거나 확신 없으면 빈 문자열.\n"
                  + "\n".join(lines) + '\n\nJSON 객체만: {"받아쓴 이름":"고른 실제 종목 이름 또는 빈 문자열"}'))
    return {k: (v if isinstance(v, str) else "") for k, v in (r or {}).items()}


_SEP = r"[\s,·/()\[\]\-]"


def _replace(text: str, old: str, new: str) -> str:
    """★ 12-07 아라 리나 리뷰 7: '사면→삼현'이 '주식을 사면'까지 바꿀 위험 — 앞뒤가 글자로 이어진 단어 속은 안 바꾸고,
    2글자 이하 짧은 이름은 목록 안(앞뒤가 쉼표·가운뎃점·괄호, 또는 뒤에 ' 등')일 때만 바꿈."""
    # ★ 12-15 요약 AI가 이제 어색한 이름에 '(확인 필요)'를 스스로 붙임 → 그 꼬리표 달린 이름은 길이와 상관없이 바로 고침
    #   (아래 일반 치환은 '(확인 필요)' 앞은 안 바꿔서, 사면(확인 필요)·디비하이텍(확인 필요)가 그대로 남았음)
    text = re.sub(r"(?<![가-힣A-Za-z0-9])" + re.escape(old) + r"\s*\(확인 필요\)", new, text)
    if len(old.replace(" ", "")) <= 2:
        pat = r"(^|[,·/(\[]\s*|:\s*)" + re.escape(old) + r"(?=\s*[,·/)\]]|\s+등|\s*$)"
        return re.sub(pat, lambda m: m.group(1) + new, text, flags=re.M)
    return re.sub(r"(?<![가-힣A-Za-z0-9])" + re.escape(old) + r"(?![A-Za-z0-9]|\(확인 필요\))", new, text)


def fix(text: str, ask=_ask, names: list = None) -> tuple:
    """요약문 → (보정된 요약문, [(받아쓴 이름, 고친 이름 또는 '')]). 실패면 (원문, [])."""
    try:
        names = names if names is not None else all_names()
        for a, b in TYPOS.items():                   # ★ 12-17 '통합 대안항공 출범'
            text = text.replace(a, b)
        if not names:
            return text, []
        found = extract(text, ask)
        try:                                        # 영문 약칭(HVM=에이치브이엠)은 기존 자동 약칭표로
            import stock_name_alias
            alias = stock_name_alias.build(names)
        except Exception:
            alias = {}
        todo = []
        for it in found:
            nm = it["name"].strip().strip("*").replace(TAG, "").strip()      # ★ 12-15 꼬리표째 뽑혀 와도 이름만
            if nm in KEEP and is_real(KEEP[nm], names):
                text = re.sub(re.escape(nm) + r"\s*" + re.escape(TAG), nm, text)
                continue
            if nm in NOT_LISTED:                         # ★ 12-28 비상장 — 바꾸지 않고 꼬리표만 '(비상장)'
                if re.search(re.escape(nm) + r"\s*" + re.escape(TAG), text):
                    text = re.sub(re.escape(nm) + r"\s*" + re.escape(TAG), nm + NOT_LISTED_TAG, text)
                elif NOT_LISTED_TAG not in text.split(nm, 1)[-1][:8]:
                    text = text.replace(nm, nm + NOT_LISTED_TAG, 1)
                continue
            if nm in KEEP_REAL:
                text = re.sub(re.escape(nm) + r"\s*" + re.escape(TAG), nm, text)
                continue
            if not nm or is_real(nm, names) or nm in {t["name"] for t in todo}:
                continue
            kn = KNOWN.get(nm) or KNOWN.get(nm.replace(" ", ""))
            if kn:                                   # 대장 확인분 — AI에 안 묻고 바로
                todo.append({"name": nm, "ctx": it.get("ctx", ""), "cands": [], "known": kn})
                continue
            al = alias.get(nm.replace(" ", "").upper())
            if al:
                todo.append({"name": nm, "ctx": it.get("ctx", ""), "cands": [(al, themes_of(al))]})
                continue
            cs = candidates(nm, names + [x for x in todays_new_listings() if x not in names])
            todo.append({"name": nm, "ctx": it.get("ctx", ""), "cands": [(n, themes_of(n)) for _, n in cs]})
        if not todo:
            return text, []
        pick = resolve([t for t in todo if t["cands"]], ask)
        changes = []
        for t in todo:
            new = t.get("known") or pick.get(t["name"], "")
            if new and not is_real(new, names) and new not in KEEP_REAL and new not in todays_new_listings():
                new = ""                             # 하이쿠가 후보 밖 이름을 지어내면 안 씀
            if new:
                text = _replace(text, t["name"], new)
            elif "(확인 필요)" not in text.split(t["name"], 1)[-1][:8]:
                text = text.replace(t["name"], f"{t['name']}(확인 필요)", 1)
            changes.append((t["name"], new))
            # ★ 12-24 대장이 고르기 쉽게: 모르면 후보 3개, 고쳤는데 비슷한 실제 종목이 또 있으면 '비슷:'(JS링크 → 제이에스링크/와이제이링크)
            others = [n for n, _th in t["cands"] if n != new][:3]
            t["note"] = (f"(후보: {'·'.join(others)})" if not new and others else
                         (f"(비슷: {'·'.join(others[:2])})" if new and not t.get("known") and others else ""))
        if changes:
            notes = {t["name"]: t.get("note", "") for t in todo}
            text += "\n🔧 종목명 보정(받아쓰기→실제): " + " · ".join(f"{a}→{b or '?'}{notes.get(a, '')}" for a, b in changes)
        return text, changes
    except Exception as e:
        print(f"⚠️ [종목명 보정] 실패 — 원문 그대로: {e}")
        return text, []
