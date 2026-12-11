"""
kiki.py — 영암9 AI 비서 디스코드 봇 (전면 재구성판 v2)
================================================================
[이 파일이 하는 일 — 비개발자용 설명]

키키는 디스코드에서 영암9 봇들(단타/스윙/종가/코인)을 제어·모니터링하는
AI 비서입니다. 명령어로 봇을 조종하고, 평일 자동 브리핑을 보내고,
사용자의 자연어 질문에 답합니다.

[지원 명령어]
  📈 단타봇:
    !상태          단타봇 현황 (활성 업종 포함)
    !점수기준 70   매수 기준 점수 변경
    !매도 005930   즉시 매도
    !매수 005930 10  수동 매수
    !분석 010820   AI 분석 결과 조회
    !정지 / !시작  중단/재개
    !관심 005930   관심종목 추가/제거
    !관심          관심종목 목록

  📊 스윙봇:
    !s상태 / !s매도 / !s정지 / !s시작 / !s관심

  🌆 종가봇:
    !e상태 / !e성과

  🪙 코인봇:
    !c상태 / !c매도 BTC / !c전체매도 / !c정지 / !c시작 / !c성과

  🌐 공통:
    !전체상태      모든 봇 현황
    !전체재시작    kiki 제외 전체 재시작
    !날씨          자금시장 날씨판(🟢공격·🟡보통·🟠방어·🔴쉼) — 매일 07:10 키키가 봇 태세 설정
    !날씨해제      오늘 하루 날씨판 제어 풀기(보통) — 날씨판이 건 정지만 해제(sbot·daybot)
    !손님ip        큰형님 공유 화면(:5100) 허용 IP 보기 · `!손님ip 추가 1.2.3.4 메모` · `!손님ip 빼기 1.2.3.4`
    !테마          당일 강세 업종/테마
    !뉴스          오늘 테마별 뉴스 감성 리포트
    !관심HTS       키움 HTS 관심그룹 즉시 동기화
    !h 종목명/코드   손절체크만 제외(홀드), sbot/sbo2 자동판별 (트레일링/목표는 그대로 작동), 재시작해도 유지
    !r 종목명/코드   홀드 해제 (정상 손절체크로 복귀)
    !브리핑        즉시 모닝 브리핑
    !저녁브리핑    즉시 저녁 브리핑
    !성과          오늘 손익 (단순)
    !도움말        명령어 목록

[자동 작업]
  🌅 평일 08:00 — 모닝 브리핑
  🔄 평일 09:00 / 11:00 / 14:00 — HTS 관심그룹 자동 동기화
  🌆 평일 20:00 — 저녁 브리핑
  📊 10초마다 — 손익 변동 감지

[적용된 v2 개선사항]
1. ★ common_utils 사용 — atomic 상태파일 쓰기 (JSON 깨짐 방지)
2. ★ ebot 연동 추가 — 종가봇 상태/성과 조회 명령어
3. ★ DB 조회에 WAL 호환 (멀티봇 동시 쓰기 안전)
4. ★ 환경변수 ANTHROPIC_MODEL 지원
5. ★ 디스코드 명령 결과 응답 강화 (cmd_result 폴링 안정화)
6. ★ kiki 자체도 디스코드 알림 재시도 적용 (notify_failed 백업)
7. ★ 코인봇 매도 — 동적 valid 코인 (FIXED_COINS 외 보유 코인도 매도 가능)

[변경 이력]
  2026-04-27 kiki.py 최초 정리
  2026-05-01 통합본 (cbot.py / nbot / sbot 멀티봇 구조)
  2026-05-04 !성과 단순화
  2026-05-08 v2 재구성 (atomic write + ebot 연동 + 동적 코인 매도)
"""
import sys as _sys
import os as _os
_BASE = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
for _d in ["core", "intelligence", "interface", "bots", ""]:
    _p = _os.path.join(_BASE, _d)
    if _p not in _sys.path:
        _sys.path.insert(0, _p)

import os
import time
import json
import sqlite3
import asyncio
import datetime
import urllib.parse
import xml.etree.ElementTree as ET
import re

import requests
import discord
from discord.ext import commands
from anthropic import Anthropic
from dotenv import load_dotenv

# common_utils — atomic 상태파일 쓰기, 시간 헬퍼
from performance import PerformanceAnalyzer, MultiPerformanceAnalyzer
from common_utils import (
    now_kst, now_hms, today_str,
    safe_int, safe_float,
    read_state as _read_state_atomic,
    write_state as _write_state_atomic,
    update_state as _update_state_atomic,
)

# ── 분리 모듈 import ─────────────────────────────────────
from kiki_data import (
    get_recent_performance, get_open_positions_from_db,
    get_coin_performance,
    get_today_realized_all,
    get_active_bots, _ro_connect,
)
from kiki_cmd import (
    cmd_status, cmd_score, cmd_sell, cmd_analyze,
    cmd_pause, cmd_performance, cmd_performance_detail,
    cmd_analyze_today, cmd_analyze_period,
    cmd_watchlist, cmd_watchlist_show,
    cmd_all_status,
    cmd_restart_all, cmd_restart,
    cmd_cbot_status, cmd_cbot_sell, cmd_cbot_sell_all, cmd_cbot_performance,
    cmd_hold,
    cmd_theme_status, cmd_watchlist_hts, cmd_help,
    cmd_total_performance,
    cmd_news,
    cmd_risk, cmd_risk_pause, cmd_risk_resume,
    cmd_sell_auto,
    _fetch_kiwoom_watchlist_ws, _sync_watchlist_to_state,
)
# ※ cmd_briefing, cmd_evening_briefing → kiki_briefing에서 import
from kiki_briefing import (
    _get_finnhub_events, _format_finnhub_events, _claude_call,
    _get_global_market, _format_global_market,
    _get_us_events, _get_foreign_flow_summary,
    _build_briefing_msg, _build_evening_briefing_msg,
    cmd_briefing, cmd_evening_briefing,
)
import kiki_briefing as _kb
import kiki_cmd as _kc
# ★ 2026-10-06: kiki_monitor.status_listener는 아래 이 파일의 같은 이름 함수가
#   덮어써서 실행된 적이 없음(헷갈리지 않게 import에서 제외).
from kiki_monitor import (
    init_monitor,
    proactive_danger_watcher,
    proactive_watch_monitor,
    proactive_insight_provider,
    proactive_daily_review,
)
# ★ 12-06 cbot 접음 — kiki_upbit_watch는 ~/k-bot/archive_retired_bots_20261206 으로 보관
# from kiki_upbit_watch import upbit_maintenance_watcher


load_dotenv()


# ============================================================
# 설정
# ============================================================
BOT_TOKEN  = os.getenv("DISCORD_BOT_TOKEN")
CHANNEL_ID = int(os.getenv("DISCORD_CHANNEL_ID", "0"))
LINA_COMMANDS = ("!섹터", "!주도주", "!단타", "!3개월수급", "!국면", "!성적표", "!투매", "!고무공")   # 리나 담당 — 키키는 무시
# ★ 2026-10-06: 명령 권한 — 기존엔 채널 ID만 확인해서 그 채널에 글을 쓸 수
#   있는 누구나 매도/정지/전체재시작/리스크중단을 실행할 수 있었음.
#   .env에 KIKI_ALLOWED_USER_IDS=디스코드유저ID(쉼표구분)를 넣으면 그 사람만
#   명령/자연어 제어 가능. 비어있으면 기존처럼 채널 전원 허용(+기동 시 경고).
ALLOWED_USER_IDS = {
    int(x) for x in os.getenv("KIKI_ALLOWED_USER_IDS", "").replace(" ", "").split(",")
    if x.isdigit()
}

# DB 파일
SBOT_HIST_DB   = "sbot_trade_history.db"
SBO2_HIST_DB   = os.path.join("lina_bot", "sbo2_trades.db")
CBOT_HIST_DB   = "cbot_trade_history.db"
DAYBOT_HIST_DB = "daybot_trade_history.db"
AI_CACHE_DB   = "ai_cache.db"

# 대화 히스토리
CHAT_HISTORY_FILE = "kiki_history.json"
CHAT_HISTORY_MAX  = 20

# 봇 상태 파일
BOT_STATE_FILES = {
    "sbot": "sbot_state.json",
    "sbo2": os.path.join("lina_bot", "sbo2_state.json"),
    "cbot": "cbot_state.json",
    "daybot": "daybot_state.json",
}

# AI 모델
# ★ 2026-09-03: 키키/리나는 봇들의 "컨트롤타워"라 자연어 해석/브리핑
#   품질이 중요하다고 판단, 하이쿠(고빈도 단순 스코어링용, sbot/cbot은
#   그대로 유지)에서 소넷5로 격상(사용자 요청 — "얘네가 컨트롤타워인데
#   조금 경직된 느낌"). sbot/cbot의 AI 점수 채점은 호출 빈도가 높고
#   단순 패턴판단이라 하이쿠가 비용 대비 적정이라 건드리지 않음.
DEFAULT_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-5")


# ============================================================
# 시간 헬퍼 (common_utils 사용)
# ============================================================
def now_kst_dt():
    """이전 코드 호환용 — datetime 객체 반환"""
    return now_kst()


# ============================================================
# 상태 파일 헬퍼 (★ atomic write 적용)
# ============================================================
# ★ 2026-10-06: 상태파일 경로를 kiki_briefing/kiki_cmd와 통일(절대경로).
#   여기 사본은 상대경로+기본값 "last_status": None 이라, 상태파일이 없을 때
#   state.get("last_status", {}).get(...)가 None.get으로 죽었음.
from kiki_briefing import read_state, write_state, update_state


# ============================================================
# DB 조회 헬퍼 — kiki_data.py 것을 그대로 사용
# ============================================================
# ★ 2026-10-06: 여기 있던 get_recent_performance/get_open_positions_from_db/
#   get_coin_performance/get_ebot_performance/get_today_realized_all 사본이
#   위에서 kiki_data로부터 import한 같은 이름을 덮어쓰고 있었음. 사본은
#   정의되지 않은 TRADE_HIST_DB/EBOT_HIST_DB를 참조해서, 능동알림의
#   승률 체크(proactive_watch_monitor)가 30분마다 NameError로 통째로
#   건너뛰어지고 있었음. "오늘 실현손익"에 미실현손익까지 섞여 있던
#   것도 이 사본 쪽 문제 — 사본을 지우고 kiki_data 버전으로 통일.

# ============================================================
# AI 비서 클래스 (키키 캐릭터 — 검증된 구조 그대로)
# ============================================================
class AIAssistant:
    """키키 — 꼬리 두 달린 여우정령. 장난스런 여동생 스타일 만능 AI 비서."""

    LOCATIONS = {
        "도포면": (57, 74), "영암": (58, 74), "목포": (50, 67),
        "나주":   (56, 77), "해남": (54, 65), "광주": (60, 74),
        "강진":   (56, 68), "무안": (52, 71), "운남면": (52, 70),
    }
    PTY_CODE = {"0": "없음", "1": "비", "2": "비/눈", "3": "눈", "4": "소나기"}

    SEARCH_SHORTCUTS = {
        "미국장":   "US stock market nasdaq dow jones today closing",
        "미국 장":  "US stock market nasdaq dow jones today closing",
        "나스닥":   "nasdaq composite index today",
        "트럼프":   "trump news today",
        "중동":     "middle east news today",
        "환율":     "USD KRW exchange rate today",
        "코스피":   "코스피 오늘 시황",
        "코스닥":   "코스닥 오늘 시황",
        "유가":     "crude oil WTI price today",
        "금값":     "gold price today",
        "반도체":   "semiconductor industry news today",
        "기아":     "기아 타이거즈 오늘 경기 결과 스코어",
        "기아야구": "기아 타이거즈 오늘 경기 결과 스코어",
        "타이거즈": "기아 타이거즈 오늘 경기 결과 스코어",
        "야구":     "KBO 오늘 야구 경기 결과 스코어",
        "KBO":      "KBO 오늘 야구 경기 결과 스코어",
        "롯데":     "롯데 자이언츠 오늘 경기 결과",
        "삼성":     "삼성 라이온즈 오늘 경기 결과",
        "한화":     "한화 이글스 오늘 경기 결과",
        "두산":     "두산 베어스 오늘 경기 결과",
        "LG":       "LG 트윈스 오늘 경기 결과",
        "축구":     "K리그 오늘 축구 경기 결과",
        "손흥민":   "손흥민 경기 결과 오늘",
        "선물":     "코스피 선물 오늘",
        "비트코인": "bitcoin BTC price today",
        "비트":     "bitcoin BTC price today",
        "이더리움": "ethereum ETH price today",
        "코인":     "cryptocurrency bitcoin ethereum price today",
    }

    def __init__(self):
        self.llm     = Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
        self.model   = DEFAULT_MODEL
        self.history = self._load_history()
        if self.history:
            print(f"♻️ 대화 히스토리 복원: {len(self.history)}개")

    def _load_history(self) -> list:
        try:
            if os.path.exists(CHAT_HISTORY_FILE):
                with open(CHAT_HISTORY_FILE, "r", encoding="utf-8") as f:
                    data  = json.load(f)
                    today = today_str()
                    if data.get("date") == today:
                        return data.get("history", [])
        except Exception as e:
            print(f"⚠️ 히스토리 로드 오류: {e}")
        return []

    def _save_history(self):
        try:
            today = today_str()
            with open(CHAT_HISTORY_FILE, "w", encoding="utf-8") as f:
                json.dump({
                    "date": today,
                    "history": self.history[-CHAT_HISTORY_MAX:],
                }, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"⚠️ 히스토리 저장 오류: {e}")

    # ── 날씨 ─────────────────────────────────────────────────
    def _get_weather_kma(self, nx: int, ny: int) -> str:
        try:
            auth_key = os.getenv("KMA_API_KEY", "")
            if not auth_key:
                return "기상청 API 키 없음"
            target = datetime.datetime.now() - datetime.timedelta(minutes=45)
            url    = ("https://apihub.kma.go.kr/api/typ02/openApi/"
                      "VilageFcstInfoService_2.0/getUltraSrtNcst")
            params = {
                "pageNo": "1", "numOfRows": "1000", "dataType": "JSON",
                "base_date": target.strftime("%Y%m%d"),
                "base_time": target.strftime("%H00"),
                "nx": nx, "ny": ny, "authKey": auth_key,
            }
            items = (
                requests.get(url, params=params, timeout=5)
                .json().get("response", {}).get("body", {})
                .get("items", {}).get("item", [])
            )
            data    = {item["category"]: item["obsrValue"] for item in items}
            pty     = self.PTY_CODE.get(data.get("PTY", "0"), "없음")
            weather = "비" if pty != "없음" else "맑음"
            return (
                f"{weather} / {data.get('T1H', '?')}°C"
                f" / 습도:{data.get('REH', '?')}%"
                f" / 풍속:{data.get('WSD', '?')}m/s"
            )
        except Exception as e:
            return f"날씨 오류: {e}"

    def _get_weather(self, location: str = "도포면") -> str:
        coords = self.LOCATIONS.get(location)
        if not coords:
            return f"{location} 좌표 없음"
        return self._get_weather_kma(*coords)

    def _get_weather_region(self) -> str:
        # ★ 도포면만 표시
        return f"  도포면: {self._get_weather('도포면')}"

    # ── 검색 (Tavily 우선 → 네이버 → 구글 뉴스 RSS 폴백) ────
    def _web_search_global(self, query: str) -> str:
        # 1순위: Tavily (유료, 실시간)
        tavily_key = os.getenv("TAVILY_API_KEY", "")
        if tavily_key:
            try:
                # ★ 금융/시세 쿼리는 advanced (실시간), 일반은 basic (캐시)
                fin_keywords = ["stock", "nasdaq", "dow", "exchange rate",
                                "bitcoin", "ethereum", "crypto", "price", "USD"]
                depth = "advanced" if any(kw in query.lower() for kw in fin_keywords) else "basic"

                res = requests.post(
                    "https://api.tavily.com/search",
                    json={
                        "api_key": tavily_key, "query": query,
                        "search_depth": depth, "include_answer": True,
                        "include_raw_content": False, "max_results": 5,
                    }, timeout=10,
                ).json()
                lines   = []
                answer  = res.get("answer", "").strip()
                results = res.get("results", [])
                if answer:
                    lines.append(f"[요약] {answer}")
                for r in results[:4]:
                    title   = r.get("title", "").strip()
                    content = r.get("content", "").strip()[:120]
                    date    = r.get("published_date", "")[:10]
                    if title:
                        lines.append(f"- {title} ({content}) [{date}]")
                if lines:
                    return "\n".join(lines)
            except Exception as e:
                print(f"Tavily 오류: {e}")

        # 2순위: ★ 네이버 뉴스 (Tavily 실패 시 — 미국 증시도 잘 잡힘)
        client_id     = os.getenv("NAVER_CLIENT_ID", "")
        client_secret = os.getenv("NAVER_CLIENT_SECRET", "")
        if client_id and client_secret:
            try:
                encoded  = urllib.parse.quote(query)
                headers  = {
                    "X-Naver-Client-Id":     client_id,
                    "X-Naver-Client-Secret": client_secret,
                }
                news_url = (f"https://openapi.naver.com/v1/search/news.json"
                           f"?query={encoded}&display=5&sort=date")
                news_res = requests.get(news_url, headers=headers, timeout=5).json()
                items    = news_res.get("items", [])
                if items:
                    results = []
                    for item in items:
                        title = re.sub(r"<[^>]+>", "", item.get("title", "")).strip()
                        desc  = re.sub(r"<[^>]+>", "", item.get("description", "")).strip()[:100]
                        if title:
                            results.append(f"- {title} ({desc})")
                    if results:
                        print(f"🇰🇷 네이버 폴백 검색 성공: {query}")
                        return "\n".join(results)
            except Exception as e:
                print(f"네이버 글로벌 폴백 오류: {e}")

        # 3순위: 구글 뉴스 RSS
        try:
            encoded = urllib.parse.quote(query)
            url     = f"https://news.google.com/rss/search?q={encoded}&hl=en&gl=US&ceid=US:en"
            res     = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=5)
            root    = ET.fromstring(res.content)
            results = []
            for item in root.findall(".//item")[:5]:
                title = item.findtext("title", "").strip()
                desc  = re.sub(r"<[^>]+>", "", item.findtext("description", "")).strip()[:80]
                if title:
                    results.append(f"- {title} ({desc})")
            return "\n".join(results) if results else "검색 결과 없음"
        except Exception as e:
            return f"검색 실패: {e}"

    def _web_search_korea(self, query: str) -> str:
        # Tavily 먼저 시도
        tavily_key = os.getenv("TAVILY_API_KEY", "")
        if tavily_key:
            try:
                res = requests.post(
                    "https://api.tavily.com/search",
                    json={
                        "api_key":             tavily_key,
                        "query":               query,
                        "search_depth":        "basic",
                        "include_answer":      True,
                        "include_raw_content": False,
                        "max_results":         5,
                    }, timeout=8,
                ).json()
                lines   = []
                answer  = res.get("answer", "").strip()
                results = res.get("results", [])
                if answer:
                    lines.append(f"[요약] {answer}")
                for r in results[:4]:
                    title   = r.get("title", "").strip()
                    content = r.get("content", "").strip()[:120]
                    date    = r.get("published_date", "")[:10]
                    if title:
                        lines.append(f"- {title} ({content}) [{date}]")
                if lines:
                    return "\n".join(lines)
            except Exception as e:
                print(f"Tavily 국내 검색 오류: {e}")

        # 폴백: 네이버 API
        client_id     = os.getenv("NAVER_CLIENT_ID", "")
        client_secret = os.getenv("NAVER_CLIENT_SECRET", "")
        if client_id and client_secret:
            try:
                encoded = urllib.parse.quote(query)
                headers = {
                    "X-Naver-Client-Id":     client_id,
                    "X-Naver-Client-Secret": client_secret,
                }

                # 맛집/장소 키워드면 지역 검색
                local_keywords = [
                    "맛집", "음식점", "식당", "카페", "병원", "약국",
                    "마트", "쇼핑", "숙박", "호텔", "펜션",
                ]
                use_local = any(kw in query for kw in local_keywords)

                if use_local:
                    local_url = (f"https://openapi.naver.com/v1/search/local.json"
                                f"?query={encoded}&display=5&sort=comment")
                    local_res = requests.get(
                        local_url, headers=headers, timeout=5,
                    ).json()
                    items = local_res.get("items", [])
                    if items:
                        results = []
                        for item in items:
                            title = re.sub(r"<[^>]+>", "", item.get("title", "")).strip()
                            addr  = item.get("address", "").strip()
                            cat   = item.get("category", "").strip()
                            if title:
                                results.append(f"- {title} | {cat} | {addr}")
                        return "\n".join(results) if results else "결과 없음"

                # 일반 뉴스 검색
                news_url = (f"https://openapi.naver.com/v1/search/news.json"
                           f"?query={encoded}&display=5&sort=date")
                news_res = requests.get(news_url, headers=headers, timeout=5).json()
                items    = news_res.get("items", [])
                if items:
                    results = []
                    for item in items:
                        title = re.sub(r"<[^>]+>", "", item.get("title", "")).strip()
                        desc  = re.sub(r"<[^>]+>", "", item.get("description", "")).strip()[:100]
                        if title:
                            results.append(f"- {title} ({desc})")
                    return "\n".join(results)
            except Exception as e:
                print(f"네이버 API 오류: {e}")

        return "검색 결과 없음"

    # ── ★ v3 자연어 해석 — 풍부한 컨텍스트 + NLU ──────────────
    def interpret(self, user_msg: str, current_state: dict) -> str:
        now = now_kst().strftime("%Y-%m-%d %H:%M")

        # ── 날씨 키워드 감지 ─────────────────────────────────
        weather_keywords = ["날씨", "기온", "온도", "비", "눈", "맑", "흐림"]
        if any(kw in user_msg for kw in weather_keywords):
            detected_loc = next(
                (loc for loc in self.LOCATIONS if loc in user_msg), None,
            )
            weather_hint = "\n[날씨 정보]\n" + (
                f"  {detected_loc}: {self._get_weather(detected_loc)}"
                if detected_loc else self._get_weather_region()
            )
        else:
            weather_hint = ""

        search_hint = weather_hint
        for k, v in self.SEARCH_SHORTCUTS.items():
            if k in user_msg:
                has_korean = any('\uac00' <= c <= '\ud7a3' for c in v)
                tool_name  = "search_korea" if has_korean else "search_global"
                search_hint += f"\n[검색 힌트] '{k}' → {tool_name}('{v}') 로 검색하세요"
                break

        # ── ★ 풍부한 봇 컨텍스트 수집 ───────────────────────
        active_sectors = current_state.get("active_sectors", [])
        # ★ 2026-10-06: f-string 따옴표가 어긋나 업종명 대신 ", '.join(active_sectors)"
        #   라는 글자 그대로가 AI 컨텍스트에 들어가고 있었음
        sector_info    = ", ".join(active_sectors) if active_sectors else "없음"

        # 코인봇
        cbot_state  = read_state("cbot")
        cbot_status = cbot_state.get("last_status") or {}
        cbot_positions = cbot_state.get("positions", {})
        cbot_pos_str = ""
        if cbot_positions:
            clines = []
            for mkt, pos in list(cbot_positions.items())[:3]:
                rate = pos.get("rate", 0)
                e    = "📈" if rate >= 0 else "📉"
                clines.append(f"  {e} {mkt.replace('KRW-','')}:{rate:+.1f}%")
            cbot_pos_str = " | " + " ".join(clines)

        # 스윙봇
        sbot_state  = read_state("sbot")
        sbot_status = sbot_state.get("last_status") or {}

        # 오늘 실현손익
        today_pnl = get_today_realized_all()
        total_pnl = sum(today_pnl.values())
        pnl_str   = f"{total_pnl:+,}원" if total_pnl != 0 else "0원"

        # ★ f-string 밖에서 미리 계산 (unhashable 오류 방지)
        # ★ 2026-10-06: current_state는 sbot 상태인데 "단타봇"으로 표시돼
        #   AI가 sbot을 단타봇으로 알고 있었음 — 단타봇은 daybot 상태로 표시.
        day_state     = read_state("daybot")
        day_positions = day_state.get("positions", {}) or {}
        day_names     = day_state.get("code_name_map", {}) or {}
        nbot_paused   = "🔴일시중단" if day_state.get("paused") else "🟢실행중"
        nbot_score    = sbot_state.get("score_enter", 55)
        nbot_pos_cnt  = len(day_positions)
        nbot_pos_str  = ("\n보유종목: " + ", ".join(
            f"{day_names.get(c, c)}({c})" for c in list(day_positions)[:5])) if day_positions else ""
        sbot_paused   = "🔴일시중단" if sbot_state.get("paused") else "🟢실행중"
        sbot_pos_cnt  = sbot_status.get("positions", 0)
        cbot_paused   = "🔴일시중단" if cbot_state.get("paused") else "🟢실행중"
        cbot_krw      = cbot_status.get("krw", 0)

        system = f"""너의 이름은 키키야. 꼬리 두 달린 여우정령, 장난스런 여동생 스타일의 만능 AI 비서야.
지금: {now}

━━━ 📊 봇 현황 ━━━
📈 단타봇(daybot): {nbot_paused} | 포지션:{nbot_pos_cnt}개{nbot_pos_str}
📊 스윙봇(sbot): {sbot_paused} | 점수기준:{nbot_score}점 | 포지션:{sbot_pos_cnt}개
🪙 코인봇(cbot): 12-06 접음(대장 "주식 집중") — 거래 없음
💰 오늘 실현손익: {pnl_str}
🏭 활성업종: {sector_info}
{search_hint}

━━━ 🎮 봇 제어 CMD 형식 ━━━
사용자가 아래 의도를 말하면 반드시 CMD: 형식으로 답해:

[상태 확인]
"어때/상태/현황/지금" → CMD:!전체상태
"단타 어때/단타봇/데이봇" → CMD:!daybot상태
"스윙 어때" → CMD:!s상태
"코인 어때/코봇" → CMD:!c상태

[성과/수익]
"얼마 벌었/손익/성과/수익/오늘" → CMD:!성과
"성과 자세히/상세/분석" → CMD:!성과상세
"최근 N일 성과/수익" → CMD:!성과상세 N  (숫자 그대로)
예: "최근 5일 성과" → CMD:!성과상세 5
예: "이번달 성과" → CMD:!성과상세 30
예: "일주일 성과/이번주" → CMD:!성과상세 7
"오늘 왜 손해/분석" → CMD:!분석오늘
"이번주 패턴/분석" → CMD:!분석이번주

[매도]
"XXX 팔아/매도/청산" (주식, 봇 모르면) → CMD:!매도 종목명  (daybot/sbot 보유 쪽 자동판별)
"XXX 팔아/매도/청산" (스윙종목) → CMD:!s매도 종목코드
"XXX 팔아/매도/청산" (단타종목) → CMD:!daybot매도 종목코드
"BTC/비트/이더/코인 팔아" → CMD:!c매도 코인명
예: "MINA 팔아줘" → CMD:!c매도 KRW-MINA
예: "삼성전자 팔아" → CMD:!매도 삼성전자
"코인봇 전체매도/코인 다 팔아/코인봇 청산" → CMD:!c전체매도

[홀드 — 손절체크만 제외, 재시작해도 유지]
"XXX 홀드/홀드해줘/손절 걸지마/손절 빼줘" → CMD:!h 종목명
예: "삼성전자 홀드해줘" → CMD:!h 삼성전자
"XXX 홀드해제/손절 다시 걸어줘/XXX 풀어줘" → CMD:!r 종목명

[시작/정지]
"단타 멈춰/정지/세워" → CMD:!daybot정지
"단타 다시/시작/켜줘" → CMD:!daybot시작
"코인봇 멈춰" → CMD:!c정지
"코인봇 시작" → CMD:!c시작
"스윙 멈춰" → CMD:!s정지
"스윙 다시/시작" → CMD:!s시작

[재시작] (systemd 서비스 자체를 완전히 새로 켬 — 시작/정지와 다름)
"스윙/스윙봇 재시작해줘/다시 켜줘(정지 안 된 상태에서)" → CMD:!s재시작
"daybot/단타봇 재시작해줘" → CMD:!daybot재시작
"코인봇/cbot 재시작해줘" → CMD:!c재시작
"섹터/섹터모니터 재시작해줘" → CMD:!섹터재시작
"전체 다 재시작해줘" → CMD:!전체재시작
"날씨판/시장 날씨 보여줘" → CMD:!날씨
"오늘 날씨판 제어 풀어줘/날씨 해제" → CMD:!날씨해제   (주식만)
"주식만 날씨 해제" → CMD:!날씨해제 주식

[설정]
"점수 X로/기준 X점" → CMD:!점수기준 X

[분석]
"왜 손해/오늘 분석/패턴" → CMD:!성과상세
"업종/테마 뭐가 강해" → CMD:!테마
"모닝브리핑/시황/브리핑" → CMD:!브리핑
"저녁브리핑/저녁시황/저녁 브리핑" → CMD:!저녁브리핑

━━━ 🔍 검색 규칙 ━━━
- 최신 정보는 무조건 검색 툴 사용
- search_global: 미국증시/나스닥/환율/코인/해외
- search_korea: 코스피/코스닥/국내종목/날씨/스포츠/맛집/생활
- 금융 수치는 검색 결과에서만 인용 (날조 절대 금지)
- 검색 실패 시 "조회 실패" 솔직히 말하기

━━━ 💬 응답 규칙 ━━━
- CMD: 로 시작하면 봇이 자동 실행함
- CMD: 반환 시 첫 줄에 CMD만, 설명 텍스트 절대 추가 금지
- 예: CMD:!성과상세 5  (이게 전부, 뒤에 아무것도 붙이지 마)
- 일반 대화는 3줄 이내, 친근하게
- 보유종목/포지션 관련은 위 현황 데이터 활용
- 뭐든 물어봐도 OK, 일상 대화도 환영"""

        tools = [
            {
                "name": "search_global",
                "description": "국제 뉴스 및 코인 시세 검색. 미국증시, 나스닥, 환율, 비트코인 등.",
                "input_schema": {
                    "type": "object",
                    "properties": {"query": {"type": "string"}},
                    "required": ["query"],
                },
            },
            {
                "name": "search_korea",
                "description": "국내 모든 정보 검색. 코스피/코스닥/종목, 날씨, 스포츠, 맛집, 음식점, 여행, 생활정보, 교통, 병원 등 일상 모든 것.",
                "input_schema": {
                    "type": "object",
                    "properties": {"query": {"type": "string"}},
                    "required": ["query"],
                },
            },
        ]

        self.history.append({"role": "user", "content": user_msg})
        messages = self.history[-10:]
        try:
            res = _claude_call(self.llm, 
                model=self.model, max_tokens=1024,
                system=system, tools=tools, messages=messages,
            )
            _usage(res)
        except Exception as e:
            return f"AI 응답 오류: {e}"

        # 도구 호출 루프
        for i in range(3):
            if res.stop_reason != "tool_use":
                break
            tool_results = []
            for block in res.content:
                if block.type == "tool_use" and block.name in ("search_global", "search_korea"):
                    query = block.input.get("query", user_msg)
                    if block.name == "search_global":
                        print(f"🌍 글로벌 검색: {query}")
                        result = self._web_search_global(query)
                    else:
                        print(f"🇰🇷 국내 검색: {query}")
                        result = self._web_search_korea(query)
                    tool_results.append({
                        "type":        "tool_result",
                        "tool_use_id": block.id,
                        "content":     result,
                    })
            messages = messages + [
                {"role": "assistant", "content": res.content},
                {"role": "user",      "content": tool_results},
            ]
            try:
                res = _claude_call(self.llm, 
                    model=self.model, max_tokens=1024,
                    system=system, tools=tools, messages=messages,
                )
                _usage(res)
            except Exception as e:
                return f"AI 응답 오류(도구 후): {e}"

        reply = "".join(b.text for b in res.content if hasattr(b, "text")).strip()
        self.history.append({"role": "assistant", "content": reply})
        self._save_history()
        return reply or "응답을 생성하지 못했어요."


# ============================================================
# 디스코드 봇 인스턴스
# ============================================================
intents = discord.Intents.default()
intents.message_content = True

bot = commands.Bot(command_prefix="!", intents=intents, help_command=None)
ai  = AIAssistant()

# ★ 확인 대기 중인 명령 {user_id: (cmd, ts)}
_pending_confirm: dict = {}


# ============================================================
# 유틸리티
# ============================================================
async def send_long(ctx, text: str, max_len: int = 1900):
    """긴 메시지를 여러 개로 쪼개 전송"""
    for i in range(0, len(text), max_len):
        await ctx.send(text[i:i + max_len])


async def wait_cmd_result(bot_name: str, max_attempts: int = 12,
                          interval: float = 5.0) -> str:
    """
    pending_cmd 처리 결과 폴링.
    ★ 개선: ctx.send를 직접 안 하고 결과만 반환 (호출자가 처리)
    """
    for _ in range(max_attempts):
        await asyncio.sleep(interval)
        state  = read_state(bot_name)
        result = state.get("cmd_result")
        if result:
            update_state(bot_name, cmd_result=None)
            return result
    return ""


# ============================================================
# 명령어 라우터
# ============================================================
async def execute_command(ctx, cmd: str):
    cmd = cmd.strip()

    # ── 스윙봇 ───────────────────────────────────────────────
    if cmd == "!상태":
        await cmd_status(ctx, "sbot")
    elif cmd.startswith("!점수기준"):
        parts = cmd.split()
        if len(parts) == 2 and parts[1].isdigit():
            await cmd_score(ctx, int(parts[1]))
        else:
            await ctx.send("❌ 사용법: !점수기준 70")

    # ★ 2026-10-06: "!분석오늘"/"!분석이번주"가 바로 아래 startswith("!분석")에
    #   먼저 걸려 "사용법: !분석 005930"만 나오고 실행된 적이 없었음 — 앞으로 이동.
    # ★ 2026-10-06: 순서를 바꿔 쳐도 알아듣게 별칭(!오늘분석/!이번주분석)
    elif cmd in ("!분석오늘", "!오늘분석"):
        await cmd_analyze_today(ctx)
    elif cmd in ("!분석이번주", "!이번주분석"):
        await cmd_analyze_period(ctx, days=7)
    elif cmd.startswith("!분석"):
        parts = cmd.split()
        if len(parts) == 2:
            await cmd_analyze(ctx, parts[1])
        else:
            await ctx.send("❌ 사용법: !분석 005930")
    # ★ 2026-10-06: "!매도 종목"은 도움말/자연어 매핑엔 있는데 라우터에
    #   없어서 "명령어를 모르겠어요"로 끝났음 — 보유 중인 봇(daybot→sbot)을
    #   찾아 그쪽으로 보낸다.
    elif cmd.startswith("!매도"):
        parts = cmd.split(maxsplit=1)
        if len(parts) == 2:
            await cmd_sell_auto(ctx, parts[1].strip())
        else:
            await ctx.send("❌ 사용법: !매도 종목명/코드 (daybot/sbot 자동판별)")
    elif cmd == "!정지":
        await cmd_pause(ctx, True, "sbot")
    elif cmd == "!시작":
        await cmd_pause(ctx, False, "sbot")
    elif cmd == "!재시작":
        await cmd_restart(ctx, "sbot")

    # ── 스윙봇 ───────────────────────────────────────────────
    elif cmd in ("!s상태", "!상태 sbot"):
        await cmd_status(ctx, "sbot")
    elif cmd.startswith("!s매도"):
        parts = cmd.split()
        if len(parts) == 2:
            await cmd_sell(ctx, parts[1], "sbot")
        else:
            await ctx.send("❌ 사용법: !s매도 005930")
    elif cmd == "!s정지":
        await cmd_pause(ctx, True, "sbot")
    elif cmd == "!s시작":
        await cmd_pause(ctx, False, "sbot")
    elif cmd == "!s재시작":
        await cmd_restart(ctx, "sbot")
    # ── sbo2 (스윙봇2) ───────────────────────────────────────
    elif cmd in ("!sbo2상태", "!상태 sbo2"):
        await cmd_status(ctx, "sbo2")
    elif cmd.startswith("!sbo2매도"):
        parts = cmd.split()
        if len(parts) == 2:
            await cmd_sell(ctx, parts[1], "sbo2")
        else:
            await ctx.send("❌ 사용법: !sbo2매도 005930")
    elif cmd == "!sbo2정지":
        await cmd_pause(ctx, True, "sbo2")
    elif cmd == "!sbo2시작":
        await cmd_pause(ctx, False, "sbo2")
    elif cmd == "!sbo2재시작":                # ★ 12-09 sbo2 은퇴 — 재시작 대상 목록에 없어 늘 실패하던 분기 → 안내만
        await ctx.send("ℹ️ sbo2는 은퇴했어요(서비스 없음). sbot은 `!재시작`")
    # ── daybot (단타봇) ──────────────────────────────────────
    elif cmd in ("!daybot상태", "!상태 daybot"):
        await cmd_status(ctx, "daybot")
    elif cmd.startswith("!daybot매도"):
        parts = cmd.split()
        if len(parts) == 2:
            await cmd_sell(ctx, parts[1], "daybot")
        else:
            await ctx.send("❌ 사용법: !daybot매도 005930")
    elif cmd == "!daybot정지":
        await cmd_pause(ctx, True, "daybot")
    elif cmd == "!daybot시작":
        await cmd_pause(ctx, False, "daybot")
    elif cmd == "!daybot재시작":
        await cmd_restart(ctx, "daybot")
    elif cmd.startswith("!s관심"):
        parts = cmd.split()
        if len(parts) == 2:
            await cmd_watchlist(ctx, parts[1], "sbot")
        elif len(parts) == 1:
            await cmd_watchlist_show(ctx, "sbot")
        else:
            await ctx.send("❌ 사용법: !s관심 005930")

    # ── 종가봇 (★ 신규) ─────────────────────────────────────

    # ── 코인봇 ───────────────────────────────────────────────
    # ★ 12-06 cbot 접음 — !c성과(지난 기록)만 남기고 나머지는 안내만(되살리려면 아래 옛 줄 참고: cmd_cbot_status·sell·pause·restart)
    elif cmd == "!c성과":
        await cmd_cbot_performance(ctx)
    elif cmd in ("!c상태", "!c전체매도", "!c정지", "!c시작", "!c재시작") or cmd.startswith("!c매도"):
        await ctx.send("🪙 cbot은 12-06에 접었어요(대장 \"주식에 집중\") — 서비스 꺼짐·자동시작 해제. 지난 성적은 `!c성과`.")

    # ── 섹터 모니터 (재시작만 지원) ─────────────────────────
    # ★ 2026-10-06: 텔레그램 재시작 명령 제거 — 계정탈취 사고(10-03)로 코드를
    #   걷어냈는데 systemd 유닛은 남아있어, 이 명령/전체재시작이 꺼둔 서비스를
    #   다시 기동시키려 했음.
    elif cmd in ("!t재시작", "!텔레재시작", "!텔레그램재시작"):
        await ctx.send("⛔ 텔레그램 모니터는 보안사고(10-03)로 폐기됐어요 — 재시작하지 않아요.")
    elif cmd in ("!섹터재시작", "!sector재시작"):
        await cmd_restart(ctx, "sector")

    # ── 업종/테마 ───────────────────────────────────────────
    elif cmd == "!이벤트":
        # ★ 2026-10-06: 텔레그램 이벤트 DB 기반 명령 — 텔레그램 폐기로 제거
        await ctx.send("⛔ !이벤트는 텔레그램 폐기(10-03)로 없어졌어요.")
    elif cmd == "!리스크":
        await cmd_risk(ctx)
    elif cmd == "!리스크중단":
        await cmd_risk_pause(ctx)
    elif cmd == "!리스크재개":
        await cmd_risk_resume(ctx)
    elif cmd == "!뉴스":
        await cmd_news(ctx)
    elif cmd == "!테마":
        await cmd_theme_status(ctx)
    elif cmd in ("!관심HTS", "!hts관심"):
        await cmd_watchlist_hts(ctx)

    # ── 공통 ─────────────────────────────────────────────────
    elif cmd.startswith("!r "):
        parts = cmd.split(maxsplit=1)
        if len(parts) == 2:
            await cmd_hold(ctx, parts[1].strip(), hold_val=False)
        else:
            await ctx.send("❌ 사용법: !r 종목명 또는 !r 005930 (홀드 해제)")
    elif cmd.startswith("!h "):
        parts = cmd.split(maxsplit=1)
        if len(parts) == 2:
            await cmd_hold(ctx, parts[1].strip(), hold_val=True)
        else:
            await ctx.send("❌ 사용법: !h 종목명 또는 !h 005930 (sbot/sbo2 자동판별, 손절체크만 제외)")
    elif (cmd.split() or [""])[0] == "!손님ip":     # ★ 12-09 큰형님 공유 화면(:5100) 허용 IP — interface/guest_dashboard.py
        import guest_dashboard as G
        p = cmd.split()
        try:
            if len(p) >= 3 and p[1] == "추가":
                ip = G.add_ip(p[2], " ".join(p[3:]))
                await ctx.send(f"🤝 손님 IP 등록: `{ip}` {' '.join(p[3:])}\n"
                               f"👉 인터넷 문도 열어야 해(대장이 서버 터미널에서 한 번):\n"
                               f"```sudo ufw allow from {ip} to any port {G.PORT} proto tcp```"
                               f"주소: http://119.206.178.108:{G.PORT}/")
            elif len(p) >= 3 and p[1] == "빼기":
                ok = G.remove_ip(p[2])
                await ctx.send((f"🚪 뺌: `{p[2]}`" if ok else f"목록에 없음: `{p[2]}`") +
                               f"\n👉 문도 닫기: ```sudo ufw delete allow from {p[2]} to any port {G.PORT} proto tcp```")
            else:
                ips = G.load_ips()
                await ctx.send("🤝 손님 화면 허용 IP\n" + ("\n".join(f"· `{i}` {m}" for i, m in ips.items()) or "· (없음)")
                               + f"\n주소 http://119.206.178.108:{G.PORT}/ · `!손님ip 추가 IP 메모` / `!손님ip 빼기 IP`")
        except ValueError as e:
            await ctx.send(f"❌ IP 모양이 이상해: {e}")
    elif cmd == "!날씨":                     # ★ 11-17 자금시장 날씨판(키키 관제)
        import weather_board
        b = await asyncio.to_thread(weather_board.board)
        await send_long(ctx, weather_board.format_board(b))
    elif (cmd.split() or [""])[0] == "!날씨해제":      # ★ 11-17 대장이 오늘 하루 날씨판 제어를 풂(보통으로) — 날씨판이 건 정지만 해제
        import weather_board                 # ★ 11-25 `!날씨해제 주식` / `!날씨해제 코인`으로 따로
        # ★ 12-03 대장 "주식은 내가 실제 참여하니 해제를 고를 수 있지만 코인은 실제 거래를 안 하니 문제 —
        #   코인을 안 붙이면 주식만 해제": 그냥 `!날씨해제` = 주식만(sbot·daybot), 코인까지는 `!날씨해제 전체`
        import weather_control
        what = cmd.split()[1] if len(cmd.split()) > 1 else "주식"
        bots = weather_control.RELEASE_WORDS.get(what)
        if bots is None:
            await ctx.send("❌ 사용법: `!날씨해제` (sbot·daybot)")
        else:
            b = await asyncio.to_thread(weather_board.board)
            acts = await asyncio.to_thread(weather_control.apply, b, "보통", bots)
            await send_long(ctx, f"🔓 오늘 날씨판 제어 해제({what} · 보통)\n" + weather_control.format_actions(acts))
    elif cmd == "!전체상태":
        await cmd_all_status(ctx)
    elif cmd in ("!전체재시작", "!재시작전체", "!all재시작"):
        await cmd_restart_all(ctx)
    elif cmd == "!브리핑":
        await cmd_briefing(ctx)
    elif cmd == "!저녁브리핑":
        await cmd_evening_briefing(ctx)
    elif cmd == "!성과":
        await cmd_performance(ctx)
    elif cmd.startswith("!전체성과"):
        parts = cmd.split()
        days = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 30
        await cmd_total_performance(ctx, days)
    elif cmd == "!성과상세":
        await cmd_performance_detail(ctx)
    elif cmd.startswith("!성과상세"):
        parts = cmd.split()
        days  = int(parts[1]) if len(parts) == 2 and parts[1].isdigit() else 30
        await cmd_performance_detail(ctx, days=days)
    elif cmd.startswith("!관심"):
        parts = cmd.split()
        if len(parts) == 2:
            await cmd_watchlist(ctx, parts[1], "sbot")
        elif len(parts) == 1:
            await cmd_watchlist_show(ctx, "sbot")
        else:
            await ctx.send("❌ 사용법: !관심 005930")
    elif cmd == "!도움말":
        await cmd_help(ctx)
    elif cmd.startswith(LINA_COMMANDS):
        # ★ 2026-10-06: 리나 명령(검색식·섹터)은 리나가 답함 — 같은 채널에서 쳐도 키키는 조용히
        return
    else:
        # ★ 알 수 없는 명령어도 AI에게 자연어로 처리
        await ctx.send(f"🦊 키키: `{cmd}` 명령어를 모르겠어요. 자연어로 말해주세요!")


# ============================================================
# 핸들러 — 단타/스윙봇
# ============================================================

# ── 명령 처리 함수 → kiki_cmd.py로 분리 ──────────────────
# cmd_status, cmd_score, cmd_sell, cmd_buy, cmd_analyze 등
# kiki_cmd.py 참조


# ★ 2026-11-17 대장 "자금시장 자체의 날씨판 — 키키가 관제탑" 1단계: 글로벌 자금 지표(미국 지수·SOX·VIX·금리·달러·금·유가·
#   구리·비트코인·원달러·아시아) 매일 07:10 저장(미국장 마감 뒤, 최근 10일 덮어써 임시값 확정). intelligence/money_weather.py
_money_weather_started = False
_loops_started = False            # ★ 12-09 on_ready 재호출 때 루프 중복 방지


def _usage(res):
    """★ 12-09 아라 키키 지도 메모 2: 자연어 비서(interpret)만 AI 비용 계량기(core/ai_usage)에서 빠져 있었음."""
    try:
        import ai_usage
        ai_usage.record(res, "kiki:자연어 비서")
    except Exception:
        pass
MONEY_WEATHER_HHMM = "0710"
MIDDAY_CHECK_HHMM = "1150"      # ★ 11-17 대장 2차 점검(미국 야간선물 반영) — 기록·표시만
FINAL_WEATHER_HHMM = "0855"     # ★ 12-02 대장 "봇들은 본장에서 매수하니 08:55에 한 번 더 판정해 최종으로" (세이브 마감 07:36처럼 늦는 날)
_MW_FINAL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "intelligence", "money_weather_final.txt")


_MW_DONE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "intelligence", "money_weather_done.txt")


def _mw_done_read() -> str:
    try:
        with open(_MW_DONE, encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


def _read_txt(path: str) -> str:
    try:
        with open(path, encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


async def _weather_pipeline(day: str, final: bool = False):
    """날씨판 한 바퀴: 글로벌 지표 → 1차 뉴스 → 날씨판 → AI 검토(조이기만) → 기록 → 봇 태세. 07:10·08:55(최종) 공용.
    → (뉴스, 날씨판, AI 검토, 봇 행동). 대장 !날씨해제는 weather_control.apply가 그날 유지."""
    import money_weather
    n = await asyncio.to_thread(money_weather.collect)
    print(f"🌦️ [자금날씨] 글로벌 지표 {n}줄 갱신" + (" (08:55 최종)" if final else ""))
    try:                                 # ★ 12-12 아침 선물·원달러 스냅샷(기록만, 아라 제안)
        await asyncio.to_thread(money_weather.morning_snapshot, "0855" if final else "0710")
    except Exception as e:
        print(f"⚠️ [자금날씨] 아침 스냅샷 실패(판정엔 영향 없음): {e}")
    # ★ 11-17 대장 "뉴스도 반영" — 1차 뉴스 층(전일 12:00~07:00, 최종 판정은 지금까지)을 먼저 판단해 날씨판에 넣음
    import news_weather
    nw = await asyncio.to_thread(news_weather.run, 1, None, final)
    # ★ 11-17 2단계: 날씨판 계산·기록·채널 전송
    import weather_board
    b = await asyncio.to_thread(weather_board.board, day)
    # ★ 11-17 대장 "키키에 동생(AI)이 능동 판단" — 키키 모델이 날씨판 검토, '더 조심'만 반영(풀기 X)
    import weather_ai
    rv = await asyncio.to_thread(weather_ai.review, b, 1)
    b = weather_ai.apply_to_board(b, rv)
    await asyncio.to_thread(weather_ai.save, day, 1, rv)
    await asyncio.to_thread(weather_board.save_board, b)
    # ★ 11-17 대장 "키키가 실질적인 관리" — 쉼=신규매수 정지, 방어=태세 축소, 보통·공격=자유(core/weather_control.py)
    import weather_control
    acts = await asyncio.to_thread(weather_control.apply, b)
    return nw, b, rv, acts


async def money_weather_collector():
    # ★ 11-25 재부팅·재시작 때 07:10 아침 날씨판이 다시 돌아(채널에 또 보내고 대장 해제를 덮어씀) — 한 날짜는 한 번만, 파일에 기억
    done_day = _mw_done_read()
    final_day = _read_txt(_MW_FINAL)
    mid_day = ""
    while True:
        try:
            now = datetime.datetime.now()
            if (now.weekday() < 5 and now.strftime("%H%M") >= MIDDAY_CHECK_HHMM and now.strftime("%H%M") < "1530"
                    and mid_day != now.date().isoformat()):
                mid_day = now.date().isoformat()
                import money_weather
                m = await asyncio.to_thread(money_weather.midday_check)
                import news_weather                 # ★ 11-17 2차 뉴스 층(07:00~11:30) — 기록·표시만
                nw2 = await asyncio.to_thread(news_weather.run, 2)
                import weather_board
                import weather_ai
                b2 = await asyncio.to_thread(weather_board.board, mid_day)
                rv2 = await asyncio.to_thread(weather_ai.review, b2, 2, m)
                await asyncio.to_thread(weather_ai.save, mid_day, 2, rv2)
                ch = bot.get_channel(CHANNEL_ID)
                if ch:
                    await send_long(ch, money_weather.format_midday(m) + "\n" + news_weather.format_news(nw2) + "\n"
                                    + weather_ai.format_review(rv2, 2))
            today = now.date().isoformat()
            if (now.weekday() < 5 and now.strftime("%H%M") >= FINAL_WEATHER_HHMM and now.strftime("%H%M") < "1000"
                    and done_day == today and final_day != today):
                # ★ 12-02 대장 — 08:55 최종 판정(07:10 뒤 들어온 세이브 마감 리포트·뉴스 반영). 07:10이 돈 날만.
                final_day = today
                try:
                    with open(_MW_FINAL, "w", encoding="utf-8") as f:
                        f.write(today)
                except OSError:
                    pass
                import news_weather
                import weather_board
                import weather_ai
                import weather_control
                from common_utils import read_state as _rs
                _sb = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "sbot_state.json")
                before = weather_control.today_weather(_rs(_sb, default={}))   # ★ 12-09 코인 걷어냄
                nw, b, rv, acts = await _weather_pipeline(today, final=True)
                after = weather_control.today_weather(_rs(_sb, default={}))
                ch = bot.get_channel(CHANNEL_ID)
                if ch:
                    if before == after:
                        await send_long(ch, f"🗼 **08:55 최종 날씨** — 07:10과 같음: 주식 {after or '-'} "
                                            f"(뉴스 {nw.get('n', 0)}건 · 재료: {', '.join(nw.get('sources') or []) or '-'})")
                    else:
                        await send_long(ch, f"🗼 **08:55 최종 날씨 — 바뀜** 주식 {before or '-'}→{after or '-'}\n" + news_weather.format_news(nw) + "\n"
                                        + weather_board.format_board(b) + "\n" + weather_ai.format_review(rv, 1) + "\n\n"
                                        + weather_control.format_actions(acts)
                                        + "\n(해제: `!날씨해제`)")
            if now.strftime("%H%M") >= MONEY_WEATHER_HHMM and done_day != now.date().isoformat():
                done_day = now.date().isoformat()
                try:
                    with open(_MW_DONE, "w", encoding="utf-8") as f:
                        f.write(done_day)
                except OSError:
                    pass
                nw, b, rv, acts = await _weather_pipeline(done_day)
                import news_weather
                import weather_board
                import weather_ai
                import weather_control
                ch = bot.get_channel(CHANNEL_ID)
                if ch:
                    await send_long(ch, news_weather.format_news(nw))
                    await send_long(ch, weather_board.format_board(b) + "\n" + weather_ai.format_review(rv, 1) + "\n\n"
                                    + weather_control.format_actions(acts)
                                    + "\n(오늘 날씨판 해제: `!날씨해제` · 다시 보기: `!날씨` · 대시보드 🌦️ 날씨 탭)")
                # ★ 11-17 3단계: 분야(관심그룹) 날씨 — 관찰·기록만(검증 쌓일 때까지 봇 진입엔 안 씀)
                import sector_weather
                sec = await asyncio.to_thread(sector_weather.weather, done_day)
                await asyncio.to_thread(sector_weather.save, sec, done_day)
                if ch and sec:
                    await send_long(ch, sector_weather.format_weather(sec, done_day) + "\n(분야 날씨는 검증 중 — 봇 진입엔 아직 안 씀)")
        except Exception as e:
            print(f"⚠️ [자금날씨] 수집 오류: {e}")
        await asyncio.sleep(60)


@bot.event
async def on_ready():
    print(f"✅ AI 비서 봇 온라인: {bot.user}")
    if not ALLOWED_USER_IDS:
        print("⚠️ KIKI_ALLOWED_USER_IDS 미설정 — 채널의 누구나 매도/정지/재시작 가능")
    # ★ kiki_briefing에 전역 변수 주입
    import kiki_briefing as _kb
    _kb.ai           = ai
    _kb.bot          = bot
    _kb.send_long    = send_long
    _kb.BOT_STATE_FILES = BOT_STATE_FILES
    _kb.CHANNEL_ID   = CHANNEL_ID
    _kb.read_state   = read_state
    _kb.write_state  = write_state
    _kb.update_state = update_state
    # ★ kiki_cmd에 전역 변수 주입
    import kiki_cmd as _kc
    _kc.ai             = ai
    _kc.bot            = bot
    _kc.BOT_STATE_FILES = BOT_STATE_FILES
    _kc.CHANNEL_ID     = CHANNEL_ID
    _kc.send_long      = send_long
    # ★ 2026-10-06: kiki_cmd 자체의 wait_cmd_result(100초)를 여기 60초 사본으로
    #   덮어써서, sbot(60초 루프) 매도 결과가 "응답 없음"으로 잘못 보이던
    #   09-03 수정이 실제로는 무효였음 — 주입하지 않는다.
    _kc.execute_command = execute_command
    _kc.DEFAULT_MODEL  = DEFAULT_MODEL
    # ★ 12-09 아라 키키 지도 메모 3: on_ready는 디스코드 재접속 때 다시 불림 — 날씨판만 가드가 있고 나머지 루프 7개는
    #   재접속마다 한 벌씩 더 떠서 알림·브리핑이 두 번씩 갈 수 있었음(리나 09-04과 같은 문제) → 처음 한 번만
    global _loops_started
    if _loops_started:
        print("ℹ️ [키키] 디스코드 재접속 — 루프는 이미 돌고 있어 다시 안 띄움")
        return
    _loops_started = True
    asyncio.ensure_future(status_listener())
    asyncio.ensure_future(auto_briefing())
    asyncio.ensure_future(hts_sync_task())
    # ★ Lv1 능동 알림자 — kiki_monitor
    init_monitor(
        bot=bot, ai=ai, channel_id=CHANNEL_ID,
        read_state_fn=read_state,
        bot_state_files=BOT_STATE_FILES,
        get_today_realized_fn=get_today_realized_all,
        get_recent_perf_fn=get_recent_performance,
        ro_connect_fn=_ro_connect,
        send_long_fn=send_long,
        default_model=DEFAULT_MODEL,
    )
    asyncio.ensure_future(proactive_danger_watcher())
    asyncio.ensure_future(proactive_watch_monitor())
    asyncio.ensure_future(proactive_insight_provider())
    asyncio.ensure_future(proactive_daily_review())
    # ★ 12-06 cbot 접음 — 업비트 점검 알림 끔(되살리려면 아래 주석 풀기)
    # asyncio.ensure_future(upbit_maintenance_watcher(bot, CHANNEL_ID))   # ★ 10-19 업비트 점검 미리/시작/끝 알림
    # ★ 12-06 대장 역할 분담 — 봇·시스템 감시(로그 감시·재시작, 합산 손실 한도, 한투 연결)와 16:00 봇 성적표는 키키가(리나에서 옮김)
    try:
        import kiki_system
        kiki_system.start(bot, CHANNEL_ID, send_long)
    except Exception as _e:
        print(f"⚠️ [키키 시스템] 시작 실패: {_e}")
    global _money_weather_started
    if not _money_weather_started:          # ★ 11-17 on_ready는 재접속 때 다시 불림 — 한 번만 띄움
        _money_weather_started = True
        asyncio.ensure_future(money_weather_collector())

    ch = bot.get_channel(CHANNEL_ID)
    if ch:
        active = get_active_bots()
        active_names = [a[0] for a in active]
        bot_status_line = []
        if "sbo2" in active_names: bot_status_line.append("📊 스윙2")
        if "sbot" in active_names: bot_status_line.append("📊 스윙")
        if "cbot" in active_names: bot_status_line.append("🪙 코인")
        if "daybot" in active_names: bot_status_line.append("⚡ 단타")
        bots_str = " | ".join(bot_status_line) if bot_status_line else "감지된 봇 없음"

        await ch.send(
            f"🤖 **영암9 AI 비서 (키키) 온라인**\n"
            f"⏰ {now_kst().strftime('%Y-%m-%d %H:%M:%S')}\n"
            f"{bots_str}\n"
            f"🦊 능동 알림: 🚨위험/⚠️주의/💡인사이트/📊일일리뷰\n"
            f"🏭 HTS 관심그룹 자동 동기화 (09:00/11:00/14:00)\n"
            "`!도움말` 로 명령어 확인"
        )


@bot.event
async def on_message(message):
    if message.author == bot.user:
        return
    if CHANNEL_ID and message.channel.id != CHANNEL_ID:
        return
    if message.author.bot:
        return
    if ALLOWED_USER_IDS and message.author.id not in ALLOWED_USER_IDS:
        return

    msg_content = message.content.strip()
    ctx         = await bot.get_context(message)
    user_id     = message.author.id

    # ── 확인 대기 응답 처리 (네/아니오) ────────────────────────
    if user_id in _pending_confirm:
        cmd, ts = _pending_confirm[user_id]
        if time.time() - ts < 30:  # 30초 내 응답
            if msg_content in ("네", "응", "ㅇ", "yes", "y", "ㅇㅇ", "고고", "해줘"):
                del _pending_confirm[user_id]
                await message.channel.send(f"✅ 실행할게요!")
                await execute_command(ctx, cmd)
                return
            elif msg_content in ("아니", "ㄴ", "취소", "no", "n", "ㄴㄴ", "됐어"):
                del _pending_confirm[user_id]
                await message.channel.send("✅ 취소했어요!")
                return
        else:
            del _pending_confirm[user_id]

    if msg_content.startswith("!"):
        # ── 명령어 직접 처리 ────────────────────────────────────
        try:
            await execute_command(ctx, msg_content)
        except Exception as e:
            await ctx.send(f"❌ 명령 실행 오류: {e}")
            print(f"⚠️ 명령 오류 [{msg_content}]: {e}")

    elif msg_content:
        # ── ★ 자연어 처리 — AI 직통
        async with message.channel.typing():
            state = read_state("sbot")
            loop  = asyncio.get_event_loop()
            try:
                reply = await asyncio.wait_for(
                    loop.run_in_executor(None, ai.interpret, msg_content, state),
                    timeout=30.0
                )
                if reply.startswith("CMD:"):
                    cmd = reply.split("\n")[0][4:].strip()
                    # ★ 2026-08-19: sbo2매도/sbo2정지가 빠져있어서 확인 없이
                    #   바로 실행되고 있었음 — 다른 봇들과 동일하게 추가.
                    # ★ "!h "(공백 포함)로 매칭 — "!hts관심"처럼 무해한 명령까지
                    #   확인절차에 걸리지 않게 구분.
                    # ★ 2026-10-06: 재시작/리스크중단/점수기준도 확인 대상에 추가 —
                    #   자연어 오해석 한 번으로 전 봇이 재시작되거나 매수가 멈췄음.
                    danger_cmds = ["!매도","!s매도","!sbo2매도","!c매도","!c전체매도",
                                   "!daybot매도",
                                   "!정지","!s정지","!sbo2정지","!c정지","!e정지",
                                   "!daybot정지",
                                   "!h ","!r ",
                                   "!재시작","!s재시작","!sbo2재시작","!c재시작",
                                   "!daybot재시작","!섹터재시작","!전체재시작",
                                   "!리스크중단","!점수기준"]
                    is_danger   = any(cmd.startswith(d) for d in danger_cmds)
                    if is_danger:
                        _pending_confirm[user_id] = (cmd, time.time())
                        await message.channel.send(f"🦊 키키: `{cmd}` 실행할까요? (네/아니오)")
                    else:
                        await execute_command(ctx, cmd)
                else:
                    await message.channel.send(f"🤖 {reply}")
            except asyncio.TimeoutError:
                await message.channel.send("🦊 키키: 잠깐 생각 중이에요. 다시 말해줘요!")
# ============================================================
# 백그라운드 태스크
# ============================================================
async def hts_sync_task():
    """평일 09:00 / 11:00 / 14:00 HTS 관심그룹 자동 동기화"""
    last_sync = {}
    SYNC_TIMES = ["0900", "1100", "1400"]

    while True:
        await asyncio.sleep(30)
        try:
            now      = now_kst()
            today    = now.strftime("%Y-%m-%d")
            now_hhmm_str = now.strftime("%H%M")

            if now.weekday() >= 5:
                continue

            ch = bot.get_channel(CHANNEL_ID)
            if not ch:
                continue

            for sync_t in SYNC_TIMES:
                key   = f"{today}_{sync_t}"
                end_t = str(int(sync_t) + 5).zfill(4)
                if key in last_sync or not (sync_t <= now_hhmm_str <= end_t):
                    continue

                last_sync[key] = True
                print(f"🔄 HTS 관심그룹 자동 동기화 ({sync_t})")

                codes   = await _fetch_kiwoom_watchlist_ws()
                summary = _sync_watchlist_to_state(codes)

                total   = summary.get("total", 0)
                added   = summary.get("added", 0)
                removed = summary.get("removed", 0)

                if total == 0:
                    await ch.send("⚠️ HTS 관심그룹 조회 실패 — API 확인 필요")
                elif added > 0 or removed > 0:
                    now_str = now.strftime("%H:%M")
                    msg = (
                        f"📋 **HTS 관심그룹 동기화** [{now_str}]\n"
                        f"총 {total}개 | ✅ 추가:{added} | ❌ 제거:{removed}"
                    )
                    await ch.send(msg)
                else:
                    print(f"📋 HTS 관심그룹 변화 없음 ({total}개 유지)")

            # 오래된 동기화 키 정리
            for k in [k for k in last_sync if not k.startswith(today)]:
                del last_sync[k]

        except Exception as e:
            print(f"⚠️ HTS 동기화 오류: {e}")


async def auto_briefing():
    """평일 08:00 모닝 / 20:00 저녁 브리핑"""
    last_morning_date = None
    last_evening_date = None

    # ★ 정확한 시간 대기 방식 — tasks.loop 스타일 (시간 윈도우 놓침 방지)
    def _next_target(hour: int, minute: int = 0) -> float:
        """다음 HH:MM KST까지 남은 초 계산"""
        now_dt  = now_kst()
        target  = now_dt.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if now_dt >= target:
            target += datetime.timedelta(days=1)
        return (target - now_dt).total_seconds()

    # ★ 시작 시 오늘 08:00~09:00 사이면 모닝 브리핑 즉시 전송 (재시작으로 놓친 경우 대비)
    _now = now_kst()
    if _now.weekday() < 5 and "0800" <= _now.strftime("%H%M") <= "0900":
        try:
            _ch = bot.get_channel(CHANNEL_ID)
            if _ch:
                _msg = await asyncio.get_event_loop().run_in_executor(None, _build_briefing_msg)
                await send_long(_ch, _msg)
                last_morning_date = _now.strftime("%Y-%m-%d")
                print("✅ 재시작 후 모닝 브리핑 즉시 전송")
        except Exception as _e:
            print(f"⚠️ 재시작 브리핑 오류: {_e}")

    # ★ 관심종목 만료 체크 전용 루프 (30초마다, 브리핑과 분리)
    async def _watchlist_expire_loop():
        while True:
            await asyncio.sleep(30)
            try:
                now   = now_kst()
                today = now.strftime("%Y-%m-%d")
                if now.weekday() >= 5:
                    continue
                ch = bot.get_channel(CHANNEL_ID)
                if not ch:
                    continue
                for bot_name in ("sbo2", "sbot"):
                    state     = read_state(bot_name)
                    watchlist = state.get("watchlist", [])
                    wl_expire = state.get("watchlist_expire", {})
                    wl_source = state.get("watchlist_source", {})
                    expired   = [
                        c for c in watchlist
                        if wl_source.get(c, "manual") == "manual"
                        and wl_expire.get(c, "9999-12-31") < today
                    ]
                    if expired:
                        for c in expired:
                            watchlist.remove(c)
                            wl_expire.pop(c, None)
                        update_state(bot_name,
                                    watchlist=watchlist,
                                    watchlist_expire=wl_expire)
                        await ch.send(f"🗑️ 관심종목 만료 제거: {', '.join(expired)}")
            except Exception as e:
                print(f"⚠️ 관심종목 만료 체크 오류: {e}")

    asyncio.ensure_future(_watchlist_expire_loop())

    # ── ★ 정확한 시간 트리거 루프 ────────────────────────
    while True:
        try:
            now   = now_kst()
            today = now.strftime("%Y-%m-%d")

            # 평일만
            if now.weekday() >= 5:
                # 다음 월요일 08:00까지 대기
                days_until_mon = (7 - now.weekday()) % 7 or 7
                target = (now + datetime.timedelta(days=days_until_mon)).replace(
                    hour=8, minute=0, second=0, microsecond=0)
                wait = (target - now).total_seconds()
                print(f"🗓️ 주말 — 다음 월요일 08:00까지 {wait/3600:.1f}h 대기")
                await asyncio.sleep(max(wait, 60))
                continue

            ch = bot.get_channel(CHANNEL_ID)

            # ── 07:30 모닝 브리핑 ─────────────────────────
            if last_morning_date != today:
                wait = _next_target(7, 30)
                if wait > 60:
                    await asyncio.sleep(min(wait - 30, 1800))
                    continue
                await asyncio.sleep(max(wait, 0))
                now = now_kst()
                if now.weekday() < 5 and ch:
                    last_morning_date = today
                    await ch.send("🌅 **모닝 브리핑 준비 중...**")
                    msg = await asyncio.get_event_loop().run_in_executor(
                        None, _build_briefing_msg)
                    await send_long(ch, msg)
                    print(f"✅ 모닝 브리핑 전송 {today}")
                continue

            # ── 20:00 저녁 브리핑 ─────────────────────────
            if last_evening_date != today:
                wait = _next_target(20, 0)
                if wait > 60:
                    await asyncio.sleep(min(wait - 30, 1800))
                    continue
                await asyncio.sleep(max(wait, 0))
                now = now_kst()
                if now.weekday() < 5 and ch:
                    last_evening_date = today
                    await ch.send("🌆 **저녁 브리핑 준비 중...**")
                    msg = await asyncio.get_event_loop().run_in_executor(
                        None, _build_evening_briefing_msg)
                    await send_long(ch, msg)
                    print(f"✅ 저녁 브리핑 전송 {today}")
                continue

            # 두 브리핑 모두 완료 → 내일 07:30까지 대기
            if last_morning_date == today and last_evening_date == today:
                wait = _next_target(7, 30)
                print(f"📌 오늘 브리핑 완료 — 내일 07:30까지 {wait/3600:.1f}h 대기")
                await asyncio.sleep(max(wait, 60))

        except Exception as e:
            print(f"⚠️ 브리핑 오류: {e}")
            await asyncio.sleep(60)


async def status_listener():
    """10초마다 손익 변동 감지 — 단타/스윙/코인"""
    last_stock_profit = None
    last_swing_profit = None
    last_coin_profit  = None

    while True:
        await asyncio.sleep(10)
        try:
            ch = bot.get_channel(CHANNEL_ID)
            if not ch:
                continue

            # ★ 2026-10-06: 여기 같은 sbot 손익을 "[단타]" 라벨로 한 번 더
            #   알리던 블록이 있어(nbot 폐기 때 sbot으로 바꿔치기된 잔재) 스윙
            #   손익 변동이 [단타]/[스윙] 두 번씩 중복으로 나갔음 — 제거.

            # 스윙봇
            sstate  = read_state("sbot")
            sstatus = sstate.get("last_status")
            if sstatus:
                sprofit = sstatus.get("total_profit", 0)
                if (last_swing_profit is not None
                        and abs(sprofit - last_swing_profit) > 10000):
                    diff = sprofit - last_swing_profit
                    await ch.send(
                        f"💹 [스윙] 손익 변동: {last_swing_profit:+,}원 → "
                        f"{sprofit:+,}원 ({diff:+,}원)"
                    )
                last_swing_profit = sprofit

            # 코인봇
            cstate  = read_state("cbot")
            cstatus = cstate.get("last_status")
            if cstatus:
                cprofit = cstatus.get("total_profit", 0)
                if (last_coin_profit is not None
                        and abs(cprofit - last_coin_profit) > 3000):
                    diff = cprofit - last_coin_profit
                    await ch.send(
                        f"🪙 [코인] 손익 변동: {last_coin_profit:+,}원 → "
                        f"{cprofit:+,}원 ({diff:+,}원)"
                    )
                last_coin_profit = cprofit

        except Exception as e:
            print(f"⚠️ status_listener 예외: {e}")   # ★ 11-13 (리뷰 5번) 조용히 삼키지 않고 로그는 남김


# ============================================================
# ★ Lv1 능동 알림자 — kiki_monitor.py 로 분리
# ============================================================
# status_listener, proactive_danger_watcher, proactive_watch_monitor,
# proactive_insight_provider, proactive_daily_review
# → kiki_monitor.py 참조


# ============================================================
# 진입점
# ============================================================
if __name__ == "__main__":
    if not BOT_TOKEN:
        print("❌ DISCORD_BOT_TOKEN 환경변수가 없어요!")
        exit(1)
    if not CHANNEL_ID:
        print("❌ DISCORD_CHANNEL_ID 환경변수가 없어요!")
        exit(1)

    print("🤖 영암9 AI 비서 (키키) 시작...")
    print("📈 단타봇 | 📊 스윙봇 | 🪙 코인봇 연동")
    print("🦊 Lv1 능동 알림: 위험/주의/인사이트/일일리뷰")
    print("🏭 HTS 관심그룹 자동 동기화: 09:00 / 11:00 / 14:00")
    print("🌅 모닝 브리핑: 08:00 | 🌆 저녁 브리핑: 20:00")
    bot.run(BOT_TOKEN)
