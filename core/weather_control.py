"""
weather_control.py — 자금시장 날씨판 → 봇 실제 제어 (2026-11-17, 대장 "키키가 실질적인 관리를 해야 해")
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
키키가 매일 아침(07:10) 날씨판(intelligence/weather_board.py)을 계산하면, 여기서 봇마다 '오늘 날씨'를 상태 파일에 적고 행동을 정한다.
대장 지정:
  🔴 쉼   → 봇 신규매수 정지(일시중단 — 보유 종목 매도·손절 감시는 계속). 다음 날 쉼이 아니면 자동 해제.
  🟠 방어 → 거기에 맞는 행동: daybot = 일반 매수 멈추고 음봉·이벤트 엔진만 / sbot = 하락장처럼 1슬롯만 /
            cbot = 비트코인이 오르는 중일 때만 신규매수(극단공포 예외와 같은 방식)
  🟡 보통·🟢 공격 → 봇 자유(기존 규칙 그대로 — 국면 1슬롯·장중 하락 감지 등 원래 안전장치는 계속 일함)
주식 봇(sbot·daybot)은 '주식 태세'(1층 글로벌+2층 한국), cbot은 '코인 태세'(1층+2층 코인)를 따른다.
안전 원칙:
  · 대장이 직접 건 일시중단(!정지 등)이나 손실한도 멈춤은 절대 안 건드림 — 날씨판이 건 멈춤(pause_reason='weather_rest')만 풀고 건다.
  · 날씨 기록은 그날 날짜가 붙어 있어 하루만 유효(키키가 못 돌면 다음 날 자동으로 '날씨 없음' = 봇 자유).
  · 대장이 `!날씨해제` 하면 그날은 보통으로 바꾸고 날씨판 멈춤을 풂. `!날씨해제 주식`(sbot·daybot만) / `!날씨해제 코인`(cbot만) — 11-25.
    ★ 12-03 대장: 그냥 `!날씨해제` = 주식만(코인은 대장이 실제 거래 안 해 판단 못 함), 셋 다는 `!날씨해제 전체`
"""
import datetime
import os

_BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# ★ 12-06 cbot 접음 — 날씨판 태세를 적용할 봇에서 뺌(코인 태세는 날씨판 정보로만 남음)
STATE_FILES = {"sbot": "sbot_state.json", "daybot": "daybot_state.json"}
BOT_LAYER = {"sbot": "stock_total", "daybot": "stock_total"}
PAUSE_REASON = "weather_rest"
ACTION_TEXT = {
    "쉼": "신규매수 정지(매도·손절 감시는 계속)",
    "방어": {"sbot": "하락장처럼 1슬롯만", "daybot": "스윙 금액 절반 — 하락장 아니면 반작용 슬롯만(12-08)"},
    "보통": "자유(기존 규칙)", "공격": "자유(기존 규칙)",
}


def _word(state_label: str) -> str:
    """'🔴 쉼' → '쉼'."""
    for w in ("쉼", "방어", "보통", "공격"):
        if w in (state_label or ""):
            return w
    return ""


def today_weather(state: dict, today: str = None) -> str:
    """봇이 자기 상태 dict로 '오늘 날씨'(쉼·방어·보통·공격, 없으면 '')를 읽음 — 날짜가 오늘인 것만."""
    w = (state or {}).get("weather") or {}
    today = today or datetime.date.today().isoformat()
    return w.get("state", "") if w.get("date") == today else ""


def action_for(bot: str, word: str) -> str:
    a = ACTION_TEXT.get(word, "")
    return a.get(bot, "") if isinstance(a, dict) else a


STOCK_BOTS, COIN_BOTS = ("sbot", "daybot"), ()   # ★ 12-06 cbot 접음
RELEASE_WORDS = {"주식": STOCK_BOTS, "전체": STOCK_BOTS}   # ★ 12-09 '코인' 걷어냄(전체 = 주식, 예전 습관 대비)


def apply(board: dict, override: str = None, bots=None) -> list:
    """날씨판 → 각 봇 상태 파일. → [(봇, 날씨, 한 행동 문구)]. override='보통'이면 대장 해제.
    ★ 11-25 대장 "코인과 주식의 날씨해제를 따로": bots로 대상 봇만(None이면 전부)."""
    from common_utils import read_state, update_state
    day = board.get("date") or datetime.date.today().isoformat()
    out = []
    before = None              # ★ 12-14 해제 기록의 '원래 태세' = 봇 상태 파일에 있던 그날 태세(AI가 조인 값까지 — 다시 계산한 규칙 값 아님)
    for bot, fname in STATE_FILES.items():
        if bots and bot not in bots:
            continue
        path = os.path.join(_BASE, fname)
        st = read_state(path, default={}) or {}
        layer = BOT_LAYER[bot]
        score, label = board.get(layer, (0, ""))[:2] if board.get(layer) else (0, "")
        word = override or _word(label)
        if not word:
            continue
        prev = st.get("weather") or {}
        if before is None and prev.get("date") == day and prev.get("label"):
            before = [prev.get("score"), prev.get("label")]
        if not override and prev.get("date") == day and prev.get("override"):
            # ★ 11-25 재부팅·키키 재시작 때 07:10 계산이 다시 돌면서 대장이 오늘 푼 해제(override)를 덮어써 봇이 다시 쉼에 걸렸음
            #   → 같은 날 대장 해제는 유지(내일 07:10에 새로 판단)
            out.append((bot, prev.get("state", "보통"), "오늘 대장 해제 유지(다시 계산해도 안 덮어씀)"))
            continue
        kw = {"weather": {"date": day, "state": word, "score": score, "label": label, "override": bool(override)}}
        if override:                      # ★ 12-08 대장 — 해제 시각(daybot 해제 뒤 1시간 스윙 매수 창)
            kw["weather"]["override_at"] = datetime.datetime.now().strftime("%H%M")
            # ★ 12-15 해제 전 원래 태세(나눠 사기 판단용) — 두 번 해제해도 처음 태세 유지
            same = prev.get("date") == day
            kw["weather"]["orig_state"] = (prev.get("orig_state") if prev.get("override") else prev.get("state", "")) if same else ""
            # ★ 12-19 안건 17: 장중 판정이 대장 해제를 뚫고 내린 뒤 대장이 다시 해제하면 → 그날은 장중 판정이 더 안 내림
            if same and (prev.get("intraday") or prev.get("no_intraday")):
                kw["weather"]["no_intraday"] = True
        did = action_for(bot, word)
        manual_pause = st.get("paused") and st.get("pause_reason") != PAUSE_REASON
        if word == "쉼":
            if manual_pause:
                did = "이미 대장/안전장치가 멈춰 둠 — 그대로"
            elif not st.get("paused"):
                kw.update(paused=True, pause_reason=PAUSE_REASON)
        elif st.get("paused") and st.get("pause_reason") == PAUSE_REASON:
            kw.update(paused=False, pause_reason="")
            did = f"날씨판 정지 해제 → {did}"
        ok = update_state(path, **kw)
        out.append((bot, word, did if ok is not False else "⚠️ 상태 파일 저장 실패"))
    if override and out:
        log_override(day, override, [b for b, *_ in out], before or board.get("stock_total"))
    return out


# ★ 12-15 대장·아라 — '해제 뒤 몰빵' 방지(나눠 사기): 아침 태세가 방어·쉼이던 날 대장이 !날씨해제로 풀면
#   (12-14 09:46 해제 → 10:06 고점 부근에서 슬롯을 한꺼번에 채움 → 10:50 지수 고점 대비 -1.3~-1.8%)
#   ① 자동 신규 매수 한 건 뒤 PACE_GAP_MIN분 쉬고 ② PACE_HALF_UNTIL 전엔 남은 슬롯의 절반(최소 1)까지만.
#   아침부터 보통·공격인 날, 대장 명령 매수, 추가(2차) 매수는 그대로. 12-19·20 평가에서 효과 검증.
PACE_GAP_MIN, PACE_HALF_UNTIL = 30, "1150"
PACE_KEY = "pace_buys"


def paced_day(state: dict, today: str = None) -> bool:
    w = (state or {}).get("weather") or {}
    today = today or datetime.date.today().isoformat()
    return bool(w.get("date") == today and w.get("override") and w.get("orig_state") in ("방어", "쉼"))


def _pace_times(state: dict, today: str) -> list:
    w = (state or {}).get("weather") or {}
    p = (state or {}).get(PACE_KEY) or {}
    at = w.get("override_at") or "0000"
    return sorted(t for t in (p.get("times") or []) if p.get("date") == today and t >= at)


def pace_check(state: dict, now_hhmm: str, free_slots: int, today: str = None) -> tuple:
    """→ (살 수 있나, 못 사면 이유). free_slots = 지금 비어 있는 슬롯 수(해제 뒤 이미 산 것 빼고 남은 자리)."""
    today = today or datetime.date.today().isoformat()
    if not paced_day(state, today):
        return True, ""
    times = _pace_times(state, today)
    now_hhmm = now_hhmm[:4]
    if times:
        last = datetime.datetime.strptime(times[-1], "%H%M")
        nxt = (last + datetime.timedelta(minutes=PACE_GAP_MIN)).strftime("%H%M")
        if now_hhmm < nxt:
            return False, f"해제 뒤 나눠 사기 — {times[-1][:2]}:{times[-1][2:]} 매수, {nxt[:2]}:{nxt[2:]}부터 다음"
    if now_hhmm < PACE_HALF_UNTIL:
        cap = max(1, (max(0, free_slots) + len(times)) // 2)
        if len(times) >= cap:
            return False, f"해제 뒤 오전은 절반({cap}종목)까지 — 11:50 뒤 나머지"
    return True, ""


def pace_record(state_file: str, now_hhmm: str, today: str = None) -> None:
    """자동 신규 매수 한 건 기록(나눠 사기 날만 의미 있음 — 다른 날도 적어 두면 비교용)."""
    from common_utils import read_state, update_state
    today = today or datetime.date.today().isoformat()
    try:
        p = (read_state(state_file, default={}) or {}).get(PACE_KEY) or {}
        times = list(p.get("times") or []) if p.get("date") == today else []
        times.append(now_hhmm[:4])
        update_state(state_file, **{PACE_KEY: {"date": today, "times": times}})
    except Exception as e:
        print(f"⚠️ [나눠 사기] 매수 기록 실패(매수는 그대로): {e}")


MW_DB = os.path.join(_BASE, "intelligence", "money_weather.db")


def log_override(day: str, word: str, bots: list, stock_total=None, db: str = None) -> None:
    """★ 12-12 대장 해제 기록 — 해제한 날 vs 안 한 날 봇 성적을 비교하려는데(12-04 숙제) 해제가 상태 파일에 그날 것만 남아
    과거 기록이 없었음 → money_weather.db board_daily에 layer='override'로(시각·대상 봇·원래 태세). 실패해도 해제는 그대로."""
    try:
        import json
        import sqlite3
        c = sqlite3.connect(db or MW_DB, timeout=10)
        c.execute("CREATE TABLE IF NOT EXISTS board_daily (date TEXT, layer TEXT, score INTEGER, state TEXT, items TEXT, "
                  "created_at TEXT, PRIMARY KEY(date, layer))")
        now = datetime.datetime.now()
        info = {"at": now.strftime("%H:%M"), "bots": bots, "from": list(stock_total) if stock_total else None}
        c.execute("INSERT OR REPLACE INTO board_daily VALUES (?,?,?,?,?,?)",
                  (day, "override", 0, word, json.dumps(info, ensure_ascii=False), now.isoformat(timespec="seconds")))
        c.commit()
        c.close()
    except Exception as e:
        print(f"⚠️ [날씨해제] 기록 실패(해제는 적용됨): {e}")


def format_actions(rows: list) -> str:
    name = {"sbot": "스윙(sbot)", "daybot": "단타(daybot)"}
    return "🗼 **키키 관제** — 오늘 날씨대로 봇 태세 설정\n" + "\n".join(
        f"   {name.get(b, b)}: {w} → {d}" for b, w, d in rows)


# ★ 12-19 안건 17(대장 전체 OK) — 장중 날씨 판정 실전: us_intraday_watch가 걸리면 봇 태세를 '내리기만'
#   · 보통/공격 → 방어 → 쉼 (올리는 건 대장 !날씨해제뿐)
#   · 대장이 해제한 날도 뚫음 — 단 해제 뒤 INTRADAY_COOLDOWN_MIN분은 안 내림, 뚫은 뒤 대장이 다시 해제하면 그날은 끝(no_intraday)
#   · 쉼 = weather_rest 멈춤(매도·손절 감시는 계속) · 대장이 직접 건 멈춤은 안 건드림
INTRADAY_COOLDOWN_MIN = 30
_RANK = {"쉼": 0, "방어": 1, "보통": 2, "공격": 3}


def _min_since(hhmm: str, now: datetime.datetime) -> int:
    try:
        t = now.replace(hour=int(hhmm[:2]), minute=int(hhmm[2:4]), second=0, microsecond=0)
        return int((now - t).total_seconds() // 60)
    except (TypeError, ValueError):
        return 10 ** 6


def intraday_block(st: dict, level: str, now: datetime.datetime = None) -> str:
    """이 봇을 지금 level로 내리면 안 되는 이유(없으면 '') — 이미 같거나 낮음 / 대장 재해제 / 해제 쿨다운."""
    now = now or datetime.datetime.now()
    w = (st or {}).get("weather") or {}
    today = now.date().isoformat()
    cur = w.get("state", "") if w.get("date") == today else ""
    if _RANK.get(cur or "보통", 2) <= _RANK[level]:
        return f"이미 {cur or '보통'} — 같거나 더 낮음"
    if w.get("date") == today and w.get("no_intraday"):
        return "대장이 장중 판정 뒤 다시 해제 — 오늘은 더 안 내림"
    if w.get("date") == today and w.get("override"):
        m = _min_since(w.get("override_at", ""), now)
        if m < INTRADAY_COOLDOWN_MIN:
            return f"대장 해제 {m}분 전 — 쿨다운 {INTRADAY_COOLDOWN_MIN}분"
    return ""


def apply_intraday(level: str, why: str = "", now: datetime.datetime = None, bots=None) -> list:
    """장중 판정 실전 → [(봇, 이전, 이후, 한 일)]. 막히면 이후=이전·한 일=이유."""
    from common_utils import read_state, update_state
    now = now or datetime.datetime.now()
    today = now.date().isoformat()
    out = []
    for bot, fname in STATE_FILES.items():
        if bots and bot not in bots:
            continue
        path = os.path.join(_BASE, fname)
        st = read_state(path, default={}) or {}
        w = dict((st.get("weather") or {}) if (st.get("weather") or {}).get("date") == today else {"date": today})
        prev = w.get("state") or "보통"
        block = intraday_block(st, level, now)
        if block:
            out.append((bot, prev, prev, block))
            continue
        pierced = bool(w.get("override"))
        w.update(state=level, override=False,
                 intraday={"at": now.strftime("%H%M"), "level": level, "prev": prev + ("(대장 해제)" if pierced else ""), "why": why[:200]})
        kw = {"weather": w}
        did = action_for(bot, level)
        if level == "쉼":
            if st.get("paused") and st.get("pause_reason") != PAUSE_REASON:
                did = "이미 대장/안전장치가 멈춰 둠 — 그대로"
            elif not st.get("paused"):
                kw.update(paused=True, pause_reason=PAUSE_REASON)
        ok = update_state(path, **kw)
        out.append((bot, prev, level, (("대장 해제를 뚫고 " if pierced else "") + did) if ok is not False else "⚠️ 상태 파일 저장 실패"))
    return out
