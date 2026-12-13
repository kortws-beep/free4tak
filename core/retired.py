"""
retired.py — 은퇴 봇(cbot·sbo2) 기록 파일 위치 (2026-12-13, 보관 2단계)
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
cbot(12-06 접음)·sbo2(09-29 sbot에 통합) 매매 기록 DB와 상태 파일을 저장소 밖 보관 폴더로 옮겼다.
지난 성적을 보는 곳(!c성과·!전체성과·성과표·엔진 대항전)은 여기 hist()로 보관 폴더를 읽는다.
살아 있는 봇 화면·명령(키키 상태·브리핑·장부 동기화)은 은퇴 봇을 아예 안 읽는다.
되살리는 법: docs/RETIRED.md.
"""
import os

_BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ARCHIVE = os.path.expanduser("~/k-bot/archive_retired_bots_20261206/data")

# 저장소 안 옛 경로 → 보관 폴더 안 파일 이름
FILES = {
    "cbot_trade_history.db": "cbot_trade_history.db",
    "cbot_ai_cache.db": "cbot_ai_cache.db",
    "coin_price_ticks.db": "coin_price_ticks.db",
    "cbot_state.json": "cbot_state.json",
    "lina_bot/sbo2_trades.db": "sbo2_trades.db",
    "lina_bot/sbo2_trade_history.db": "sbo2_trade_history.db",
    "lina_bot/sbo2_state.json": "sbo2_state.json",
}


def hist(rel: str) -> str:
    """은퇴 봇 기록 파일 경로 — 보관 폴더에 있으면 거기, 아직 안 옮겼으면 저장소 안 옛 자리."""
    rel = rel.replace(os.sep, "/")
    name = FILES.get(rel, os.path.basename(rel))
    p = os.path.join(ARCHIVE, name)
    return p if os.path.exists(p) else os.path.join(_BASE, rel)
