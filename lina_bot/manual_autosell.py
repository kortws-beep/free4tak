"""
manual_autosell.py — 리나등록 종목 자동 익절 (2026-10-14 대장 지정)
================================================================
[이 파일이 하는 일 — 비개발자용 설명]

대장: "매수와 손절은 내가 하지만, 등록으로 걸어둔 건 리나가 직접 매도." (한선엔지니어링을
일찍 팔았는데 상한가, 삼미금속도 일찍 매도 — 규칙대로 리나가 팔게 하자.) 키움 계좌(수동매매)
에서 키움 API로 주문. 봇들(한투 계좌)과는 계좌가 달라 봇 물량은 건드릴 일이 없음.

매도 규칙(대장 지정, 데이터 쌓이면 조정):
  1. 등록가 대비 +3% 찍으면 추적 시작(그 전엔 아무것도 안 함 — 손절은 대장이 직접)
  2. 추적 중 고점 대비 -4% 밀리면 1차 트레일링 → 남은 수량 전부 매도
     (장중 출렁임이 커서 넉넉하게. 고점이 +3~4%대면 본전 근처에서 나갈 수 있음)
  3. 등록가 대비 +5% 찍으면 30% 익절
  4. 30% 익절 뒤엔 고점 대비 -3% 밀리면 최종 익절 → 나머지 전부 매도
모드(환경변수 LINA_AUTOSELL):
  paper(기본) — 실제 주문 없이 "지금이면 이렇게 팔았을 거야"만 알림(연습). 상태는 판 것처럼 진행
  live        — 키움 시장가 매도(정규장 09:00~15:20만, 등록 수량과 키움 매도가능수량 중 작은 값).
                ★ 10-16: 키움 계좌에 대장 장기 보유 종목이 많아(SK증권 1,132주 등) 수량 없이 등록하면 '매도가능
                수량 전부'가 팔릴 위험 → live에선 수량을 넣고 등록한 종목만 매도(없으면 경고만)
  off         — 매도 신호 알림만(예전 방식)
★ 10-20 대장: '단타' 등록(`단타 종목명 10주` — 한투 데이봇 계좌만) — 하락장 쉬는 날 대장이 고른 1종목을 짧게:
  daybot 매도 로직 그대로 +2% 찍으면 30% 익절 → 나머지는 트레일링(고점 -1.5%, 고점 +4.5% 넘으면 -2%), 최소 +1%는 지킴.
  손절은 대장 직접(다른 리나 등록과 같음).
"""
import datetime
import time
import os


class KisBroker:
    """★ 10-16 대장 — daybot 계좌(한투)에서 대장이 직접 산 종목도 리나 규칙으로 익절('등록 … 데이봇').
    daybot이 산 종목은 daybot 규칙, 대장이 산 건 리나 규칙(손절 없음)의 이중 구조. KisAPI()는 기본이
    daybot 계좌(KIS_CANO)."""
    label = "한투(데이봇 계좌)"

    def __init__(self, api, label: str = None):
        self.api = api
        if label:                       # ★ 11-17 스윙(sbot) 계좌용 — 알림에 계좌 이름이 '데이봇'으로 잘못 찍히던 것
            self.label = label

    def holdings(self) -> dict:
        pos = self.api.get_current_positions(force=True) or {}
        return {c: {"qty": int(p.get("qty", 0) or 0), "avail": int(p.get("qty", 0) or 0)} for c, p in pos.items()}

    def sell_market(self, code: str, qty: int, credit: int = None) -> tuple:   # 한투(데이봇 계좌)는 신용 구분 없음
        ok = self.api.sell(code, int(qty), price=0)
        if ok:                                            # ★ 12-06 계좌 체결 장부 — 리나 매도 표시(주체 판정용, core/account_ledger)
            try:
                import account_ledger as _al
                _al.log_order(_al.account_of_cano(getattr(self.api, "cano", "")), "lina", "sell", code, qty, "리나 자동 매도")
            except Exception:
                pass
        return bool(ok), ("접수" if ok else "주문 거부(한투)")

    def sell_pre(self, code: str, qty: int, credit: int = None, nx_price: float = 0) -> tuple:
        """★ 12-22 프리장 익절 — 한투 sell()이 08:00~08:50엔 NXT 지정가(NXT 현재가 -2호가)로 알아서 냄
        (11-04 08:25 HMM 1주 실거래 체결 확인). 그래서 정규장 매도와 같은 길."""
        ok, msg = self.sell_market(code, qty, credit)
        return ok, (msg + " · NXT 지정가") if ok else msg

def brokers(kiwoom=None, daybot_api=None, swing_api=None) -> dict:
    """★ 12-07 아라 리나 리뷰 2 — 계좌별 매도 창구 한 곳(core/trade_accounts.py 목록 그대로). 대시보드 /lina에
    스윙 계좌가 빠져 [전량 매도]가 에러 났음. API를 넘기면 그걸 씀(리나 루프는 재사용 객체를 넘김)."""
    import trade_accounts as T
    if kiwoom is None:
        from kiwoom_api import KiwoomAPI
        kiwoom = KiwoomAPI()
    return {"kiwoom": kiwoom,
            "daybot": KisBroker(daybot_api or T.kis_for("daybot"), "한투(데이봇 계좌)"),
            "swing": KisBroker(swing_api or T.kis_for("swing"), "한투(스윙 계좌)")}


START_PCT = 3.0
TRAIL1_PCT = 4.0
TP1_PCT = 5.0
TP1_RATIO = 0.30
TRAIL2_PCT = 3.0
SELL_START, SELL_END = "0900", "1520"
SCALP_TP = 2.0                       # 단타: 이만큼 오르면 30% 익절 + 트레일링 시작
SCALP_TIGHT, SCALP_WIDE, SCALP_WIDEN_AT, SCALP_FLOOR = 1.5, 2.0, 4.5, 1.0     # daybot과 같은 트레일링 폭·최소 수익


def is_scalp(w: dict) -> bool:
    return w.get("mode") == "scalp"


def scalp_line(entry: float, peak: float) -> float:
    """단타 트레일링 매도선 — 고점 -1.5%(고점 +4.5% 넘으면 -2%), 그래도 평단 +1% 아래로는 안 내려감."""
    trail = SCALP_WIDE if (peak / entry - 1) * 100 > SCALP_WIDEN_AT else SCALP_TIGHT
    return max(peak * (1 - trail / 100), entry * (1 + SCALP_FLOOR / 100))


def trail_desc(w: dict) -> str:
    """30% 익절 뒤 나머지를 어떻게 지켜보는지(알림 문구용)."""
    if is_scalp(w):
        return f"고점 -{SCALP_TIGHT:g}% 트레일링(최소 +{SCALP_FLOOR:g}%)"
    return f"고점 -{TRAIL2_PCT:.0f}%"


def mode() -> str:
    m = os.getenv("LINA_AUTOSELL", "paper").strip().lower()
    return m if m in ("paper", "live", "off") else "paper"


def part_qty(qty) -> int:
    """30% 익절 수량 — 최소 1주, 최소 1주는 남김. 수량을 모르거나 1주면 0(팔지 않고 단계만 넘김)."""
    if not qty or qty < 2:
        return 0
    return min(qty - 1, max(1, int(qty * TP1_RATIO)))


def step(w: dict, price: float):
    """가격 한 번 반영 → 할 일 {"type": start|partial|final, "reason"} 또는 None. w의 고점·단계를 갱신
    (실제 수량 차감·단계 2/3 전환은 매도가 된 뒤 apply()에서)."""
    entry = w.get("entry_price") or 0
    stage = w.get("stage", 1 if w.get("peak_price") else 0)
    if entry <= 0 or price <= 0 or stage >= 3:
        return None
    rate = (price / entry - 1) * 100
    if is_scalp(w):
        return _step_scalp(w, price, entry, rate)
    if w.get("peak_price") is None:
        if rate >= START_PCT and stage >= 2:
            # ★ 12-22 프리장에서 30%를 이미 익절한 종목 — 정규장 +3%부터 나머지를 고점 -3%로 추적(30% 또 팔지 않음)
            w["peak_price"] = price
            return {"type": "start", "reason": f"+{rate:.2f}% 도달 — 추적 시작(30%는 프리장에서 이미 익절)"}
        if rate >= START_PCT:
            w["peak_price"], w["stage"] = price, 1
            # ★ 12-09 GST: 등록 직후 첫 가격이 이미 +5.1%(51,800)였는데 '추적 시작'만 하고 돌아가 30% 익절을 놓침
            #   (다음 분엔 +5% 아래) → 처음 볼 때 이미 +5% 넘었으면 바로 30% 익절
            if rate >= TP1_PCT:
                return {"type": "partial", "reason": f"1차익절30%({rate:+.2f}%, 추적 시작과 동시)"}
            return {"type": "start", "reason": f"+{rate:.2f}% 도달 — 추적 시작"}
        return None
    w.setdefault("stage", stage)
    if price > w["peak_price"]:
        w["peak_price"] = price
    peak = w["peak_price"]
    if w["stage"] == 1:
        if rate >= TP1_PCT:
            return {"type": "partial", "reason": f"1차익절30%({rate:+.2f}%)"}
        if price <= peak * (1 - TRAIL1_PCT / 100):
            return {"type": "final", "reason": f"1차트레일링(고점 {peak:,.0f} -{TRAIL1_PCT:.0f}%, {rate:+.2f}%)"}
    elif w["stage"] == 2:
        if price <= peak * (1 - TRAIL2_PCT / 100):
            return {"type": "final", "reason": f"최종익절(고점 {peak:,.0f} -{TRAIL2_PCT:.0f}%, {rate:+.2f}%)"}
    return None


def _step_scalp(w: dict, price: float, entry: float, rate: float):
    if w.get("peak_price") is None:
        if rate < SCALP_TP:
            return None
        w["peak_price"], w["stage"] = price, 1
    w["peak_price"] = max(w["peak_price"], price)
    peak = w["peak_price"]
    line = scalp_line(entry, peak)
    if price <= line:
        return {"type": "final", "reason": f"단타 트레일링(고점 {peak:,.0f} → {line:,.0f}, {rate:+.2f}%)"}
    if w.get("stage", 1) == 1:      # 30% 익절 아직(주문 실패 땐 다음 루프에 다시)
        return {"type": "partial", "reason": f"단타 +{SCALP_TP:g}% 30% 익절({rate:+.2f}%)"}
    return None


REGIME_RESUME = float(os.getenv("DAYBOT_PAUSE_BELOW", "35") or 35)


def regime_turn_msg(watches: dict, date: str, breadth: float, prices: dict, resume: float = REGIME_RESUME):
    """★ 10-20 대장: 단타는 봇이 쉬는 동안만 빌려 쓰는 돈 — 국면이 다시 resume% 이상이면 봇에게 시드를 돌려줘야
    하니 애프터장이나 다음 날 09:10 전에 정리. 대장이 직접 판단·처리 → 알림만(주문 없음). 정리할 게 없으면 None."""
    if breadth is None or breadth < resume:
        return None
    rows = []
    for key, w in watches.items():
        if not is_scalp(w) or w.get("stage", 0) >= 3:
            continue
        code = w.get("code") or key.split("@")[0]
        px, entry = prices.get(code), w.get("entry_price") or 0
        rate = f" ({(px / entry - 1) * 100:+.1f}%)" if px and entry else ""
        rows.append(f"   ⚡ {w.get('name', code)}({code}) {w.get('qty') or '?'}주{rate}")
    if not rows:
        return None
    return (f"🔄 **국면 전환 {breadth:.0f}%** ({date[5:]} 종가, 기준 {resume:g}%) — 다음 거래일부터 봇 신규매수 재개\n"
            f"단타 종목 정리해서 봇에게 시드 돌려줘야 해(애프터장 또는 다음 날 09:10 전):\n" + "\n".join(rows)
            + "\n   (알림만 — 주문은 안 나가. 다 팔면 `해제 종목명 D`)")


NUL_CUT = "1510"
          # ★ 11-20 널뛰기장 등록 종목 정리 시각(다음 거래일부터)
STOP_ALERT_PCT = -15.0   # ★ 11-27 대장 손절선 기본값(평단 대비) — 새 등록 종목에 알림선으로 자동 설정
# ★ 12-17 대장 "단타 성향 종목은 체크 — 체크돼 있으면 리나가 미련 없이 손절(이무기 생산 줄이기)" → -8%, 바로 실제 매도
#   리나 등록 화면(대시보드 /lina)의 ⚡단타 체크 = w["danta_cut"]. 정규장에서만, 선 아래 1분 이어지면 전량 매도(순간 꼬리 털림 방지).
DANTA_CUT_PCT = 8.0
DANTA_CONFIRM_MIN = 2      # ★ 12-17 대장 "-8%에 2분 — 만약을 위한 구제책"(처음 1분 → 2분)
STOP_ALERT_ON = False   # ★ 12-17 대장 "이제는 손절선 알림은 없애야 해 — 알림 폭탄 올 거니까"(키움 보유 전부 자동 등록, 깊은 종목 10개 포함) · 다시 켜려면 True
DEEP_STOP_PCT = -10.0    # ★ 12-02 이미 손절선 아래에서 등록하면(깊은 이무기) 지금가 -10%에 알림선 — 등록하자마자 울리던 것(일진전기)


def stop_line(entry_price: float, cur_price: float = None) -> tuple:
    """새 등록 손절선 → (가격, 깊은 등록 여부). 지금가가 이미 평단 -15% 아래면 '지금가 -10%'(더 무너질 때만 알림)."""
    base = round(entry_price * (1 + STOP_ALERT_PCT / 100))
    if cur_price and cur_price > 0 and cur_price <= base:
        return round(cur_price * (1 + DEEP_STOP_PCT / 100)), True
    return base, False


def nul_cut() -> str:
    try:
        import market_hours
        return market_hours.shifted(NUL_CUT)
    except Exception:
        return NUL_CUT


def in_session(hhmm: str) -> bool:
    # ★ 11-19 수능일(10:00~16:30)처럼 개장·마감이 밀리는 날은 그만큼 밀어서(core/market_hours.py)
    try:
        import market_hours
        return market_hours.shifted(SELL_START) <= hhmm < market_hours.shifted(SELL_END)
    except Exception:
        return SELL_START <= hhmm < SELL_END


def handle(code: str, w: dict, price: float, hhmm: str, md: str, kiwoom=None) -> dict:
    """한 종목 처리 → {"msgs": [...], "deregister": bool, "changed": bool, "sell_price": float|None}.
    kiwoom: holdings()/sell_market() 가진 객체(live 모드만)."""
    out = {"msgs": [], "deregister": False, "changed": False, "sell_price": None}
    # ★ 10-16 대장: 프리장에서 산 종목은 정규장 기준으로 -3~-5%로 시작할 수 있음 — 프리장(NXT) 가격으로
    #   +3% 추적을 시작해 고점을 잡아두면 정규장 시작하자마자 '고점 -4%'로 시가에 전량 팔릴 위험.
    #   추적·판단 모두 정규장(09:00~15:20) 가격으로만.
    if not in_session(hhmm):
        return out
    if any(k in w for k in PRE_KEYS):          # ★ 12-22 프리장은 프리장끼리 — 09:00 정규장은 새로 시작
        for k in PRE_KEYS:
            w.pop(k, None)
        out["changed"] = True
    name = w.get("name", code)
    # ★ 11-27 대장 "티엘비 -15%에 판다 했는데 근처까지 갔다 다시 올라옴 — 이무기 생산 안 하려면 알림 필요":
    #   손절선(stop_alert, 원)을 처음 닿거나 깨면 하루 한 번 알림만(자동 매도 X, 판단은 대장)
    sa = w.get("stop_alert")
    today = datetime.date.today().isoformat()
    if STOP_ALERT_ON and sa and price <= sa and w.get("stop_alert_day") != today:
        w["stop_alert_day"] = today
        out["changed"] = True
        ep = w.get("entry_price")
        out["msgs"].append(f"⚠️ [리나등록] {name}({code}) **손절선 {sa:,.0f}원 도달** — 지금 {price:,.0f}원"
                           + (f"(평단 대비 {(price / ep - 1) * 100:+.1f}%)" if ep else "")
                           + " · 자동 매도 아님, 판단은 대장 🐍🚧")
    before = (w.get("peak_price"), w.get("stage"))
    act = step(w, price)
    if before[0] is None and w.get("peak_price") is not None:
        w["track_since"] = _now_str()            # ★ 12-23 이 뒤 매수 체결이 있으면 새 포지션(팔기 전 체결 확인)
    # ★ 12-02 버그: 위 손절선 알림의 changed=True를 여기서 덮어써 stop_alert_day가 저장 안 됨 → 손절선 근처에서 매분 알림 반복
    #   (일진전기 11:4x 10번 넘게) → 덮어쓰지 말고 합침
    out["changed"] = out["changed"] or before != (w.get("peak_price"), w.get("stage"))
    # ★ 11-20 대장 '널뛰기장' 규칙 — `널`로 등록한 종목은 산 날 다음 거래일부터 15:10(장시간 밀리는 날은 그만큼)에
    #   손익 상관없이 남은 물량 전부 정리(오버나잇 금지). 일반 규칙(+3% 추적·고점-4%)은 반등일 +3~4%에선 안 팔려서
    #   이 시각 정리가 있어야 규칙이 완성됨(대장 "꼭 넣어야 이걸 만드는 이유에 부합").
    from_step = bool(act)
    if w.get("nul") and (w.get("registered_at") or "")[:10] < datetime.date.today().isoformat() and hhmm >= nul_cut():
        from_step = False
        act = {"type": "final", "reason": "🎢 널뛰기장 15:10 정리(오버나잇 금지)"}
    # ★ 12-17 ⚡단타 체크 종목 — 평단 -8%(물타면 새 평단 기준) 아래가 1분 이어지면 전량 손절(신용은 신용 매도)
    if not act and w.get("danta_cut"):
        ep = float(w.get("entry_price") or 0)
        line = ep * (1 - DANTA_CUT_PCT / 100) if ep else 0
        now = datetime.datetime.now()
        if line and price <= line:
            seen = w.get("cut_seen") or ""
            if seen[:10] == now.date().isoformat() and \
                    (now - datetime.datetime.fromisoformat(seen)).total_seconds() >= DANTA_CONFIRM_MIN * 60:
                act = {"type": "final", "reason": f"⚡ 단타 -{DANTA_CUT_PCT:g}% 손절(평단 {ep:,.0f} → 선 {line:,.0f})"}
                from_step = False
            elif seen[:10] != now.date().isoformat():
                w["cut_seen"] = now.isoformat(timespec="seconds")
                out["changed"] = True
        elif w.get("cut_seen"):
            w.pop("cut_seen", None)          # 선 위로 돌아오면 1분 확인 처음부터
            out["changed"] = True
    if not act:
        return out
    if act["type"] == "start":
        out["msgs"].append(f"📈 [리나등록] {name}({code}) {act['reason']}(고점 {price:,.0f}원) — "
                           + (f"남은 물량은 {trail_desc(w)} 밀리면 매도" if w.get("stage", 1) >= 2 else
                              f"+{TP1_PCT:.0f}%에 30% 익절, 그 전엔 고점 -{TRAIL1_PCT:.0f}% 밀리면 전량 매도"))
        return out
    remain = w.get("qty")
    qty = part_qty(remain) if act["type"] == "partial" else remain
    if act["type"] == "partial" and not qty:
        w["stage"] = 2
        out["changed"] = True
        out["msgs"].append(f"🎯 [리나등록] {name}({code}) {act['reason']} — 수량 {remain or '모름'}이라 "
                           f"30%는 건너뛰고 {trail_desc(w)} 최종 익절로 전환")
        return out
    if md == "off":
        _advance(w, act, qty)
        out["changed"] = True
        out["msgs"].append(f"🔔 [리나등록] {name}({code}) 매도 신호 — {act['reason']} @{price:,.0f}원"
                           + (f" · {qty}주" if qty else "") + " — 키움에서 매도해줘")
        return out
    if md == "paper":
        _advance(w, act, qty)
        out["changed"] = True
        out["msgs"].append(f"🧪 [연습] {name}({code}) {act['reason']} @{price:,.0f}원 — "
                           f"실제였으면 {qty or '전량'}{'주' if qty else ''} 매도했을 거야(주문 안 나감)")
        return out
    # live
    label = getattr(kiwoom, "label", "키움")
    if kiwoom is None:
        out["msgs"].append(f"⚠️ [리나등록] {name}({code}) {act['reason']} — 계좌 연결 없음, 주문 못 냄")
        return out
    if not w.get("qty0") and not w.get("qty"):
        if not w.get("warned_no_qty"):
            w["warned_no_qty"] = True
            out["changed"] = True
            out["msgs"].append(f"⚠️ [리나등록] {name}({code}) {act['reason']} — 등록 수량이 없어 실제 매도 안 함"
                               f"(계좌의 다른 보유분까지 팔 수 있어서). 직접 판단하거나 `등록 {name} 평단가 N주`로 다시 등록")
        return out
    held = (kiwoom.holdings() or {}).get(code, {})
    if from_step and (w.get("peak_price") is not None or w.get("stage")):
        rebuy = new_buys_since(kiwoom, code, w)
        if rebuy:
            out["changed"] = True
            out["msgs"].append(reset_for_rebuy(w, rebuy, held, act["reason"], code))
            return out
    avail = int(held.get("avail", 0) or 0)
    want = qty
    qty = min(qty, avail) if qty else 0
    if qty <= 0:
        if not w.get("warned_no_qty"):
            w["warned_no_qty"] = True
            out["changed"] = True
            out["msgs"].append(f"⚠️ [리나등록] {name}({code}) {act['reason']} — {label} 매도가능수량 0, 주문 안 냄"
                               f"(이미 팔았으면 `해제 {name}`)")
        return out
    ok, msg = kiwoom.sell_market(code, qty, credit=held.get("credit"))   # ★ 11-12 융자분은 신용 매도(kt10007)
    if not ok:
        out["msgs"].append(f"🚨 [리나등록] {name}({code}) 매도 주문 실패({qty}주) — {msg} · 다음 루프에 다시 시도")
        return out
    out["changed"] = True
    out["sell_price"] = price
    if act["type"] == "final" and want and qty < want:
        # ★ 12-07 아라 리나 리뷰 4: 다른 주문에 물량이 묶여 매도가능수량이 모자라면 일부만 팔리는데, 예전엔 그래도
        #   '최종 매도'라 등록을 풀어 남은 주식이 방치됨 → 남은 수량만큼 등록 유지, 다음 루프에 나머지 다시 시도
        w["qty"] = want - qty
        out["msgs"].append(f"💰 [리나등록] {name}({code}) {act['reason']} — {label} 시장가 {qty}주 매도 주문 "
                           f"@{price:,.0f}원 부근 · 매도가능수량이 모자라 남은 {w['qty']}주는 등록 유지, 다음에 다시 매도")
        return out
    _advance(w, act, qty)
    if act["type"] == "final" or (w.get("qty") is not None and w["qty"] <= 0):
        out["deregister"] = True
    out["msgs"].append(f"💰 [리나등록] {name}({code}) {act['reason']} — {label} 시장가 {qty}주 매도 주문 @{price:,.0f}원 부근"
                       + ("" if out["deregister"] else f" · 남은 {w.get('qty')}주 {trail_desc(w)} 추적"))
    return out


def _advance(w: dict, act: dict, qty):
    if act["type"] == "partial":
        w["stage"] = 2
        if w.get("qty") and qty:
            w["qty"] = w["qty"] - qty
    else:
        w["stage"] = 3
        if w.get("qty") is not None:
            w["qty"] = 0


# ============================================================
# ★ 12-22 대장 "서연이화 12%대에서 반 팔았는데 리나는 프리장이라 안 봄 → 익절은 적용하자"
#   프리장(NXT 08:00~08:50)은 프리장끼리 따로 추적 — NXT 가격으로 pre_peak/pre_stage. 정규장 고점(peak_price)은 안 건드림
#   (10-16 대장: 프리장 고점으로 정규장 시가에 털리는 위험 → 그래서 따로). 규칙은 일반 규칙과 같은 숫자
#   (+3% 추적·+5% 30%·고점 -4%/-3%) + **평단 +1% 이상일 때만 판다(익절만, 손절 X)**. ⚡단타 -8%·널뛰기 정리는 프리장에 안 함.
#   NXT 없는 종목(NX 가격 0)은 건너뜀. 09:00 정규장에 들어오면 pre_* 지우고 새로(위 handle()).
#   키움은 프리장 NXT 주문을 아직 실거래로 확인 못 해서 LINA_PRE_KIWOOM=live 전엔 알림만(대장이 직접 매도).
# ============================================================
PRE_START, PRE_END = "0800", "0850"     # NXT 프리장(08:50~09:00은 주문 안 받음)
PRE_MIN_PROFIT = 1.0                    # 평단 대비 이만큼(%) 이상일 때만 프리장 매도
PRE_KEYS = ("pre_peak", "pre_stage", "pre_day", "pre_since")
PRE_FILL_WAIT = 3.0                     # 프리장 지정가 낸 뒤 체결 확인까지 기다림(초) — 12-23 1주 시험은 같은 초에 체결


def _digits(t) -> str:
    """'08:07:19'·'080719' → '080719'(★ 아라 #23③ 체결 시각 칸 콜론 유무 상관없이 숫자만 비교)."""
    return "".join(ch for ch in str(t or "") if ch.isdigit())[:6]


def in_pre(hhmm: str) -> bool:
    return PRE_START <= hhmm < PRE_END


def pre_kiwoom_live() -> bool:
    return os.getenv("LINA_PRE_KIWOOM", "alert").strip().lower() == "live"


def step_pre(w: dict, price: float, today: str = None):
    """프리장 가격 한 번 반영 → {"type": start|partial|final, "reason"} 또는 None. pre_peak/pre_stage만 갱신."""
    today = today or datetime.date.today().isoformat()
    if w.get("pre_day") != today:                     # 어제 프리장 값이 남아 있으면 새로
        for k in PRE_KEYS:
            w.pop(k, None)
        w["pre_day"] = today
    entry = float(w.get("entry_price") or 0)
    if entry <= 0 or price <= 0 or w.get("stage", 0) >= 3 or w.get("pre_stage", 0) >= 3:
        return None
    rate = (price / entry - 1) * 100
    done30 = w.get("stage", 0) >= 2 or w.get("pre_stage", 0) >= 2      # 30%는 정규장이든 프리장이든 한 번만
    if w.get("pre_peak") is None:
        if rate < START_PCT:
            return None
        w["pre_peak"], w["pre_stage"] = price, (2 if done30 else 1)
        if not done30 and rate >= TP1_PCT:
            return {"type": "partial", "reason": f"프리장 1차익절30%({rate:+.2f}%, 추적 시작과 동시)"}
        return {"type": "start", "reason": f"프리장 +{rate:.2f}% 도달 — NXT 가격으로 추적 시작"}
    w["pre_peak"] = max(w["pre_peak"], price)
    peak = w["pre_peak"]
    trail = TRAIL2_PCT if done30 else TRAIL1_PCT
    if not done30 and rate >= TP1_PCT:
        return {"type": "partial", "reason": f"프리장 1차익절30%({rate:+.2f}%)"}
    if price <= peak * (1 - trail / 100):
        if rate < PRE_MIN_PROFIT:                    # 익절만 — 평단 +1% 밑이면 안 팔고 정규장에 맡김
            return None
        return {"type": "final", "reason": f"프리장 {'최종익절' if done30 else '1차트레일링'}"
                                           f"(NXT 고점 {peak:,.0f} -{trail:.0f}%, {rate:+.2f}%)"}
    return None


def handle_pre(code: str, w: dict, price: float, hhmm: str, md: str, broker=None) -> dict:
    """프리장 한 종목 처리(handle()과 같은 결과 모양). price = NXT 가격(0이면 NXT 없는 종목 — 건너뜀)."""
    out = {"msgs": [], "deregister": False, "changed": False, "sell_price": None}
    if not in_pre(hhmm) or price <= 0:
        return out
    before = tuple(w.get(k) for k in PRE_KEYS)
    had_peak = w.get("pre_peak") is not None
    act = step_pre(w, price)
    if not had_peak and w.get("pre_peak") is not None:
        w["pre_since"] = _now_str()
    out["changed"] = before != tuple(w.get(k) for k in PRE_KEYS)
    if not act:
        return out
    name = w.get("name", code)
    if act["type"] == "start":
        out["msgs"].append(f"🌅 [리나등록] {name}({code}) {act['reason']}(NXT {price:,.0f}원) — "
                           f"평단 +{PRE_MIN_PROFIT:g}% 넘을 때만 익절(손절 X), 09:00부터는 정규장 가격으로 새로")
        return out
    remain = w.get("qty")
    qty = part_qty(remain) if act["type"] == "partial" else remain
    if act["type"] == "partial" and not qty:
        w["pre_stage"] = 2
        out["changed"] = True
        out["msgs"].append(f"🎯 [리나등록] {name}({code}) {act['reason']} — 수량 {remain or '모름'}이라 30%는 건너뜀")
        return out
    acct = w.get("account") or "kiwoom"
    alert_only = md == "off" or (md == "live" and acct == "kiwoom" and not pre_kiwoom_live())
    if alert_only or md == "paper":
        w["pre_stage"] = 2 if act["type"] == "partial" else 3     # 같은 신호 반복 알림 안 함(실제 단계·수량은 안 바꿈)
        out["changed"] = True
        if md == "paper":
            out["msgs"].append(f"🧪 [연습] {name}({code}) {act['reason']} @NXT {price:,.0f}원 — "
                               f"실제였으면 {qty or '전량'}{'주' if qty else ''} NXT 지정가 매도(주문 안 나감)")
        else:
            out["msgs"].append(f"🔔 [리나등록] {name}({code}) **프리장 익절 신호** — {act['reason']} @NXT {price:,.0f}원"
                               + (f" · {qty}주" if qty else "") + " — 키움 프리장은 아직 알림만이라 직접 매도해줘"
                               " (안 팔면 09:00부터 정규장 규칙으로 계속 추적)")
        return out
    # live
    label = getattr(broker, "label", "키움")
    if broker is None or not hasattr(broker, "sell_pre"):
        out["msgs"].append(f"⚠️ [리나등록] {name}({code}) {act['reason']} — 프리장 매도 창구 없음, 주문 못 냄")
        return out
    if not qty:
        return out                                   # 등록 수량 없음 — 정규장 쪽에서 한 번 알림(warned_no_qty)
    held = (broker.holdings() or {}).get(code, {})
    rebuy = new_buys_since(broker, code, w, key="pre_since")
    if rebuy:
        for k in PRE_KEYS:
            w.pop(k, None)
        out["changed"] = True
        out["msgs"].append(reset_for_rebuy(w, rebuy, held, act["reason"], code))
        return out
    want, qty = qty, min(qty, int(held.get("avail", 0) or 0))
    if qty <= 0:
        w["pre_stage"] = 3                           # 매도가능 0(이미 주문 걸림 등) — 이번 프리장은 그만
        out["changed"] = True
        out["msgs"].append(f"⚠️ [리나등록] {name}({code}) {act['reason']} — {label} 매도가능수량 0, 프리장 주문 안 냄")
        return out
    t0 = datetime.datetime.now().strftime("%H%M%S")
    ok, msg = broker.sell_pre(code, qty, credit=held.get("credit"), nx_price=price)
    # ★ 12-23 아라 교차 검토 #23①②: 프리장은 지정가라 접수≠체결 — 예전엔 접수만 되면 등록 해제·수량 차감(안 잡히면 감시 끊김),
    #   신용+현금 섞이면 한쪽만 실패해도 '실패'로 봄 → 체결 내역을 바로 확인해 실제 팔린 만큼만 반영(키움: fills_today)
    filled = qty if ok else 0
    if callable(getattr(broker, "fills_today", None)):
        time.sleep(PRE_FILL_WAIT)
        rows = broker.fills_today(code)
        if rows is not None:
            filled = min(qty, sum(int(r.get("qty") or 0) for r in rows
                                  if r.get("side") == "sell" and _digits(r.get("tm")) >= t0))
    if filled <= 0:
        if not ok:
            out["msgs"].append(f"🚨 [리나등록] {name}({code}) 프리장 매도 주문 실패({qty}주) — {msg} · 다음 루프에 다시 시도")
            return out
        w["pre_stage"] = 2 if act["type"] == "partial" else 3       # 걸어 둔 주문이 있으니 이번 프리장엔 다시 안 냄
        out["changed"] = True
        out["msgs"].append(f"⏳ [리나등록] {name}({code}) {act['reason']} — 프리장 {qty}주 지정가 접수됐지만 아직 안 잡힘"
                           f"(호가 얇음) · 등록 그대로, 3분 잔고 확인·09:00 정규장 규칙으로 이어감 · {msg}")
        return out
    out["changed"] = True
    out["sell_price"] = price
    if act["type"] == "partial":
        w["pre_stage"] = 2
        _advance(w, act, filled)                     # 정규장 쪽도 30% 끝(stage 2)·실제 팔린 만큼 차감
    else:
        w["pre_stage"] = 3
        if (want and filled < want) or filled < qty:
            w["qty"] = (want or qty) - filled        # 일부만 잡힘 — 남은 수량 등록 유지
        else:
            _advance(w, act, filled)
            out["deregister"] = True
    qty = filled
    out["msgs"].append(f"💰 [리나등록] {name}({code}) {act['reason']} — {label} 프리장 {qty}주 매도 주문"
                       f"(NXT 지정가, {price:,.0f}원 부근) · {msg}"
                       + ("" if out["deregister"] else f" · 남은 {w.get('qty')}주는 09:00부터 정규장 규칙으로"))
    return out


def sync_to_holdings(w: dict, held_qty: int, held_avg: float):
    """★ 12-22 3분 잔고 확인 때 등록 수량·평단을 잔고에 맞춤 → 알림 한 줄(바뀐 게 없으면 None).
    ★ 12-23 서연이화 사고: 아침에 30% 익절(2단계·고점 11,360)한 뒤 대장이 더 사서 평단이 10,638→11,183으로 올랐는데
      옛 고점·단계가 그대로 남아 '고점 -3%' 11,010에 300주를 평단 아래(-1.8%)로 '최종익절' → 더 사서 평단이 바뀌면
      새 포지션으로 보고 추적을 처음부터(새 평단 +3%부터). 대장이 일부만 판 경우(수량 줄어듦)는 추적 그대로.
      (실제로는 대장이 09:04 전량 정리 → 다시 300주 — 수량이 늘면 평단이 그대로여도 새로)"""
    wq = int(w.get("qty") or 0)
    if not (held_qty > 0 and wq and held_qty != wq):
        return None
    msg = f"🔄 {w.get('name', '')}({w.get('code', '')}) 등록 수량 {wq}주 → {held_qty}주(잔고에 맞춤)"
    ep = float(w.get("entry_price") or 0)
    # ★ 12-23 대장 체결 내역: 09:04 남은 105주를 대장이 다 팔고(리나 45주 + 대장 105주 = 전량 정리) 09:04~09:16 300주 새로 삼 —
    #   3분 확인 사이에 '0주'를 못 봐서 같은 포지션으로 이어 붙였음. 평단이 비슷하게 다시 사도 마찬가지라 → 수량이 늘면 무조건 새로.
    if held_qty > wq:
        if held_avg > 0 and (not ep or abs(held_avg / ep - 1) > 0.002):
            msg += f" · 평단 {ep:,.0f} → {held_avg:,.0f}(더 사서)"
            w["entry_price"] = held_avg
        if w.get("peak_price") is not None or w.get("stage"):
            msg += " · 추적 새로(새 평단 +3%부터)"
        w["peak_price"], w["stage"], w["last_alert_peak"] = None, 0, 0
        w.pop("cut_seen", None)
        w.pop("track_since", None)
        for k in PRE_KEYS:
            w.pop(k, None)
    w["qty"] = held_qty
    return msg


def _now_str() -> str:
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def new_buys_since(broker, code: str, w: dict, key: str = "track_since") -> list:
    """★ 12-23 대장 "체결 확인을 한 번 거치면" — 팔기 직전, 추적을 시작한 뒤(같은 날) 이 종목 매수 체결이 있었나.
    있으면 그 매수 목록(→ 새 포지션이니 옛 트레일링으로 팔면 안 됨). 체결 조회가 없는 창구(한투)·조회 실패면 [] (원래대로 매도).
    추적 시각이 없거나 어제 이전이면(예전 등록) 오늘 매수 전부를 봄 — 오늘 더 샀으면 새로 보는 쪽이 안전."""
    f = getattr(broker, "fills_today", None)
    if not callable(f):
        return []
    rows = f(code)
    if not rows:
        return []
    since = w.get(key) or ""
    today = datetime.date.today().isoformat()
    cut = _digits(since[11:19]) if since[:10] == today else "000000"
    return [r for r in rows if r.get("side") == "buy" and _digits(r.get("tm")) > cut]


def reset_for_rebuy(w: dict, buys: list, held: dict, reason: str, code: str = "") -> str:
    """새 매수가 섞였으면 옛 고점·단계를 지우고 잔고 수량·평단으로 새로 시작 → 알림 한 줄."""
    old_ep = float(w.get("entry_price") or 0)
    hq = int(held.get("qty") or 0)
    avg = float(held.get("avg") or 0)
    if hq > 0:
        w["qty"] = hq
    if avg > 0:
        w["entry_price"] = avg
    w["peak_price"], w["stage"], w["last_alert_peak"] = None, 0, 0
    w.pop("cut_seen", None)
    w.pop("track_since", None)
    bs = " · ".join(f"{b['tm'][:5]} {b['qty']}주" for b in buys[:4]) + (" 외" if len(buys) > 4 else "")
    return (f"🛑 [리나등록] {w.get('name', '')}({code or w.get('code', '')}) 매도 안 함 — '{reason}' 신호였지만 추적 시작 뒤 "
            f"매수 체결({bs})이 있어 새 포지션으로 봄 · 평단 {old_ep:,.0f} → {float(w.get('entry_price') or 0):,.0f}, "
            f"수량 {w.get('qty')}주 · 새 평단 +{START_PCT:g}%부터 다시 추적")
