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
    "로봇_주관심": ["TSLA", "SYM", "TER"],
    "바이오_대형비만": ["LLY", "NVO"],
    "바이오_신약": ["XBI", "AMGN"],
    "화장품": ["ELF", "EL"],
    "철강": ["NUE", "STLD"],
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
    "BE": {"name": "블룸에너지", "theme": "연료전지(SOFC)·AI 데이터센터 현장 전력 — 5종목 직접 장비 공급(대장)", "source": "대장 12-02",
           "kr": [("126340", "비나텍"), ("010120", "LS ELECTRIC"), ("417200", "LS머트리얼즈"),
                  ("089890", "코세스"),
                  # ★ 12-06 서진시스템 뺌(대장 "ESS 쪽과 오히려 연동") — BE 1년 검증 +0.9%p·앞반 -0.1로 약함, FLNC(플루언스) 혼자 ±5% 날 +1.4%p(66%)
                  ("452280", "한선엔지니어링")]},          # ★ 12-03 추가(대장 OK) — 피팅·밸브, 메리츠 연료전지 9개사·블룸 공급망 기사
}


def anchors_of(code: str) -> list:
    """한국 종목코드 → [(미국 티커, 이름, 테마, 출처)] — 그 종목이 묶인 미국 닻."""
    return [(t, a["name"], a["theme"], a["source"]) for t, a in STOCK_ANCHORS.items() if any(c == code for c, _ in a["kr"])]


def anchor_report(get=None) -> str:
    """리나 `!닻` — 미국 닻별 어젯밤 정규장 등락 + 한국 관련주."""
    L = ["⚓ **미국 닻 → 한국 관련주** (어젯밤 미국 정규장 종가 기준 · 묶음은 대장 분류)"]
    for t, a in STOCK_ANCHORS.items():
        m = last_move(daily(t, get=get))
        mv = f"{m[1]:+.2f}% ({m[0]})" if m else "시세 못 받음"
        L.append(f"   {mark(m[1]) if m else ''} **{a['name']}**({t}) {mv} · {a['theme']}")
        L.append(f"      → {', '.join(n for _, n in a['kr'])}  _({a['source']})_")
    return "\n".join(L)


ANCHOR_ALERT = 5.0     # ★ 12-02 대장 "블룸이 뜨면 다음 날 관심 갖고 들어가는 거지" — 닻이 ±5% 넘게 움직인 날만 아침 알림


def anchor_alert(get=None, th: float = ANCHOR_ALERT) -> str:
    """어젯밤 미국 닻이 ±th% 넘게 움직였으면 리나 아침 DM 문구, 아니면 ''."""
    L = []
    for t, a in STOCK_ANCHORS.items():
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
