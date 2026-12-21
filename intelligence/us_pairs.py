"""
us_pairs.py — 우리 관심그룹(분야) ↔ 미국 짝꿍 대표주, 밤사이 미국 등락으로 '오늘 분야 순풍·역풍' (2026-11-25, 대장)
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
대장: "관심종목 섹터 지도와 연동해서 미장 대표 종목 2~3개씩 — 야간 변화를 보여주고 우리 지도에 별표 정도만."
(11-24: 일본·대만·한국이 미국과 제일 비슷하게 움직임 — 반도체 공급망 국가)
→ 분야마다 미국 짝꿍 2~3개(대장 OK 11-25)의 '어젯밤 미국 정규장 등락'(전일 종가 대비) 평균을 내서
  ⭐ 순풍(+2%↑) / 🔻 역풍(-2%↓)을 섹터맵에 표시. 근거(짝꿍별 등락)도 같이.
  · 시세: 야후 일봉(정규장 종가끼리 비교 — 한국 아침엔 미국장이 끝나 있음). 애프터·24시간 거래는 안 봄.
  · 표에 없는 분야는 표시 없음. 짝꿍 고치려면 PAIRS만 바꾸면 됨.
검증: backtest/us_pairs_validate.py (미국 짝꿍 밤 등락 → 다음 날 우리 분야 시가·종가, 시장 대비).
"""
import datetime
import time

import requests

UA = {"User-Agent": "Mozilla/5.0"}
CHART = "https://query1.finance.yahoo.com/v8/finance/chart/{}?interval=1d&range={}"
STRONG = 2.0          # ⭐/🔻 기준(짝꿍 평균 등락 %)
TTL = 600

PAIRS = {
    "S7 대형주": ["NVDA", "MU", "SKHY"],
    "반도체_HBM패키징": ["NVDA", "MU", "AMD"],
    "반도체_전공정장비": ["AMAT", "LRCX", "KLAC"],
    "반도체_소재부품": ["AMAT", "LRCX", "ENTG"],
    "반도체_후공정테스트": ["TER", "AMKR"],
    "반도체_기판PCB": ["AVGO", "DELL", "SMCI"],
    "반도체_MLCC": ["AVGO", "DELL", "SMCI"],
    "반도체_유리기판": ["INTC", "AMD"],
    "전력_변압기": ["GEV", "ETN", "VRT"],
    "전력_전선케이블": ["GEV", "ETN", "VRT"],
    "원전_대형시공": ["CEG", "OKLO", "SMR"],
    "원전_기자재": ["CEG", "OKLO", "SMR"],
    "신재생_ESS": ["FLNC", "TSLA"],
    "2차전지_셀양극재": ["TSLA", "ALB", "QS"],
    "2차전지_소재전고체": ["TSLA", "ALB", "QS"],
    "조선": ["HII", "GD"],
    "조선_기자재엔진": ["HII", "GD"],
    "방산": ["LMT", "RTX", "NOC"],
    "우주": ["SPCX", "RKLB", "ASTS"],
    "통신": ["ANET", "GLW", "COHR"],
    "로봇_휴머노이드": ["TSLA", "SYM", "TER"],
    "로봇_피지컬AI자동화": ["TSLA", "SYM", "TER"],
    "바이오_대형비만": ["LLY", "NVO"],
    "바이오_신약": ["XBI", "AMGN"],
    "화장품": ["ELF", "EL"],
    "철강": ["NUE", "STLD"],
    # ★ 12-11 대장 관심그룹 재편(40개 분야) — 새 비AI 그룹 짝꿍(검증 전이라 RELIABLE 아님 = 화면엔 흐리게)
    "지주사": ["BRK-B", "KKR"],
    "증권": ["GS", "MS", "HOOD"],
    "자동차_부품": ["GM", "F", "APTV"],
    "게임": ["TTWO", "RBLX"],          # EA는 상장폐지(비상장 전환)라 시세 없음
    "건설_기계": ["CAT", "DE", "URI"],
    "해운": ["ZIM", "MATX"],
}

# ★ 11-25 검증(backtest/us_pairs_validate.py, 2024-11~2026-11 2년): 짝꿍 밤 등락 ↔ 다음 날 분야 '시장 대비 시가 갭' 상관이
#   0.15 이상인 분야만 ⭐/🔻를 진하게(믿을 만함). 나머지(화장품·철강·통신·조선·전선 등)는 짝꿍이 안 맞아 '참고'로만.
#   전체: ⭐날 분야가 시장보다 종가 +0.35%p(뒷반 +0.60) · 🔻날 -0.19%p, 효과는 거의 시가 갭에서 끝남(장중은 0 근처).
RELIABLE = {"반도체_전공정장비", "반도체_후공정테스트", "S7 대형주", "반도체_HBM패키징", "반도체_기판PCB",
            "반도체_유리기판", "반도체_소재부품", "신재생_ESS"}

# ★ 12-02 대장 '미국 닻(종목 단위)' — 분야 짝꿍(PAIRS)과 별개로, 미국 대표주 하나에 한국 관련주 묶음.
#   대장 가설(12-02): "미국이 선도하며 주가를 올리면 우리 쪽 연결된 놈들이 따라간다"(조선은 닻이 없어 반등 틀을 못 만듦).
#   '~향'(공식 공급·지분)과 달리 대장 분류 관련주 묶음 — 출처 표시. 고치려면 여기만.
STOCK_ANCHORS = {
    # 대장(12-02): 5종목 모두 블룸에너지에 직접 장비 공급 · 테슬라가 블룸에 원전 3기 분량 전력(연료전지) 발주 →
    #   현장 발전이라 민주당 환경 규제(인허가)도 비켜 가며 오를 가능성(대장 들은 분석). 공시 확인되면 섹터 엔진 '블룸향' 꼬리표 검토.
    # ★ 12-06 대장: 닻은 '선행'이 아니라 '후행'(효과가 아침 시가 갭에서 거의 끝남, backtest/anchor_check.py) → 봇엔 안 씀,
    #   단타 때 아침 지도로 — 대시보드 🎯후보 ⚓ 카드(06:00 판정). DM(07:20)은 alert=True인 닻만(BE, 기존대로).
    #   stats = 12-06 1년 검증: {종목: (닻 방향대로 움직인 비율 %, 시장 대비 종가 %p)} · idio=True면 '나스닥·반도체(QQQ·SMH) 뺀 혼자 움직임'으로 판정
    "BE": {"name": "블룸에너지", "theme": "연료전지(SOFC)·AI 데이터센터 현장 전력 — 직접 장비 공급(대장)", "source": "대장 12-02",
           "th": 5.0, "alert": True,
           "kr": [("126340", "비나텍"), ("010120", "LS ELECTRIC"), ("417200", "LS머트리얼즈"),
                  ("089890", "코세스"),
                  # ★ 12-06 서진시스템 뺌(대장 "ESS 쪽과 오히려 연동") — BE 1년 검증 +0.9%p·앞반 -0.1로 약함, FLNC(플루언스) 혼자 ±5% 날 +1.4%p(66%)
                  ("452280", "한선엔지니어링")],          # ★ 12-03 추가(대장 OK) — 피팅·밸브, 메리츠 연료전지 9개사·블룸 공급망 기사
           "stats": {"비나텍": (65, 3.5), "코세스": (65, 3.0), "LS머트리얼즈": (67, 2.2), "LS ELECTRIC": (67, 1.7), "한선엔지니어링": (64, 1.5)}},
    "SKHY": {"name": "SK하이닉스 ADR", "theme": "미국 상장 하이닉스 — 밤사이 하이닉스 값", "source": "검증 12-06(5개월치)",
             "th": 4.0, "kr": [("000660", "SK하이닉스"), ("402340", "SK스퀘어"), ("042700", "한미반도체")],
             "stats": {"SK하이닉스": (80, 3.7), "SK스퀘어": (73, 4.1), "한미반도체": (69, 2.9)}},
    "AMAT+KLAC+LRCX": {"name": "미국 반도체 장비 3사", "tickers": ["AMAT", "KLAC", "LRCX"], "idio": True,
                       "theme": "전공정 장비 — 한국 장비주", "source": "검증 12-06(혼자 움직인 날)", "th": 4.0,
                       "kr": [("095610", "테스"), ("319660", "피에스케이"), ("084370", "유진테크"), ("403870", "HPSP"),
                              ("240810", "원익IPS"), ("089030", "테크윙")],
                       "stats": {"테스": (81, 6.2), "피에스케이": (74, 6.1), "유진테크": (78, 5.4), "HPSP": (81, 4.2),
                                 "원익IPS": (69, 5.0), "테크윙": (81, 5.1)}},
    "PWR": {"name": "퀀타서비스", "theme": "미국 전력망 공사 — 전선·변압기", "source": "검증 12-06(혼자 움직인 날)", "idio": True,
            "th": 4.0, "kr": [("006340", "대원전선"), ("062040", "산일전기"), ("103590", "일진전기")],
            "stats": {"대원전선": (79, 5.0), "산일전기": (79, 4.3), "일진전기": (79, 3.8)}},
    # ★ 12-06 대장 "누리가 제시한 것들 모두 연동 — 단타·리나 등록 판단용, 정보는 많을수록 유리"(봇 매매엔 안 씀)
    "TER": {"name": "테러다인(테스트)", "theme": "반도체 테스트 장비 — 테스트 핸들러·소켓·장비", "source": "검증 12-06(혼자 움직인 날)",
            "idio": True, "th": 4.0,
            "kr": [("089030", "테크윙"), ("084370", "유진테크"), ("356860", "티엘비"), ("348210", "넥스틴")],
            "stats": {"테크윙": (73, 3.4), "유진테크": (79, 4.3), "티엘비": (72, 3.9)}},
    "MRVL": {"name": "마벨(광통신 칩)", "theme": "데이터센터 광통신 — 광부품·RF", "source": "검증 12-06(혼자 움직인 날)",
             "idio": True, "th": 4.0,
             "kr": [("069540", "빛과전자"), ("327260", "RF머트리얼즈"), ("138080", "오이솔루션"), ("046970", "우리로")],
             "stats": {"빛과전자": (74, 4.2), "RF머트리얼즈": (74, 4.0), "오이솔루션": (67, 2.7), "우리로": (76, 2.8)}},
    "MU": {"name": "마이크론", "theme": "메모리 — 하이닉스·삼성", "source": "검증 12-06(혼자 움직인 날)", "idio": True, "th": 4.0,
           "kr": [("000660", "SK하이닉스"), ("402340", "SK스퀘어"), ("005930", "삼성전자")],
           "stats": {"SK하이닉스": (77, 3.6), "SK스퀘어": (74, 3.8), "삼성전자": (73, 2.6)}},
    "SPCX": {"name": "스페이스X", "theme": "우주 — 위성·통신·발사체(혼자 움직임엔 약하고 미국 성장주 동반일 때 강함)",
             "source": "검증 12-06(6월 상장)", "th": 5.0,
             "kr": [("189300", "인텔리안테크"), ("272210", "한화시스템"), ("099320", "쎄트렉아이"), ("211270", "AP위성"),
                    ("274090", "켄코아에어로스페이스"), ("361390", "제노코")],
             "stats": {"인텔리안테크": (81, 2.0), "한화시스템": (74, 2.4), "쎄트렉아이": (70, 2.3), "AP위성": (78, 1.6),
                       "켄코아에어로스페이스": (70, 2.4), "제노코": (70, 1.4)}},
    # ★ 12-21 대장 "미국 닻에 추가 — 뉴스케일 등 원전(주로 SMR만) 방향타" · 1년 검증(backtest/anchor_check, ±5% 날 105번 —
    #   SMR은 하루 ±5%가 흔해 사건이 많음 → DM(alert)은 끄고 ⚓ 카드만): 오클로(OKLO)·NNE·LEU·BWXT도 봤지만 뉴스케일이 가장 고름
    "SMR": {"name": "뉴스케일(SMR)", "theme": "소형모듈원전(SMR) 방향타 — 오클로(OKLO)도 같은 방향(대장)", "source": "대장 12-21 + 검증",
            "th": 5.0,
            "kr": [("034020", "두산에너빌리티"), ("052690", "한전기술"), ("032820", "우리기술"), ("105840", "우진"), ("083650", "비에이치아이")],
            "stats": {"우리기술": (66, 1.9), "한전기술": (69, 1.5), "두산에너빌리티": (68, 1.4), "우진": (67, 1.4), "비에이치아이": (60, 1.3)}},
    "FLNC": {"name": "플루언스(ESS)", "theme": "ESS — 대장 '서진시스템은 ESS 쪽 연동'", "source": "대장 12-06 + 검증", "idio": True,
             "th": 5.0, "kr": [("178320", "서진시스템"), ("298040", "효성중공업")],
             "stats": {"서진시스템": (66, 1.4), "효성중공업": (63, 1.7)}},
}
BENCH = ("QQQ", "SMH")


def anchors_of(code: str) -> list:
    """한국 종목코드 → [(미국 티커, 이름, 테마, 출처)] — 그 종목이 묶인 미국 닻."""
    return [(t, a["name"], a["theme"], a["source"]) for t, a in STOCK_ANCHORS.items() if any(c == code for c, _ in a["kr"])]


def anchor_report(get=None) -> str:
    """리나 `!닻` — 미국 닻별 어젯밤 정규장 등락 + 한국 관련주."""
    L = ["⚓ **미국 닻 → 한국 관련주** (어젯밤 미국 정규장 종가 기준 · 묶음은 대장 분류)"]
    for t, a in STOCK_ANCHORS.items():
        m = anchor_move(t, a, get=get)
        m = (m["date"], m["raw"]) if m else None
        mv = f"{m[1]:+.2f}% ({m[0]})" if m else "시세 못 받음"
        L.append(f"   {mark(m[1]) if m else ''} **{a['name']}**({t}) {mv} · {a['theme']}")
        L.append(f"      → {', '.join(n for _, n in a['kr'])}  _({a['source']})_")
    return "\n".join(L)


ANCHOR_ALERT = 5.0     # ★ 12-02 대장 "블룸이 뜨면 다음 날 관심 갖고 들어가는 거지" — 닻이 ±5% 넘게 움직인 날만 아침 알림


def anchor_alert(get=None, th: float = ANCHOR_ALERT) -> str:
    """어젯밤 미국 닻이 ±th% 넘게 움직였으면 리나 아침 DM 문구, 아니면 ''."""
    L = []
    for t, a in STOCK_ANCHORS.items():
        if not a.get("alert"):                       # ★ 12-06 새 닻은 대시보드(⚓ 카드)만 — DM 늘리지 않음(대장)
            continue
        m = last_move(daily(t, get=get))
        if m and abs(m[1]) >= th:
            L.append(f"{'⭐' if m[1] > 0 else '🔻'} **{a['name']}**({t}) {m[1]:+.1f}% ({m[0]}) → 오늘 "
                     f"{'관심' if m[1] > 0 else '조심'}: {', '.join(n for _, n in a['kr'])}")
    return ("⚓ **미국 닻 알림** (어젯밤 ±%.0f%%↑ — 대장 분류 관련주)\n" % th + "\n".join(L)) if L else ""


_cache = {"t": 0, "data": None}


def tickers() -> list:
    return sorted({t for v in PAIRS.values() for t in v})


def daily(ticker: str, rng: str = "10d", get=None) -> list:
    """[(미국 날짜 'YYYY-MM-DD', 종가)] 오래된→최신. 실패하면 []."""
    get = get or (lambda url: requests.get(url, headers=UA, timeout=8).json())
    try:
        r = get(CHART.format(ticker, rng))["chart"]["result"][0]
        meta = r.get("meta") or {}
        off = int(meta.get("gmtoffset", -18000))
        day = lambda ts: datetime.datetime.fromtimestamp(ts + off, datetime.timezone.utc).strftime("%Y-%m-%d")
        tss, cls = r.get("timestamp") or [], r["indicators"]["quote"][0].get("close") or []
        out = []
        for i, (ts, c) in enumerate(zip(tss, cls)):
            # ★ 11-25 폰에서 '그저께' 숫자로 보임 — 야후가 장 끝난 뒤 한동안 마지막 날 일봉 종가를 비워 둠(None)
            #   → 그날이 regularMarketTime 날짜와 같으면 regularMarketPrice(정규장 종가)로 채움(안 그러면 하루 전 등락이 나옴)
            if c is None and i == len(tss) - 1 and meta.get("regularMarketPrice") and meta.get("regularMarketTime") \
                    and day(meta["regularMarketTime"]) == day(ts):
                c = meta["regularMarketPrice"]
            if c is not None:
                out.append((day(ts), float(c)))
        return out
    except Exception as e:
        print(f"⚠️ [미국짝꿍] {ticker} 조회 실패: {e}")
        return []


def last_move(rows: list):
    """일봉 → (미국 날짜, 전일 대비 %) — 마지막 두 종가. 모자라면 None."""
    if len(rows) < 2:
        return None
    (_, p0), (d1, p1) = rows[-2], rows[-1]
    return d1, (p1 / p0 - 1) * 100 if p0 else 0.0


def anchor_move(key: str, a: dict, get=None):
    """닻 하나의 어젯밤 움직임 → {"date", "raw"(티커 평균 %), "idio"(QQQ·SMH 평균 뺀 %), "judge"(판정에 쓰는 값)}. 못 받으면 None."""
    ms = [last_move(daily(t, get=get)) for t in a.get("tickers", [key])]
    ms = [m for m in ms if m]
    if not ms:
        return None
    raw = sum(m[1] for m in ms) / len(ms)
    bs = [last_move(daily(b, get=get)) for b in BENCH]
    bs = [b for b in bs if b and b[0] == ms[0][0]]
    idio = raw - sum(b[1] for b in bs) / len(bs) if bs else None
    judge = idio if (a.get("idio") and idio is not None) else raw
    return {"date": ms[0][0], "raw": raw, "idio": idio, "judge": judge}


import json as _json
import os as _os
ANCHOR_EXTRA = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "anchor_pairs.json")
HIGH_BETA_AT = 3          # 통계 동반 종목이 이만큼 이상 닻에 다 걸리면 🌀(특정 닻이 아니라 원래 크게 출렁이는 종목)


def anchor_extras(path: str = None) -> tuple:
    """backtest/anchor_check.py --extras 결과 → ({닻: [동반 종목]}, 기준 날짜). 없으면 ({}, None)."""
    try:
        with open(path or ANCHOR_EXTRA, encoding="utf-8") as f:
            d = _json.load(f)
        return d.get("pairs") or {}, d.get("date")
    except (OSError, ValueError):
        return {}, None


def anchor_codes() -> list:
    """⚓ 카드에 나오는 한국 종목코드 전부(대장 분류 묶음 + 통계 동반) — 장중 실시간 등락 조회용."""
    ex, _ = anchor_extras()
    codes = {c for a in STOCK_ANCHORS.values() for c, _ in a["kr"]}
    codes |= {r["code"] for v in ex.values() for r in v if r.get("code")}
    return sorted(codes)


def anchor_board(get=None) -> list:
    """★ 12-06 대장 — 대시보드 🎯후보 ⚓ 카드(06:00 한 번 판정): 닻마다 어젯밤 움직임·판정(⭐ 순풍 / 🔻 역풍 / 조용)·한국 묶음과 검증 숫자."""
    ex, ex_date = anchor_extras()
    cnt = {}
    for v in ex.values():
        for r in v:
            cnt[r["name"]] = cnt.get(r["name"], 0) + 1
    out = []
    for t, a in STOCK_ANCHORS.items():
        m = anchor_move(t, a, get=get)
        th = a.get("th", ANCHOR_ALERT)
        sig = "" if not m else ("up" if m["judge"] >= th else ("down" if m["judge"] <= -th else ""))
        out.append({"key": t, "name": a["name"], "theme": a["theme"], "th": th, "idio": bool(a.get("idio")),
                    "date": m["date"] if m else None, "raw": round(m["raw"], 2) if m else None,
                    "alone": round(m["idio"], 2) if m and m["idio"] is not None else None, "sig": sig,
                    "kr": [{"code": c, "name": n, "hit": (a.get("stats") or {}).get(n, (None, None))[0],
                            "close": (a.get("stats") or {}).get(n, (None, None))[1]} for c, n in a["kr"]],
                    "extra": [dict(r, beta=cnt.get(r["name"], 0) >= HIGH_BETA_AT) for r in ex.get(t, [])],
                    "extra_date": ex_date})
    out.sort(key=lambda x: (x["sig"] == "", -abs(x["raw"] or 0)))
    return out


def mark(avg) -> str:
    if avg is None:
        return ""
    return "⭐" if avg >= STRONG else ("🔻" if avg <= -STRONG else "")


def signals(get=None, now: float = None) -> dict:
    """{"date": 미국 날짜, "groups": {분야: {"avg", "mark", "pairs": [(티커, %)]}}} — 10분 캐시."""
    now = now or time.time()
    if get is None and _cache["data"] and now - _cache["t"] < TTL:
        return _cache["data"]
    moves = {}
    for t in tickers():
        m = last_move(daily(t, get=get))
        if m:
            moves[t] = m
    dates = sorted({d for d, _ in moves.values()})
    us_day = dates[-1] if dates else ""
    groups = {}
    for g, ts in PAIRS.items():
        pr = [(t, round(moves[t][1], 2)) for t in ts if t in moves and moves[t][0] == us_day]
        avg = round(sum(p for _, p in pr) / len(pr), 2) if pr else None
        groups[g] = {"avg": avg, "mark": mark(avg), "pairs": pr, "reliable": g in RELIABLE}
    data = {"date": us_day, "groups": groups}
    if get is None:
        _cache.update(t=now, data=data)
    return data


if __name__ == "__main__":
    s = signals()
    print("미국 기준일", s["date"])
    for g, v in sorted(s["groups"].items(), key=lambda x: -(x[1]["avg"] if x[1]["avg"] is not None else -99)):
        print(f"{v['mark'] or '  '} {g:16s} {v['avg'] if v['avg'] is not None else '-':>6} {v['pairs']}")
