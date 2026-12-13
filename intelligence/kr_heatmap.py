"""
kr_heatmap.py — 우리만의 한국 섹터맵: 한투 관심그룹(대장 분야 정리) 히트맵 데이터 (2026-11-24, 대장)
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
대장: "전체 맵·업종별 맵은 세이브티커가 주니, 우리만의 맵을 만들자 — 한투 관심종목 중심으로."
→ 대장이 한투 HTS에 분야별로 정리한 관심그룹(반도체_기판PCB, 전력_전선케이블, 로봇_주관심 …)을 칸으로,
  그 안 종목을 작은 칸으로 그린다. 칸 크기 = 시가총액(또는 거래대금), 색 = 오늘 등락률.
  · 그룹 구성: sector_watch.load_groups(한투 API) — 30분마다 다시 읽고 파일에 저장(한투 호출 최소화, 실패하면 저장본)
  · 시세·시총·거래대금: 네이버 다종목 시세(한 번에 120종목, 한투 초당 한도 안 씀) — 30초 캐시
  · 분야 등락 = 시총 가중 평균(대형주 영향 큼) + 단순 평균 · 오른 종목 비율 같이
  · new·SUB·isee5 같은 '분야 아닌 그룹'(sector_weather.NOT_SECTOR)은 따로 골라 볼 수 있게(분야 합계엔 안 넣음)
매매·알림 없음 — 보여주기만(대시보드 🗺️ 섹터맵 탭).
실행(확인용): venv/bin/python intelligence/kr_heatmap.py
"""
import datetime
import json
import os
import sys
import time

import requests

_HERE = os.path.dirname(os.path.abspath(__file__))
_BASE = os.path.dirname(_HERE)
for _d in ("core", "intelligence"):
    if os.path.join(_BASE, _d) not in sys.path:
        sys.path.insert(0, os.path.join(_BASE, _d))

GROUP_CACHE = os.path.join(_HERE, "kr_heatmap_groups.json")
GROUP_TTL = 1800          # 관심그룹 구성 30분마다
QUOTE_TTL = 30            # 시세 30초 캐시(대시보드 여러 번 열어도 네이버 한 번)
CHUNK = 100
NAVER = "https://polling.finance.naver.com/api/realtime/domestic/stock/"
INDEX = "https://m.stock.naver.com/api/index/{}/basic"
UA = {"User-Agent": "Mozilla/5.0"}
NOT_SECTOR = {"isee5", "sub", "new", "끼", "v알림", "신규", "신규추천", "서브", "고정"}

# ★ 11-24 대장 "삼성전자 칸이 너무 커 — 그 자리에 S7을": sbot 대형주(S7) 8종목을 한 분야로 묶고 다른 분야에선 뺌.
#   목록은 bots/sbot.py MEGA_CAP_CODES와 같아야 함(tests/test_kr_heatmap.py가 대조).
S7_NAME = "S7 대형주"
S7_CODES = {"005930": "삼성전자", "000660": "SK하이닉스", "402340": "SK스퀘어", "005935": "삼성전자우",
            "009150": "삼성전기", "032830": "삼성생명", "028260": "삼성물산", "005380": "현대차"}

# ★ 11-25 대장 "로봇 대장주는 레인보우로보틱스·로보티즈 — 얘네가 커야 해(원익홀딩스가 너무 큼)":
#   대장이 지정한 대장주는 어느 분야에 있든 그 분야에서 가장 큰 칸과 같은 크기 이상 + 👑. 이름으로 지정(여기만 고치면 됨).
#   대장 11-25 정리(intelligence/robot_map.py에도): 이름 → 대장 칸(카드에 표시)
LEADERS = {"레인보우로보틱스": "삼성향 대장", "로보티즈": "감속기·액추에이터 종합부품 대장",
           "현대오토에버": "현대차향 대장(보스턴다이내믹스 SW 총판·AS 통합 컨트롤러)", "현대모비스": "현대차향 부품 내재화 대장(아틀라스 관절·눈)", "원익홀딩스": "로봇손 대장(자회사)",
           "로보스타": "산업용·이송로봇 대장(흑자 몇 안 되는 로봇주)"}
# ★ 11-25 대장 정정: "로보스타는 LG향 대장 아님 — 구광모 LG가 로봇에 워낙 많이 투자해 안 걸치는 종목이 없을 정도라
#   LG향은 따로 표시 안 함(그냥 둠)". 로보스타는 산업용 대장으로만.
# 대장은 아니지만 어디향인지 꼬리표(카드·툴팁에만, 칸 크기는 그대로) — 대장 11-25
TAGS = {"삼현": "테슬라향(옵티머스)", "한국피아이엠": "테슬라향(옵티머스)", "한라캐스트": "테슬라향(옵티머스)"}

_quote_cache = {"t": 0, "data": {}}
_build_cache = {"t": 0, "data": None}


def _num(v):
    try:
        return float(str(v).replace(",", ""))
    except (TypeError, ValueError):
        return None


def load_groups(api_factory=None, now: float = None) -> dict:
    """{그룹명: [(code, name), ...]} — 저장본이 30분 안 됐으면 그대로, 아니면 한투에서 다시(실패하면 저장본)."""
    now = now or time.time()
    saved = {}
    try:
        with open(GROUP_CACHE, encoding="utf-8") as f:
            saved = json.load(f)
        if now - saved.get("t", 0) < GROUP_TTL and saved.get("groups"):
            return {k: [tuple(x) for x in v] for k, v in saved["groups"].items()}
    except (OSError, ValueError):
        pass
    try:
        import sector_watch
        if api_factory is None:
            from kis_api import KisAPI
            api_factory = KisAPI
        failed = []
        groups = sector_watch.load_groups(api_factory(), sector_watch.hts_id(), failed)
        for g in failed:                    # ★ 12-14 못 읽은 그룹은 직전 저장본 종목으로(통째로 사라지지 않게)
            if (saved.get("groups") or {}).get(g):
                groups[g] = [tuple(x) for x in saved["groups"][g]]
                print(f"⚠️ [섹터맵] 관심그룹 '{g}' 종목을 못 읽어 직전 저장본 사용")
        if groups:
            tmp = GROUP_CACHE + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"t": now, "groups": groups}, f, ensure_ascii=False)
            os.replace(tmp, GROUP_CACHE)
            return groups
    except Exception as e:
        print(f"⚠️ [섹터맵] 관심그룹 읽기 실패 — 저장본 사용: {e}")
    return {k: [tuple(x) for x in v] for k, v in (saved.get("groups") or {}).items()}


def parse_quote(d: dict) -> dict:
    """네이버 다종목 시세 한 줄 → {name, price, chg, cap(원), value(원), session} (값 없으면 None).
    ★ 11-25 대장 "맵이 이상하게" — 08:00~08:50 프리장엔 정규장 값이 0(등락 0·거래대금 없음)이라 칸이 전부 같은 크기·회색이 됨
      → 정규장 시작 전(PREOPEN)이고 NXT 프리장이 열려 있으면 NXT 프리장 가격·등락·거래대금으로."""
    o = d.get("overMarketPriceInfo") or {}
    if d.get("marketStatus") == "PREOPEN" and o.get("tradingSessionType") == "PRE_MARKET" and o.get("overPrice"):
        return {"name": d.get("stockName", ""), "price": _num(o.get("overPrice")), "chg": _num(o.get("fluctuationsRatio")),
                "cap": _num(d.get("marketValueFullRaw")), "value": _num(o.get("accumulatedTradingValueRaw")), "session": "PRE"}
    return {"name": d.get("stockName", ""), "price": _num(d.get("closePriceRaw") or d.get("closePrice")),
            "chg": _num(d.get("fluctuationsRatioRaw") or d.get("fluctuationsRatio")),
            "cap": _num(d.get("marketValueFullRaw")),
            "value": _num(d.get("accumulatedTradingValueRaw")),   # 원 단위(648억 = 64,849,000,000)
            "session": d.get("marketStatus", "")}


def quotes(codes: list, get=None, now: float = None) -> dict:
    """{code: parse_quote(...)} — 30초 캐시. get(url)→json 주입 가능(테스트)."""
    now = now or time.time()
    if get is None and now - _quote_cache["t"] < QUOTE_TTL and all(c in _quote_cache["data"] for c in codes):
        return _quote_cache["data"]
    get = get or (lambda url: requests.get(url, headers=UA, timeout=8).json())
    out = {}
    for i in range(0, len(codes), CHUNK):
        try:
            for d in get(NAVER + ",".join(codes[i:i + CHUNK])).get("datas", []) or []:
                code = d.get("itemCode")
                if code:
                    out[code] = parse_quote(d)
        except Exception as e:
            print(f"⚠️ [섹터맵] 네이버 시세 실패({i}~): {e}")
    _quote_cache.update(t=now, data=out)
    return out


def index_snapshot(get=None) -> list:
    get = get or (lambda url: requests.get(url, headers=UA, timeout=5).json())
    out = []
    for idx, nm in (("KOSPI", "코스피"), ("KOSDAQ", "코스닥"), ("KPI200", "코스피200")):
        try:
            b = get(INDEX.format(idx))
            out.append({"name": nm, "price": _num(b.get("closePrice")), "chg": _num(b.get("fluctuationsRatio")),
                        "status": b.get("marketStatus", "")})
        except Exception:
            pass
    return out


def summarize(groups: dict, q: dict) -> dict:
    """그룹·종목 → 화면용. 분야(sectors)와 분야 아닌 관심그룹(watch)을 나눔."""
    def members(stocks):
        mem = []
        for code, name in stocks:
            x = q.get(code)
            if not x or x.get("chg") is None or not x.get("price"):
                continue
            nm = name or x["name"]
            mem.append({"code": code, "name": nm, "chg": round(x["chg"], 2), "price": x.get("price"), "leader": LEADERS.get(nm, ""), "tag": TAGS.get(nm, ""),
                        "cap": x.get("cap") or 0, "value": x.get("value") or 0})
        mem.sort(key=lambda m: -m["cap"])
        return mem

    sectors, watch = [], []
    for g, stocks in groups.items():
        mem = members(stocks)
        if not mem:
            continue
        cap = sum(m["cap"] for m in mem)
        row = {"group": g, "n": len(mem), "cap": cap, "value": sum(m["value"] for m in mem),
               "chg_w": round(sum(m["chg"] * m["cap"] for m in mem) / cap, 2) if cap else None,
               "chg": round(sum(m["chg"] for m in mem) / len(mem), 2),
               "up": sum(m["chg"] > 0 for m in mem), "down": sum(m["chg"] < 0 for m in mem),
               "flat": sum(m["chg"] == 0 for m in mem), "members": mem}
        (watch if g.strip().lower() in NOT_SECTOR else sectors).append(row)
    sectors.sort(key=lambda s: -(s["chg_w"] if s["chg_w"] is not None else s["chg"]))
    uniq = {m["code"]: m["chg"] for s in sectors for m in s["members"]}
    n = len(uniq) or 1
    return {"sectors": sectors, "watch": watch,
            "breadth": {"n": len(uniq), "up": round(sum(c > 0 for c in uniq.values()) / n * 100),
                        "flat": round(sum(c == 0 for c in uniq.values()) / n * 100),
                        "down": round(sum(c < 0 for c in uniq.values()) / n * 100)}}


_wx_cache = {"day": None, "data": None}
PICK_MAX = 3


def weather_picks(day: str = None) -> dict:
    """키키 날씨(봇에 건 오늘 태세·대장 해제 여부) + 아침 분야 날씨 상위(점수 ≥1, 최대 3개) — 하루 한 번 계산.
    ★ 11-24 대장: '날씨 해제 때 진입 가는 관심종목 분야 표시(3개 이내)'. 분야 날씨는 아직 봇 매수에 연결 안 됨(관찰용)."""
    day = day or datetime.date.today().isoformat()
    if _wx_cache["day"] == day and _wx_cache["data"] is not None:
        return _wx_cache["data"]
    out = {"stock": "", "override": False, "picks": []}
    try:
        import sector_weather
        out["picks"] = [{"group": g, "score": sc, "state": st, "leader": ld or ""}
                        for g, sc, st, _it, ld in sector_weather.weather(day) if sc >= 1][:PICK_MAX]
    except Exception as e:
        print(f"⚠️ [섹터맵] 분야 날씨 실패: {e}")
    try:
        from common_utils import read_state
        st = read_state(os.path.join(_BASE, "sbot_state.json"), default={}) or {}
        w = st.get("weather") or {}
        if w.get("date") == day:
            out["stock"], out["override"] = w.get("label", ""), bool(w.get("override"))
    except Exception:
        pass
    _wx_cache.update(day=day, data=out)
    return out


def with_s7(groups: dict) -> dict:
    """S7 8종목을 한 분야로, 다른 분야(분야 아닌 new·SUB 등 관심그룹은 그대로)에선 뺌."""
    out = {S7_NAME: list(S7_CODES.items())}
    for g, stocks in groups.items():
        keep = stocks if g.strip().lower() in NOT_SECTOR else [(c, n) for c, n in stocks if c not in S7_CODES]
        if keep:
            out[g] = keep
    return out


LINA_WATCH = os.path.join(_BASE, "lina_bot", "manual_watch_state.json")
# ★ 11-26 검증(backtest/refuge_validate.py): AI 급락·시장 급락 둘 다 강했던 방어 3종 — 전광판에서 'AI 빠질 때 방패가 버티나' 실시간으로
SHIELD = {"033780": "KT&G", "032640": "LG유플러스", "030200": "KT"}
AI_GROUPS = ["반도체_HBM패키징", "반도체_기판PCB", "반도체_전공정장비", "반도체_소재부품", "반도체_후공정테스트", "반도체_MLCC",
             "반도체_유리기판", "S7 대형주", "전력_변압기", "전력_전선케이블", "신재생_ESS", "통신",
             "로봇_휴머노이드", "로봇_피지컬AI자동화"]


def my_holdings() -> dict:
    """★ 11-26 대장 '지도에 내 종목' — {code: {"name", "where": [계좌/봇], "avg": 평단(리나 등록만)}}.
    리나 등록(K=키움·D=데이봇 계좌·S=스윙 계좌) + sbot 장부(peak_tracker) + daybot 보유. 읽기만."""
    out = {}

    def add(code, where, name="", avg=None):
        o = out.setdefault(code, {"name": name, "where": [], "avg": None})
        if where not in o["where"]:
            o["where"].append(where)
        o["name"] = o["name"] or name
        if avg and not o["avg"]:
            o["avg"] = float(avg)
    try:
        with open(LINA_WATCH, encoding="utf-8") as f:
            for k, v in (json.load(f) or {}).items():
                code = k.split("@")[0]
                acct = {"kiwoom": "K", "daybot": "D", "swing": "S"}.get(v.get("account") or "kiwoom", "K")
                add(code, acct, v.get("name") or "", v.get("entry_price"))
    except (OSError, ValueError):
        pass
    for fn, tag, key in (("sbot_state.json", "sbot", "peak_tracker"), ("daybot_state.json", "daybot", "positions")):
        try:
            with open(os.path.join(_BASE, fn), encoding="utf-8") as f:
                for code in ((json.load(f) or {}).get(key) or {}):
                    add(code, tag)
        except (OSError, ValueError):
            pass
    return out


def build(force: bool = False) -> dict:
    now = time.time()
    if not force and _build_cache["data"] and now - _build_cache["t"] < QUOTE_TTL:
        return _build_cache["data"]
    groups = with_s7(load_groups())
    mine = my_holdings()
    codes = sorted({c for v in groups.values() for c, _ in v} | set(mine) | set(SHIELD))
    q = quotes(codes)
    data = summarize(groups, q)
    on_map = {m["code"] for s_ in data["sectors"] + data["watch"] for m in s_["members"]}
    data["mine"] = {c: {**v, "name": v["name"] or (q.get(c) or {}).get("name", c), "chg": (q.get(c) or {}).get("chg"),
                        "price": (q.get(c) or {}).get("price"), "on_map": c in on_map} for c, v in mine.items()}
    # ★ 11-26 대장이 '방패_' 관심그룹 4개를 만듦 → 방패 줄은 그 그룹들(분야 평균, 시총 가중). 없으면 검증된 3종목
    shg = [x for x in data["sectors"] if x["group"].startswith("방패_") and x.get("chg_w") is not None]
    sh = ([{"code": "", "name": x["group"].replace("방패_", ""), "chg": x["chg_w"]} for x in shg] if shg else
          [{"code": c, "name": n, "chg": (q.get(c) or {}).get("chg")} for c, n in SHIELD.items()])
    ai = [x["chg_w"] for x in data["sectors"] if x["group"] in AI_GROUPS and x.get("chg_w") is not None]
    data["shield"] = {"items": sh, "avg": round(sum(x["chg"] for x in sh if x["chg"] is not None) / max(1, sum(x["chg"] is not None for x in sh)), 2),
                      "ai": round(sum(ai) / len(ai), 2) if ai else None}
    data["ai_groups"] = AI_GROUPS
    data["pre"] = sum(1 for x in _quote_cache["data"].values() if x.get("session") == "PRE")   # 프리장 시세로 그린 종목 수
    data["index"] = index_snapshot()
    data["weather"] = weather_picks()
    try:
        import us_pairs
        data["us"] = us_pairs.signals()          # ★ 11-25 미국 짝꿍 밤 등락(10분 캐시)
    except Exception as e:
        print(f"⚠️ [섹터맵] 미국 짝꿍 실패: {e}")
        data["us"] = {"date": "", "groups": {}}
    data["at"] = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    _build_cache.update(t=now, data=data)
    return data


if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv(os.path.join(_BASE, ".env"))
    d = build(force=True)
    print(d["at"], d["index"], d["breadth"])
    for s in d["sectors"]:
        print(f"{s['group']:16s} 가중 {s['chg_w']:+6.2f}% 평균 {s['chg']:+6.2f}% ↑{s['up']} ↓{s['down']} "
              f"시총 {s['cap'] / 1e12:5.1f}조 · 1위 {s['members'][0]['name']} {s['members'][0]['chg']:+.1f}%")
    print("관심(분야 아님):", [(w["group"], w["n"], w["chg_w"]) for w in d["watch"]])
