"""
kiki_system.py — 키키(SP) 시스템·봇 상태 감시 (2026-12-06, 대장 역할 분담)
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
대장(12-06): "키키(SP)는 서버 시스템 등에 올라 있는 것들과 각 봇들의 제어권·상태 감시, 리나 본체(AP)는 데이터 수집·분석·
종목 등록 추적·매수/매도, 산야는 리나의 리포트 전달" → 리나에 있던 봇·시스템 감시를 키키로 옮김.
  ① 봇 로그 에러 감시 → 자동 재시작(토큰·인증 오류 / 호출 한도 초과가 2분 이어지면) — sbot·daybot·섹터모니터
  ② 합산 손실 한도 감시 → 넘으면 전봇 매수 중단(core/unified_risk)
  ③ 한투 서버 연결 감시 → 5분 넘게 안 되면 알림·돌아오면 복구 알림(core/kis_health)
  ④ 16:00 봇 성적표(intelligence/evening_report — 봇 성적·손실 한도·시드 계단·계좌 장부)
  ⑤ 장중 미국(23시간 거래)·아시아 흐름 기록 + '장중 날씨 하향' 관찰 알림(intelligence/us_intraday_watch — 12-06, 관찰 모드)
키키 on_ready에서 start(bot, channel_id, send_long)로 한 번 띄움.
"""
import asyncio
import datetime
import os
import subprocess

_BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_ctx = {"bot": None, "ch": 0, "send": None, "started": False}

WATCHDOG_BOTS = {"sbot": "logs/sbot.log", "daybot": "logs/daybot.log", "sector": "logs/sector_monitor.log"}
TOKEN_ERROR_PATTERNS = ["인증에 실패했습니다", "Token이 유효하지 않습니다", "토큰 발급 오류", "토큰 발급 실패"]
RATE_LIMIT_ERROR_PATTERNS = ["이전 캐시 유지"]
STREAK = 2
RESTART_COOLDOWN_SECONDS = 300
EVENING_REPORT_HHMM = "1600"


def _now():
    return datetime.datetime.now()


_TD = {"date": "", "open": True}


def is_trading_day(now: datetime.datetime = None) -> bool:
    """주말 아님 + 한투 개장 여부(하루 한 번, 못 물어보면 평일은 개장으로 — 한투가 끊겨도 감시는 돌아야 함)."""
    now = now or _now()
    if now.weekday() >= 5:
        return False
    d = now.strftime("%Y-%m-%d")
    if _TD["date"] != d:
        try:
            from kis_api import KisAPI
            o = KisAPI.for_quotes().is_market_open()
            if o is not None:
                _TD.update(date=d, open=bool(o))
        except Exception:
            pass
    return _TD["open"] if _TD["date"] == d else True


async def _send(text: str):
    ch = _ctx["bot"].get_channel(_ctx["ch"]) if _ctx["bot"] else None
    if ch is None:
        try:
            ch = await _ctx["bot"].fetch_channel(_ctx["ch"])
        except Exception as e:
            print(f"⚠️ [키키 시스템] 채널 못 찾음: {e}")
            return
    await _ctx["send"](ch, text)


async def _every_minute(fn, name: str):
    """매 분 0~2초에 fn() — 하나가 실패해도 계속."""
    while True:
        await asyncio.sleep(60 - _now().second + 1)
        try:
            await fn()
        except Exception as e:
            print(f"⚠️ [키키 시스템] {name} 오류: {e}")


# ── ① 봇 로그 에러 감시 → 자동 재시작 ─────────────────────────
class LogWatch:
    def __init__(self, bots: dict = None, base: str = _BASE):
        self.bots = bots or WATCHDOG_BOTS
        self.base = base
        self.offset = {}
        self.tok = {b: 0 for b in self.bots}
        self.rate = {b: 0 for b in self.bots}
        self.last_restart = {b: None for b in self.bots}

    def read_new(self, bot: str) -> str:
        path = os.path.join(self.base, self.bots[bot])
        try:
            with open(path, "rb") as f:
                f.seek(0, os.SEEK_END)
                size = f.tell()
                off = self.offset.get(bot, size)
                if off > size:
                    off = 0
                f.seek(off)
                data = f.read()
                self.offset[bot] = size
                return data.decode("utf-8", errors="ignore")
        except OSError:
            return ""

    def judge(self, bot: str, text: str, now: datetime.datetime) -> str:
        """→ 재시작 사유('' = 괜찮음)."""
        lr = self.last_restart[bot]
        if lr and (now - lr).total_seconds() < RESTART_COOLDOWN_SECONDS:
            return ""
        self.tok[bot] = self.tok[bot] + 1 if any(p in text for p in TOKEN_ERROR_PATTERNS) else 0
        self.rate[bot] = self.rate[bot] + 1 if any(p in text for p in RATE_LIMIT_ERROR_PATTERNS) else 0
        if self.tok[bot] >= STREAK:
            return "토큰/인증 오류 지속"
        if self.rate[bot] >= STREAK:
            return "API 호출빈도 초과(잔고조회 실패→캐시) 지속"
        return ""

    def restarted(self, bot: str, now: datetime.datetime):
        self.tok[bot] = self.rate[bot] = 0
        self.last_restart[bot] = now


_LOGW = LogWatch()


async def log_watch_once():
    now = _now()
    for bot in _LOGW.bots:
        text = await asyncio.to_thread(_LOGW.read_new, bot)
        reason = _LOGW.judge(bot, text, now)
        if not reason:
            continue
        # ★ 12-06 아라 검토(2-1): 한투 서버 자체가 안 되면 재시작해도 소용없고 재시작만 반복 → 서버 되는지 먼저 확인
        import kis_health
        if not await asyncio.to_thread(kis_health.can_connect, kis_health.HOST, kis_health.PORT):
            print(f"⏸️ [키키 감시] {bot} {reason} — 한투 서버 연결 안 됨, 재시작 대신 기다림(연결 감시가 따로 알림)")
            _LOGW.restarted(bot, now)                       # 5분 쿨다운 동안 다시 안 봄
            continue
        # 대장이 일부러 멈춘 봇은 안 건드림(서비스 꺼져 있으면 재시작 안 함)
        st = await asyncio.to_thread(subprocess.run, ["systemctl", "is-active", f"yeongam9-{bot}"],
                                     capture_output=True, text=True, timeout=10)
        if st.stdout.strip() != "active":
            _LOGW.restarted(bot, now)
            continue
        await _send(f"🚨 **[키키 감시] {bot} {reason}** — yeongam9-{bot} 재시작할게")
        ret = await asyncio.to_thread(subprocess.run, ["sudo", "-n", "systemctl", "restart", f"yeongam9-{bot}"],
                                      capture_output=True, text=True, timeout=30)
        await _send(f"✅ {bot} 재시작 완료" if ret.returncode == 0 else f"❌ {bot} 재시작 실패: {(ret.stderr or '')[:200]}")
        _LOGW.restarted(bot, now)


# ── ② 합산 손실 한도 ───────────────────────────────────────
_RISK = {"init": False}


async def risk_once():
    import unified_risk
    if not _RISK["init"]:
        _RISK["init"] = True
        lim = await asyncio.to_thread(unified_risk.ensure_limit)
        print(f"🛡️ [키키 감시] 합산 손실 한도 {lim:,}원 — 넘으면 전봇 매수 중단")
    await asyncio.to_thread(unified_risk.check_risk)


# ── ③ 한투 서버 연결 ───────────────────────────────────────
_KIS = {"w": None}


async def kis_once():
    now = _now()
    if not ("0750" <= now.strftime("%H%M") <= "2010") or now.weekday() >= 5:
        return
    import kis_health
    if _KIS["w"] is None:
        _KIS["w"] = kis_health.Watch()
    msg = await asyncio.to_thread(_KIS["w"].check, now)
    if msg:
        await _send(msg)


# ── ④ 16:00 봇 성적표 ──────────────────────────────────────
_EVE = {"date": ""}


async def evening_once():
    now = _now()
    d = now.strftime("%Y-%m-%d")
    if now.strftime("%H%M") != EVENING_REPORT_HHMM or _EVE["date"] == d or not is_trading_day(now):
        return
    _EVE["date"] = d
    import evening_report
    text = await asyncio.to_thread(evening_report.build)
    await _send(text)


# ── ⑤ 장중 미국·아시아 흐름(관찰 모드) ─────────────────────────
_USW = {"w": None, "ex": None}


async def us_watch_once():
    now = _now()
    if not ("0900" <= now.strftime("%H%M") <= "1520") or not is_trading_day(now):
        return
    import us_intraday_watch
    if _USW["w"] is None:
        _USW["w"] = us_intraday_watch.Watch()
    if _USW["ex"] is None:              # ★ 12-07 늘 같은 스레드 하나에서 — 야후 캐시 DB 연결이 스레드마다 새로 쌓이지 않게
        import concurrent.futures
        _USW["ex"] = concurrent.futures.ThreadPoolExecutor(max_workers=1, thread_name_prefix="us_watch")
    msgs = await asyncio.get_running_loop().run_in_executor(_USW["ex"], _USW["w"].tick, now)
    for m in msgs:
        await _send(m)


# ── ⑥ 08:48 세이브 마감 리포트 챙기기 ─────────────────────────
#   ★ 12-10 대장 "08:50쯤 최종 판정 전에 메시지 하나 — 잊어먹고 있다가 오늘도 마감 리포트 늦게 저장했어"
#   → 거래일 08:48, 어젯밤 미국 장 마감 리포트(~/다운로드 'YYYYMMDD마감.odt')가 아직 없으면 한 번 알림(있으면 조용히)
SAVE_REMIND_HHMM = "0848"
_SRM = {"date": ""}


def save_remind_text(now: datetime.datetime, pdf_dir: str = None, db: str = None):
    """마감 리포트가 없으면 알림 문구, 있으면 None.
    ★ 12-31 대장 "우리장은 쉬지만 미장은 해": 연휴 뒤엔 우리 장이 쉰 사이 미국 장(us_sessions)마다 빠진 마감을 짚음 —
      1-4 아침이면 12/30·12/31(1/1은 미국도 휴장이라 '휴장이면 무시'). 평소엔 어젯밤 하나(예전과 같음)."""
    import saveticker_files as S
    have = {d for d, _p in (S.close_files(pdf_dir) if pdf_dir else S.close_files())}
    miss = [d for d in S.us_sessions(now.date(), db) if d not in have]
    if not miss:
        return None
    names = " · ".join(f"`{d.strftime('%Y%m%d')}마감.odt`" for d in miss)
    days = "·".join(f"{d.month}/{d.day}" for d in miss)
    return (f"📝 대장, **세이브 마감 리포트(미국 {days} 장)**가 아직 없어요 — 08:55 최종 날씨 판정 전에 "
            f"~/다운로드에 {names}로 저장해 주세요(미국 휴장이었던 날은 무시)")


async def save_remind_once():
    now = _now()
    d = now.strftime("%Y-%m-%d")
    if now.strftime("%H%M") != SAVE_REMIND_HHMM or _SRM["date"] == d or not is_trading_day(now):
        return
    _SRM["date"] = d
    msg = await asyncio.to_thread(save_remind_text, now)
    if msg:
        await _send(msg)


def start(bot, channel_id: int, send_long_fn):
    """키키 on_ready에서 한 번(재접속 때 또 불려도 한 번만)."""
    if _ctx["started"]:
        return
    _ctx.update(bot=bot, ch=channel_id, send=send_long_fn, started=True)
    for fn, name in ((log_watch_once, "봇 로그 감시"), (risk_once, "합산 손실 한도"),
                     (kis_once, "한투 연결"), (evening_once, "봇 성적표"),
                     (us_watch_once, "장중 미국 감시"), (save_remind_once, "세이브 마감 리포트 챙기기")):
        asyncio.ensure_future(_every_minute(fn, name))
    print("🦊 [키키 시스템] 봇 로그 감시·합산 손실 한도·한투 연결·16:00 봇 성적표·장중 미국 감시·08:48 세이브 마감 리포트 챙기기 시작")
