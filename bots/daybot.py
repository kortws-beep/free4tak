"""
daybot.py — 영암9 단타봇 (회전매매, 최대 3일 보유)
================================================================
[이 파일이 하는 일 — 비개발자용 설명]

sbot/sbo2(스윙, 며칠~1주일 보유)보다는 짧고, 순수 당일청산보다는
여유있게 — daybot은 짧은 호흡의 회전매매 봇입니다.
- 대상: 키움 조건검색 3개(주도주검색식3/단타000/3개월수급 당일주도주)
  중 2개 이상 겹친 종목 우선. ★ 2026-10-02 대장 지정 — 겹침이 없으면
  주도주검색식3 단독만 매수("시장 관심을 받는 중"이라는 근거), 단타000/
  3개월수급 당일주도주 단독 히트는 더 이상 단독으로는 매수 안 함(겹침에
  포함되면 당연히 매수) — 단독히트 edge가 약하다는 정황 확인 후 보수화
  ★ 2026-10-05: "090930타점 시가이탈 오전중저가이탈"을 "3개월수급
  당일주도주"(3~6개월 전 거래 마른 소외주가 최근 3개월 내 2000억+
  수급유입 후 오늘 아침 무릎자리 2차 시세 포착용, 대장 신규 설계)로 교체.
- 매수조건: 위 조건검색 통과 + 당일 등락률(09:40 이전 "1차"는 3~8%,
  이후 "2차"는 0~15%) + 호가창 매도잔량이 매수잔량의 3배 이상
  ("눌린 스프링")일 때만 매수 진행. 익절(트레일링)은 1차/2차 구분 없음
- 매수금액: 1종목당 100만원(★ 2026-10-02 대장 지정 — 승률 50%+ 달성하면
  150만원으로 재상향 검토), 기본 3종목 동시보유(매수가능금액 50만원+면
  4번째 보너스슬롯)
- 매도기준: 손절 -3.5% 고정, 익절은 +2.5% 도달시 즉시매도 대신 트레일링
  스탑 전환(급등주는 10%+ 가는 경우가 많아서) — 고점 대비 -2% 밀리면 매도
- 매매시간: 08:00(프리장)~19:30(매수마감), 포지션 감시는 19:50까지
- 보유기간: ★ 2026-10-02 대장 지정 — 당일 EOD 강제청산 폐지("가랑비에
  옷 젖는다" — 하루만에 강제로 끊어내다 매일 조금씩 손실이 쌓이는 패턴
  확인). 트레일링(+2.5%) 진입 전까지는 최대 3영업일 보유 후
  손익 무관 강제청산, 트레일링 진입 후(이미 수익중)는 기한 없이
  트레일링 로직에만 맡김(수익나는 종목을 날짜 때문에 억지로 끊지 않음)

[아키텍처 — 키움 스크리닝 + KIS 실행 하이브리드]
키움은 조건검색(스크리닝) 전용으로만 사용 — 주문/체결통보 기능이
전혀 없어(조사로 확인됨) 매수/매도/실시간감시는 전부 KIS(한투)로 한다.
실행계좌는 sbo2가 쓰던 계좌(무접미사 KIS_* 환경변수)를 재사용 —
이 계좌엔 매도 안 한 대원전선(006340)이 그대로 남아있으니 daybot은
이 종목을 절대 건드리지 않는다(자기가 산 종목만 self.positions로
추적, 계좌 전체 보유종목과 절대 혼동 금지).

[모듈 구조]
  daybot.py        ← 메인 루프 (이 파일)
  kis_api.py       ← 한투 API (매수/매도/취소, sbot과 동일 모듈)
  kis_websocket.py ← 실시간 체결통보(H0STCNI0)+체결가(H0STCNT0, 신규)
  kiwoom_api.py    ← 조건검색 전용(get_condition_codes)
  daybot_db.py     ← 매매이력 DB
  common_utils.py  ← 공통 헬퍼
================================================================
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
import asyncio
import pathlib
import datetime
import threading
import sqlite3
from dotenv import load_dotenv

HB_FILE = "/tmp/hb_daybot"

from common_utils import (
    now_hhmm, now_hms, today_str, is_weekend,
    read_state, update_state,
)
from kis_api import KisAPI
from kis_websocket import KisWebSocket
from kiwoom_api import KiwoomAPI
from notifier import Notifier
from daybot_db import DayTradeDB, log_kiwoom_hits, python_scan_hits
import market_regime   # ★ 2026-10-08 시장 국면(20일선 위 종목 비율)
import dip_leader      # ★ 2026-10-30 음봉 엔진(지수 급락일 중기 주도주 급락 매수)
from sector_gate import SectorGate   # ★ 2026-10-30 하락장 슬롯 '주도 섹터 안 종목만'
import event_sector   # ★ 2026-11-04 이벤트 섹터 엔진(MTN 아침 1섹터 · 지수 -2% 날 강반등 1종목)
import buyback_signal  # ★ 2026-11-07 자사주 엔진(주주가치 목적·상장주식 1%↑ 자사주 취득 공시 → 5거래일 보유)
import swing_pick      # ★ 2026-12-03 단기 스윙 엔진(고무공·반도체·반작용 후보 → 리나 일반 규칙, 최대 7거래일)
import seed_ladder     # ★ 2026-12-05 시드 계단(100만 단위 터치 → 종목당 금액 올림)
# ★ 12-03 대장 "봇으로 당일 단타는 순간 종합 판단이 어려워 — 단기 스윙으로, 지금 들고 있는 슬롯이 비면 채워지게":
#   옛 엔진(조건검색 일반 매수·음봉·이벤트 섹터) 신규매수 끔(보유분 매도 규칙은 그대로) — 자사주 엔진(6전 6승)은 유지.
#   되돌리려면 .env DAYBOT_OLD_ENGINES=1
load_dotenv(_os.path.join(_BASE, ".env"))
OLD_ENGINES = os.getenv("DAYBOT_OLD_ENGINES", "0").strip() == "1"   # ★ 12-08 아라 B-3: .env 읽은 뒤에

# ★ 2026-10-03 대장 지정 — "2번째 매수부터는 섹터교체로 새로 뜬 대장주를
#   빠르게 잡아야" 설계과제(10-01) 구현. intelligence/sector_monitor.py의
#   detect_baton_touch()를 재사용(market_concentration.py/day_trade_scout.py
#   와 동일 패턴) — 키움 API를 전혀 안 쓰고 sector_monitor가 이미 수집해둔
#   KIS 기반 데이터만 읽으므로 daybot 자체 조건검색 부담과 무관.
try:
    import sqlite3 as _sqlite3
    from sector_monitor import detect_baton_touch as _detect_baton_touch
    from sector_monitor import DB_PATH as _SECTOR_DB_PATH
except Exception:
    _detect_baton_touch = None
    _SECTOR_DB_PATH = None

try:
    from master_db import (
        record_trade    as _master_record,
        upsert_position as _master_upsert,
        remove_position as _master_remove,
        get_all_positions,
    )
except Exception:
    _master_record = None
    _master_upsert = None
    _master_remove = None
    get_all_positions = None
    print("⚠️ master_db 없음 → 크로스보유가드/대시보드 연동 비활성")


# ============================================================
# 상수
# ============================================================
BOT_STATE_FILE = "daybot_state.json"

BASE_MAX_POSITIONS = 4                # ★ 2026-10-02 대장 지정(2→3) — 종목당 매수금액을   # ★ 12-25 매수 터널(대장): 5칸 = 일반 4 + 자사주 1(잉여 +1은 터널이) — 예전 3
                                       # 낮추는 대신 슬롯 수를 늘려 분산
# ★ 2026-10-01 대장 지정 — 매수가능금액이 이 이상이면 4번째 보너스슬롯
#   오픈(sbot/sbo2의 BONUS_SLOT_MIN_CASH와 동일 컨셉 — 여유자금 놀리지
#   않기). MAX_POSITIONS는 보너스 포함 상한값 — 메인루프의 "스캔을
#   시작할지" 판단에 쓰고, 실제 슬롯이 몇 개까지 열리는지는 매 스캔 시점
#   _run_candidate_scan_and_maybe_buy()가 실시간 잔고로 다시 판단한다.
BONUS_SLOT_MIN_CASH = 500_000
MAX_POSITIONS = BASE_MAX_POSITIONS + 1
# ★ 2026-12-05 대장 — 시드 기준 300만 → 400만(cbot 접은 돈 100만 추가): "1종목당 진입가를 높일 생각". 스윙 3슬롯 × 115만
#   + 자사주 엔진 50만 = 395만. 400만 되면 올리든지 수익 빼든지(대장). 돈 들어오기 전엔 마지막 슬롯 규칙으로 남은 현금만큼만 삼.
SEED_BASE = 4_000_000
BUY_AMT_PER_SLOT = 1_150_000          # (예전) ★ 2026-10-02 대장 지정(150만→100만) — 손실이 계속
                                       # 쌓이는 걸 보고 종목당 금액을 낮춰 리스크 축소. 승률
                                       # 50%+ 달성하면 150만으로 재상향 검토(대장 명시).
                                       # 부족하면 kis_api.buy()가 자체적으로 최소1주까지 축소시도.
# ★ 2026-10-06 대장 지정 — 1차매수가 목표금액(BUY_AMT_PER_SLOT)을 다
#   못 채우고 끝나는 경우(가용현금 부족/고가종목 호가단위 때문), 가격이
#   매수가 대비 오르지 않았으면(동일가 또는 이하) 부족분을 재매수해서
#   최대한 채운다. "비싼 가격에 추격매수"는 하지 않음(물타기/추격 둘다
#   아닌 "그대로거나 싸면만" 원칙).
AMOUNT_TOPUP_MIN_FILL_RATIO = 0.7     # 목표금액의 70% 미만이면 "미달"로 간주
# ★ 2026-10-06 대장 지정 — 마지막 슬롯은 다음 슬롯을 위해 현금을 아낄
#   이유가 없으니, 목표금액(100만원) 캡 없이 가용현금 최대까지 매수.
TAKE_PROFIT_PCT  = 5.0                # 트레일링 시작(2026-10-12 대장: 2.5→5, 손절 -3.5%에 비해 작았음)
STOP_LOSS_PCT    = -3.5               # 손절 -3~4% 중간값
# ★ 2026-09-29 밤 대장 지정 — 급등주 특성상 오르면 10%+ 가는 경우가
#   많아서, +2.5% 도달해도 바로 전량매도하지 말고 트레일링스탑으로
#   전환해서 더 큰 상승을 노림. 손절(-3.5%)은 트레일링 전환 전까지만
#   유효 — 일단 +2.5%를 찍고 나면 트레일링(고점대비 하락폭)만으로 매도
#   판단(원 손절선은 그 시점부터 현재가보다 한참 아래라 실질적으로
#   트레일링이 항상 더 타이트해서 자연스럽게 대체됨).
TRAILING_STOP_PCT = 2.0                # 고점 대비 이만큼 밀리면 매도("여유있게")
# ★ 2026-10-03 대장 지정 — 고점이 2.5~4.5% 구간일 때 2.0% 트레일링을
#   그대로 쓰면 2.5%에서 꺾이는 경우 수수료 공제 후 거의 본전(+0.27%)이
#   되는 문제가 있어, 이 구간만 트레일링폭을 좁혀(1.5%) 최소 수익을
#   확보하고, 4.5%를 넘는 급등주는 기존(2.0%)대로 여유를 준다.
TRAILING_STOP_PCT_TIGHT  = 1.5          # 고점 변동률 2.5~4.5% 구간 전용(타이트)
TRAILING_STOP_WIDEN_PCT  = 4.5          # 고점 변동률이 이 초과면 TRAILING_STOP_PCT(2.0%) 적용
MIN_LOCKED_PROFIT_PCT    = 1.0          # 트레일링 매도가의 최소 보장 수익률(세전, 하한선)
# ★ 2026-10-12 대장 결정 — +5% 도달 때 30%는 바로 팔아 최소 수익 확보(sbot·cbot과 같이),
#   나머지는 트레일링. 트레일링 시작도 +5%로 통일(TAKE_PROFIT_PCT). 그래서 고점이 늘 4.5%
#   초과라 실제 트레일 폭은 TRAILING_STOP_PCT(2.0%) — TIGHT(1.5%) 구간은 사실상 안 씀.
#   30%가 1주 미만이거나 팔고 남는 게 없으면 건너뜀.
FIRST_TP_RATIO           = 0.30
FIRST_TP_PCT             = TAKE_PROFIT_PCT

# ★ 2026-09-29 대장 지정 — 한투 애프터마켓 개편(09-14, 20시까지 정규장과
#   동일 실시간매칭) 반영해 포지션 감시/청산 시간대를 08:00(프리장)~19:50까지 확장.
#   kis_api.py의 buy()/sell()이 08:00~09:00 구간은 ORD_DVSN=62(시간외단일가),
#   09:00~20:00은 00/01(정규장)로 이미 내부 분기하므로 daybot은 신경쓸 필요 없음.
SESSION_START    = "0800"             # 이 시간대 밖이면 루프 자체를 idle
SESSION_END      = "1950"
# ★ 2026-10-01 대장 확인 — 프리장/애프터장엔 쓸만한 실시간 후보소스가
#   없음(키움 조건검색은 정규장 데이터 기준이라 장외 시간엔 전부 응답
#   타임아웃만 발생 — 아래 SCAN_END_TIME 코멘트 참고). 유일한 장외 후보
#   소스인 유튜브 라이브 모니터는 daybot이 아닌 sbo2쪽에 연동돼 있어
#   당장은 쓸 수 없음. 그래서 신규매수는 정규장(09:00~15:30)에만 하고,
#   보유종목 감시/청산(손절·익절·수동매도감지·EOD청산)만 프리장~애프터장
#   전체(08:00~19:50, SESSION_START~SESSION_END)로 확장해둔다.
BUY_START_TIME   = "0900"
BUY_END_TIME     = "1930"             # 19:30 이후 신규매수 중단 — EOD청산 전 버퍼(SCAN_END_TIME이 더 일찍 막아 사실상 도달 안 함)
# ★ 2026-10-01 대장 확인 — 키움 조건검색은 정규장(09:00~15:30) 데이터 기준이라
#   장마감 후엔 서버가 응답을 안 줌(전부 타임아웃). 애프터장(15:30~19:30)에
#   신규후보 스캔을 계속 돌려봐야 3개조건×최대3회×65초만 허비하므로 후보
#   스캔 자체를 정규장 마감 시각에 멈춘다. 보유종목 감시/EOD청산/수동매도감지는
#   무관 — 계속 돈다.
SCAN_END_TIME    = "1530"
# ★ 2026-10-08 대장 결정(분봉 재현 백테스트 daybot_replay.py): 09:40 이후 신호는 어느
#   시간대·어느 매도규칙으로도 손실(PF 0.29~0.47), 09:00~09:40만 슬롯 3개 기준 플러스
#   (13건 승률 85%) — 신규매수는 09:40까지만, 그 뒤엔 보유종목 매도만 본다.
#   되돌리려면 .env에 DAYBOT_NEW_BUY_END=1530
# ★ 2026-10-30 대장 결정 — "단타는 회전율, 09:40 제한 풀어야" → 15:20(정규장 끝까지). 대신 하락장 슬롯은 주도 섹터 필터.
NEW_BUY_END_TIME = os.getenv("DAYBOT_NEW_BUY_END", "1520").strip() or "1520"
# ★ 2026-10-08 대장 결정(스윙 백테스트 시장 국면별): 전 종목 중 20일선 위 비율이 50% 미만인
#   장에선 추격매수가 본전~손실 → 그런 날은 매수금 절반(멈추면 기회까지 놓쳐서 절반으로).
#   끄려면 .env에 DAYBOT_WEAK_MARKET_RATIO=1
WEAK_MARKET_RATIO = float(os.getenv("DAYBOT_WEAK_MARKET_RATIO", "0.5") or 0.5)
# ★ 2026-10-19 대장 결정(SCENARIOS 6-1): 검색식 신호 전부·타점 조정·매도규칙 45개·섹터 눌림까지 하락장 2주 내내 마이너스,
#   daybot 하락장 PF 0.40(산 날 기준) → sbot처럼 전날 국면 35% 미만이면 신규매수 쉬기. 후보는 '하락장쉬기'로 계속 기록
#   (상승장 오면 다시 검증용), 보유분 매도는 그대로. 끄려면 .env에 DAYBOT_PAUSE_BELOW=0
PAUSE_BELOW_PCT = float(os.getenv("DAYBOT_PAUSE_BELOW", "35") or 0)
# ★ 2026-10-26 대장 결정 — 너무 오래 쉬면 버그도 못 찾고 실전 데이터도 안 쌓임 → 하락장에도 1슬롯 50만은 봇이 운영.
#   daybot 보유가 DOWN_SLOTS 미만일 때만 신규매수(들고 넘어간 종목 있으면 그날은 안 삼), 매수금은 DOWN_AMOUNT 고정.
#   완전히 쉬려면 .env에 DAYBOT_DOWN_SLOTS=0
DOWN_SLOTS = int(os.getenv("DAYBOT_DOWN_SLOTS", "1") or 0)
# ★ 2026-11-06 대장 — 일반 엔진 후보 시총 하한(억원, 0이면 끔). 음봉·이벤트 엔진은 따로(이미 거래대금·대장 기준).
MIN_CAP_EOK = float(os.getenv("DAYBOT_MIN_CAP_EOK", "10000") or 0)
DOWN_AMOUNT = int(os.getenv("DAYBOT_DOWN_AMOUNT", "0") or 0) or BUY_AMT_PER_SLOT // 2   # ★ 12-05 한 슬롯의 절반(115만→57.5만)
# ★ 2026-10-30 12:3x 대장 결정 — "슬롯이 있었으면 하나 들어가서 기다려보면 되지"(HMM이 하락장 슬롯을 쓰는 동안 지수 반등 신호를 놓침)
#   → 음봉 엔진 전용 슬롯(대장이 시드 51만 추가). 양봉 엔진(하락장·정상장 슬롯) 수와 따로 셈, 국면과 상관없이 지수 -2% 날 작동.
DIP_SLOTS = int(os.getenv("DAYBOT_DIP_SLOTS", "1") or 0)
DIP_AMOUNT = int(os.getenv("DAYBOT_DIP_AMOUNT", "500000") or 500000)
# ★ 2026-10-12 대장 결정 — 시드 300만 기준 일손실 한도 -15만(5%). 오늘 실현손익이 이 아래면
#   그날 신규매수만 멈춤(보유 종목 손절·트레일링은 계속), 다음 날 자동 해제. 너무 작게 잡으면
#   민감하게 멈춰 기회를 놓친다는 대장 판단으로 5%.
DAILY_LOSS_LIMIT = int(os.getenv("DAYBOT_DAILY_LOSS_LIMIT", "0") or 0) or -SEED_BASE * 5 // 100   # ★ 12-05 시드 400만의 5% = -20만
# ★ 2026-10-08 대장 지정 — "정규장에서만 처리하자." 장종료동시마감(15:20~15:30,
#   시장가 주문이 '129 주문불가시간'으로 거부됨)과 애프터마켓(AFTERHOURS_ORD_DVSN
#   코드가 실거래로 거부되는 걸 확인 — LG에너지솔루션 손절 10회 연속 실패)
#   둘 다 지금 당장은 안정적으로 매도가 안 되므로, 이 구간엔 매도 시도 자체를
#   보류하고 다음 정규장 재개까지 기다린다(API에 계속 거부당하며 재시도 스팸
#   내는 것보다 안전 — 당일청산 원칙보다 주문 안정성 우선).
REGULAR_SELL_END_TIME = "1520"
# ★ 2026-11-04 대장 "그거도 풀어 — 그때 방법을 못 찾아서 막아둔 거니까": 애프터장(15:30~20:00)·프리장(08:00~08:50)은
#   이제 NXT 지정가로 매도됨(kis_api.order_exchange, HMM 프리장 실매도 확인). 막는 건 장종료동시호가(15:20~15:30)와 장 밖뿐.
AFTER_SELL_START, AFTER_SELL_END = "1530", "2000"


def sell_closed(hhmm: str) -> bool:
    """지금 매도 주문을 보류할 시간인가 — 15:20~15:30 동시호가(시장가 거부), 08:50~09:00·20:00~08:00 주문 안 받음.
    (★ 11-27부터 1차익절 30%도 프리장·애프터장에서 나감)"""
    return (REGULAR_SELL_END_TIME <= hhmm < AFTER_SELL_START) or hhmm >= AFTER_SELL_END or hhmm < "0800" \
        or "0850" <= hhmm < "0900"
# ★ 2026-10-02 대장 지정 — 당일 EOD 강제청산 폐지, 대신 "트레일링
#   미진입(아직 +2.5% 못 찍은) 상태로 3영업일 지나면 손익 무관 강제청산"
#   으로 교체("가랑비에 옷 젖는다" — 매일 EOD에 억지로 끊다 손실만
#   누적되던 패턴 확인). 이미 트레일링 진입(수익중)인 종목은 기한
#   없음 — 날짜 때문에 수익나는 포지션을 억지로 끊지 않는다.
#   ★ 대장 재지적(달력일 아니고 영업일이어야 함) — 포지션별로 날짜를
#   빼는 대신, 메인루프의 일일초기화(새 날 감지, 주말/휴장일이면 그
#   지점 자체에 도달 못 함)에 맞춰 보유중인 포지션마다 held_trading_days
#   를 매 실제 거래일마다 +1씩 올리는 방식으로 구현(아래 _do_buy/
#   run() 참고) — 주말·휴장일은 그 자리(continue)에서 걸러져 자동으로
#   카운트에서 빠짐, 별도 거래소 캘린더 조회 불필요.
HOLD_DAYS_LIMIT = 3

HOGA_ASK_BID_RATIO_MIN = 3.0          # ★ 대장 지정 — 매도잔량이 매수잔량의 3배 이상("눌린
                                       #   스프링", core/kis_api.py:get_hoga() 자체 docstring
                                       #   표현)일 때만 매수 진행. 미달이면 스킵.
# ★ 2026-10-01 대장 지정 — 대장의 실제 수동단타 기준 재정의: 09:40
#   이전("1차") 진입은 등락률 3~8% 구간만, 09:40 이후("2차") 진입은
#   더 넓은 0~15% 구간 허용(1차는 막 확인된 초입 모멘텀, 2차는 이미
#   어느정도 오른 종목도 받아들임 — 단, 익절은 1차/2차 구분 없이 기존
#   트레일링스탑 그대로: "간댕이가 작아서 짧게 먹고 나오는" 대장 본인의
#   수동매매 습관을 봇에 그대로 옮기지 말고, 10~20%까지 가는 건 끝까지
#   타게 둔다는 명시적 결정).
EARLY_ENTRY_CUTOFF_TIME = "0940"
EARLY_MIN_CHANGE_PCT = 3.0
# ★ 10-22 대장: 090930타점은 시가를 깼다가 막 다시 넘은 순간이라 등락률이 '시가 갭'만큼만 — "지켜보니 다 +1%대로 뜬다"
#   → 090930 태그가 붙은 후보만 09:40 전 하한 3% → 1% (상한은 공통 — 10-26부터 15%)
EARLY_MIN_CHANGE_PCT_0909 = 1.0
# ★ 2026-10-26 대장 결정 — 8% → 15%: daybot은 +2.5%부터 수익이라 강한 종목은 8~10%에서 잡아도 먹을 범위가 남음.
#   10-06~26 후보 157건 검증 +2.5% 먼저 닿음: 3~8% 47% · 8~12% 62% · 12~20% 69%(앞뒤 절반 모두), 20%↑는 약함 → 대장 "20%는 과하다, 15%"
EARLY_MAX_CHANGE_PCT = 15.0
LATE_MAX_CHANGE_PCT  = 15.0

SCAN_INTERVAL_SEC = 240               # 조건검색 풀사이클(3개조건) 주기 — 65초 재시도
                                       # 백오프까지 감안한 안전마진(core/kiwoom_api.py 참고)
LOOP_SLEEP_SEC     = 5                # 포지션감시/EOD체크용 빠른 루프 틱
PENDING_ORDER_TIMEOUT_SEC = 30        # 미체결 주문 취소 판단 기준(daybot 5초루프 기준 조정값)
# ★ 2026-10-02 대장 지정(20만→50만) — 손절이 반복돼 매수가능금액이
#   BUY_AMT_PER_SLOT(100만원)에 못 미치더라도, 50만원 이상만 남아있으면
#   그 금액 그대로 매수 진행(_do_buy()의 `min(BUY_AMT_PER_SLOT, psbl_cash)`
#   가 이미 부족분만큼 축소해서 사므로 이 상수는 "너무 작은 금액으로
#   사버리는 걸 막는 하한선" 역할). 이 밑이면 해당 매수 시도만 스킵
#   (스캔 자체를 멈추진 않음 — 다른 후보/다음 스캔주기는 계속 돈다).
MIN_ANALYSIS_CASH  = 500_000
# ★ 2026-11-11 대장 — "마지막 슬롯은 20만 이상이면 전액" 규칙이 하락장 1슬롯·전용 엔진 슬롯(음봉·이벤트·자사주)엔
#   안 걸려 있었음 → 11-10·11-11 주문가능 46만이라 50만 하한에 막혀 조건 통과 종목(SDI·코리아써키트 등)을 조용히 못 삼.
#   마지막 슬롯(하락장 1슬롯·고정금액 엔진 슬롯 포함)은 20만 이상이면 있는 만큼 산다.
LAST_SLOT_MIN_CASH = 200_000
RELEASE_WINDOW_MIN = 60        # ★ 12-08 대장: 날씨 해제 뒤 스윙 매수 창(분)
BUY_ROUND_OVER = 0.30          # ★ 12-08 대장: 주 수는 목표 금액에 가장 가까운 쪽(반올림), 목표 초과는 30%까지

# ★ 2026-10-01 대장 지정 — 대장이 daybot 보유종목을 HTS/MTS로 직접 매도할
#   계획이라("서진하고 대원은 내가 프리장에서 팔면 팔거야") sbot의 수동매도
#   감지 패턴을 이식. REST로 실계좌와 대조(매루프 5초마다 하면 API 낭비).
#   매수직후엔 get_current_positions()의 60초 캐시(core/kis_api.py) 때문에
#   실계좌에 아직 안 잡혀 수동매도로 오판할 수 있어 매수 후 이 시간 동안은
#   검사 제외(sbot의 BUY_SYNC_GUARD_SEC와 동일 취지).
#   ★ 2026-10-01 실거래 중 "초당 거래건수 초과"(잔고조회 API) 발생 —
#   60초 주기가 get_current_positions()의 60초 캐시 경계와 거의 맞물려
#   매번 실제 API를 때리고 있었고, 대장의 동시 HTS/MTS 수동거래까지
#   겹치면 같은 계좌의 초당 한도를 넘기기 쉬움(대장 지적 — "여유를
#   줘야하지 않을까"). 120초로 늘려 호출 빈도 자체를 줄임.
MANUAL_SELL_CHECK_INTERVAL_SEC = 120
BUY_SYNC_GUARD_SEC = 90

# ★ 2026-10-06 — "주문 접수 ≠ 체결" 대응. 매도주문이 접수되면 일단
#   메모리 포지션에서는 빼되(같은 신호로 매5초 중복매도 방지), 장부(DB/
#   master_db) 반영은 이 시간 뒤 실계좌 잔고로 체결을 확인한 다음에 한다.
#   잔고에 그대로 남아있으면(애프터장 지정가 미체결 등) 다시 감시 대상으로
#   되살리고 critical 알림. 미체결 매수 취소 후의 부분체결 확인도 같은 창을 씀.
SELL_VERIFY_SEC            = 90
# ★ 2026-10-06 — 주말/휴장 대기를 300초로 자면 워치독 기준(300초 무갱신)과
#   딱 맞물려 가끔 재시작당함 — 하트비트가 기준보다 충분히 자주 찍히게.
HOLIDAY_SLEEP_SEC          = 60
RECONCILE_MIN_INTERVAL_SEC = 30    # 검증 대기건이 있을 때 잔고 재조회 최소 간격
SELL_FAIL_RETRY_SEC        = 60    # 매도 거부 후 같은 종목 재시도 대기(5초마다 주문 폭주 방지)
EMPTY_BALANCE_TRUST_AFTER  = 3     # 보유중인데 잔고가 {}로 오면 API오류로 보고, 연속 N회째부터만 믿음

# ★ 2026-10-01 대장 지적 — "장개장직후 종목찾기"가 아니라 "090930타점
#   시가이탈 오전중저가이탈"이 맞는 검색식이었음(실제 수동단타에서 쓰던
#   조건). use_keywords는 부분일치라 조건식 이름 전체를 안 써도 되지만,
#   이 밑 _rank_candidates()에서 code_multi_tag_map에 기록되는 값은
#   매칭된 조건식의 전체 이름이라 그쪽은 전체 이름으로 비교해야 함.
# ★ 2026-10-05 대장 지정 — "090930타점 시가이탈 오전중저가이탈"을
#   "3개월수급 당일주도주"로 교체(대장이 새로 설계한 검색식 — 3~6개월
#   전 거래 마른 소외주가 최근 3개월 내 2000억+ 수급유입 후 오늘 아침
#   무릎자리(3~12%)에서 2차 시세 시작하는 종목 포착용).
# ★ 2026-10-22 대장: "3개월수급 당일주도주 대신 090930으로 시작 — 한 번도 검색된 적 없으니"(10-06~10-21 후보 0건 확인).
#   090930타점 단독 히트는 단타000과 같은 맨 아래 순위(tier4), 다른 검색식과 겹치면 1순위(겹침). (10-26: 단독 3개 동일 순위로) 3개월수급 전용 규칙
#   (12시 마감·매집/설거지 필터)은 그 태그가 없으니 자동으로 안 걸림.
COND_0909 = "090930타점 시가이탈 오전중저가이탈"
CONDITION_KEYWORDS = ["주도주검색식3", "단타000", COND_0909]
def early_min_change(tags: set) -> float:
    """09:40 전 등락률 하한 — 090930 태그가 있으면 1%, 아니면 3%."""
    return EARLY_MIN_CHANGE_PCT_0909 if COND_0909 in tags else EARLY_MIN_CHANGE_PCT


# 파이썬판이 없는 검색식 — DAYBOT_SCAN_SOURCE=python이어도 이것만 키움에 물어봄(키움 검색식별 1분 재조회 제한 → 2분 간격)
KIWOOM_ONLY_KEYWORDS = [COND_0909]
KIWOOM_ONLY_INTERVAL_SEC = 115
# ★ 2026-10-29 대장: 키움 090930을 매분 :04초에 묻고 있었음 → 조건 D(지금 1분봉 거래대금 1억)·E(거래량)가
#   막 생긴 4초짜리 봉으로 판정돼 거의 항상 0개(10-29 동양고속·프로티나: HTS엔 떴는데 봇은 0개).
#   1분봉이 거의 다 찬 매분 45~59초에만 물어봄(간격 115초 = 키움 1분 재조회 제한 + 루프 5초 틱 여유).
KIWOOM_ONLY_MIN_SEC = 45
# ★ 2026-10-07: 후보 소스 — 키움 조건검색 타임아웃이 잦아 파이썬판(리나가 계산·기록) 사용 준비.
#   kiwoom   : 지금처럼 키움만 (기본값 — 대장이 대조 결과 보고 전환 결정)
#   fallback : 키움 우선, 타임아웃 난 검색식만 파이썬판으로 채움
#   union    : 키움 + 파이썬판 합침
#   python   : 파이썬판만(키움 미사용)
#   .env에 DAYBOT_SCAN_SOURCE=fallback 처럼 넣고 bot restart daybot.
SCAN_SOURCE = os.getenv("DAYBOT_SCAN_SOURCE", "kiwoom").strip().lower()
# 키움 미사용(python)이면 4분 간격(키움 검색식별 1분 재조회 제한·재시도 대비)이 필요 없음 —
#   파이썬판은 리나가 1~3분마다 갱신하므로 1분마다 확인해 진입 지연을 줄인다(2026-10-08).
if SCAN_SOURCE == "python":
    SCAN_INTERVAL_SEC = 60
COND_3MONTH_LEADER = "3개월수급 당일주도주"
# ★ "5본봉거래대금단타"는 대장이 수동단타에서 안 쓰던 검색식이라 제외

# ★ 2026-10-05 대장 지정 — "3개월수급 당일주도주"는 거래대금만 보기
#   때문에 세력의 "조용한 매집"과 "한탕 치고 빠진 설거지"를 구분 못 함
#   (대장 지적). 키움 조건검색식 문법은 "특정 날짜를 찾아 그 날짜의
#   다른 값을 참조"하는 2단계 로직을 지원 안 해서(범위 내 집계만 가능)
#   조건식 자체엔 못 넣고, 여기서 _check_spike_quality()로 보강한다.
SPIKE_LOOKBACK_DAYS   = 60       # 스파이크(최대거래대금일) 탐색 범위 — 조건식 B의 60봉과 동일
SPIKE_MIN_VALUE_WON   = 200_000_000_000  # 2000억 — 조건식 B와 동일 기준
# ★ 2026-10-05 대장 공유 코드 참고 — 65.0%로 조정(원래 2/3=66.7%였으나
#   우리기술투자 실측값 65.2%가 딱 걸쳐서, 대장이 짠 기준값 65.0%로 맞춤).
SPIKE_CLOSE_POS_MIN   = 0.65     # 스파이크일 종가가 당일 변동폭 상위 65% 안에 있어야 함(기준1)
SPIKE_RETRACE_MAX_PCT = 1.05     # 현재가가 스파이크 이전 5일 평균 종가의 105% 이하로 돌아오면 탈락(기준2)
SPIKE_MIN_DAY_RETURN_PCT = 7.0   # ★ 2026-10-05 대장 공유 코드에서 추가 — 스파이크일 전일종가
                                 #   대비 등락률이 이 미만이면 "거래대금만 터지고 주가는 그대로"인
                                 #   가짜 매집으로 간주(기준3)
# ★ 2026-10-05 대장 지정 — "3개월수급 당일주도주"는 장 초반 수급쏠림을
#   보는 패턴이라, 너무 늦게 올라타는 건 가짜(단순 눌림목 되돌림이나
#   뒷북 추격)일 가능성이 크다는 판단 — 이 소스만 매수를 제한한다
#   (다른 3개 소스는 BUY_END_TIME까지 그대로).
# ★ 2026-10-06 대장 조정 — 세력강도(수급 지속성)를 고려하면 10시는
#   너무 빨리 끊는다고 판단, 12시까지로 연장.
COND_3MONTH_LEADER_BUY_CUTOFF_TIME = "1200"

# ★ 2026-10-02 대장 지적 — 동국산업이 실제로는 단타000+090930타점 둘 다에
#   뜬 진짜 겹침종목이었는데, 기존엔 _scan_conditions()가 매 스캔(240초)
#   마다 code_multi_tag_map을 새로 빈 dict로 만들어서 "이번 한 번의 스캔
#   안에서 동시에 잡힌" 경우만 겹침으로 인정했음 — 조건마다 응답
#   타임아웃이 잦고(core/kiwoom_api.py) 종목이 몇 분 간격으로 조건을
#   들락날락하다 보니, 실제로는 겹치는데 스캔 타이밍이 어긋나 단독
#   히트로만 기록되는 경우가 있었음(이게 오늘 승패가 거의 반반(한솔
#   +4만 vs 동국산업 -4만)이었던 이유 중 하나로 추정). 최근 N분 내
#   관측된 태그를 전부 모아서 겹침 판정하도록 교체.
OVERLAP_WINDOW_SEC = 1200   # 최근 20분(스캔 240초 기준 약 5사이클) 내 태그는 전부 겹침 판정에 합산

SCOUT_CANDIDATES_PATH = _os.path.join(_BASE, "intelligence", "day_trade_scout_candidates.json")
SCOUT_STALE_SEC = 7200   # day_trade_scout.py 결과가 이 이상 오래되면 3순위 fallback에서 제외


def _read_state() -> dict:
    return read_state(BOT_STATE_FILE, default={})


def _lina_daybot_watches(all_accounts: bool = False) -> set:
    """★ 2026-10-16 — 대장이 daybot 계좌에서 직접 사서 리나에 '데이봇'으로 등록한 종목(리나가 익절 관리).
    daybot이 같은 종목을 또 사면 봇·리나가 같은 물량을 같이 관리하게 되므로 매수 후보에서 뺀다.
    all_accounts=True면 계좌 무관(키움 등) 리나 등록 종목 전부 — _lina_all_watches 참고."""
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "lina_bot", "manual_watch_state.json")
    try:
        with open(path, encoding="utf-8") as f:
            return {(w.get("code") or k.split("@")[0]) for k, w in (json.load(f) or {}).items()
                    if isinstance(w, dict) and (all_accounts or w.get("account") == "daybot")}
    except (OSError, ValueError):
        return set()


def _lina_all_watches() -> set:
    """★ 2026-10-30 대장 — 음봉·양봉 엔진 모두 대장이 다른 계좌(키움 등)에 들고 리나에 등록한 종목도 뺀다
    ("흔들릴 때 두 배로 맞잖아", "종목이 달라야 다양하게 공략" — 삼화콘덴서 키움 보유 중인데 음봉 대상 19종목에 들어 있었음)."""
    return _lina_daybot_watches(all_accounts=True)



def _prev_trading_day(today: str) -> datetime.date:
    """직전 거래일 — 리나 지수 기록(market_index, 실제 거래일만) 기준, 못 읽으면 주말만 건너뜀."""
    try:
        db = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lina_bot", "three_month_leader_log.db")
        conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=5)
        try:
            r = conn.execute("SELECT MAX(date) FROM market_index WHERE date < ?", (today,)).fetchone()
        finally:
            conn.close()
        if r and r[0]:
            return datetime.date.fromisoformat(r[0][:10])
    except Exception:
        pass
    d = datetime.date.fromisoformat(today) - datetime.timedelta(days=1)
    while d.weekday() >= 5:
        d -= datetime.timedelta(days=1)
    return d


def _completed_trading_days(buy_ts) -> int:
    """★ 11-16 매수일 다음 날부터 어제까지 '끝난 거래일' 수(리나 지수 기록 market_index의 날짜 = 실제 거래일).
    오늘 몫은 호출부가 더함. 매수 시각이 없거나 기록을 못 읽으면 None(저장된 값 유지)."""
    try:
        buy_day = datetime.datetime.fromtimestamp(float(buy_ts)).date().isoformat()
        db = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lina_bot",
                          "three_month_leader_log.db")
        conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=5)
        try:
            n = conn.execute("SELECT COUNT(DISTINCT date) FROM market_index WHERE date > ? AND date < ?",
                             (buy_day, datetime.date.today().isoformat())).fetchone()[0]
        finally:
            conn.close()
        return int(n)
    except Exception:
        return None

class DayBot:

    def __init__(self):
        self._last_buy_fail = ""          # ★ 11-11 마지막 매수 실패 이유(candidate_log 기록용)
        self._order_lock = threading.RLock()   # ★ 12-06 아라 1-3 — 매수 주문 잠금(보충매수·신규 엔진)
        self.api = KisAPI(
            appkey=os.getenv("KIS_APPKEY"),
            secret=os.getenv("KIS_SECRET"),
            cano  =os.getenv("KIS_CANO"),
            acnt  =os.getenv("KIS_ACNT_PRDT_CD"),
        )   # ★ sbo2가 쓰던 계좌(무접미사) 재사용 — sbot(...2 접미사)과 다른 계좌
        self.notifier = Notifier(name="daybot")
        self._scan_notifier = Notifier(name="daybot", route="scan")  # ★ 2026-10-08 시장국면 등 참고정보용(산야)
        self.db       = DayTradeDB()
        self.db.init_db()

        # daybot 자신이 산 종목만 추적 — 절대 계좌 전체 보유종목과 혼동 금지
        # (이 계좌엔 매도 안 한 대원전선이 남아있음)
        self.positions: dict     = {}   # {code: {entry_price, qty, buy_time, source_tier, buy_tag}}
        self.code_name_map: dict = {}
        self.sold_today: dict    = {}   # {code: sell_hms} — 당일 재매수 방지
        self._sold_today_date    = ""
        self._pending_orders: dict = {}  # {code: (orgno, odno, qty, placed_ts)}
        # ★ 2026-10-06 — 체결 확인 대기열(SELL_VERIFY_SEC 참고). 둘 다
        #   {code: {"ts", "pos", ...}} 형태로 상태파일에 같이 저장(재시작해도 이어서 확인).
        self._sell_verify: dict     = {}   # 매도주문 접수 → 체결 확인 대기
        self._cancel_reconcile: dict = {}  # 미체결매수 취소 → 부분체결 확인 대기
        self._partial_verify: dict  = {}   # 1차 익절(30%) 접수 → 체결 확인 대기(포지션은 남아 있음)
        self._sell_fail: dict       = {}   # {code: {"count", "until"}} 매도거부 재시도 백오프
        self._empty_balance_streak  = 0

        self._is_holiday      = False
        self._holiday_checked = ""
        self._ws_paused       = False   # ★ 2026-10-06 — 주말/휴장일엔 웹소켓도 같이 쉼(아래 run() 참고)
        self._last_scan_ts    = 0.0
        self._regime          = (None, None)   # (확인한 날, 20일선 위 비율%)
        self._bear_turn       = (None, False)  # ★ 12-19 안건 9 (확인한 날, 오늘이 하락장(<35%) 전환일인가)
        self._last_manual_check_ts = 0.0
        self._is_paused       = False
        self._tunnel_last     = {}     # ★ 12-25 매수 터널 종목별 마지막 판정(buy/wait/skip)
        self._rest_mode       = False  # ★ 12-25 날씨판 아침 쉼 — 공격 분야 1칸(터널)
        self._weather_pause   = False  # ★ 12-25 날씨판이 건 멈춤(아침·장중 쉼) — 자사주 칸은 이때도 가동
        # ★ 2026-10-02 대장 지적 — 스캔 사이클(240초)을 넘나드는 겹침종목
        #   탐지용. {code: {tag: last_seen_ts}} — OVERLAP_WINDOW_SEC 안의
        #   태그를 전부 모아서 겹침(2개 이상 조건) 판정(아래 _rank_candidates
        #   참고). 재시작시 휘발돼도 무방(겹침은 그날그날의 실시간 신호라
        #   영구 보존 불필요) — 상태파일에 저장 안 함.
        self._recent_tags: dict = {}
        self._last_kiwoom_only = 0.0
        # ★ 2026-09-30 발견 — 키움 조건검색이 3개 조건 전부 타임아웃나면
        #   최악의 경우(조건당 최대 2회 재시도×65초, core/kiwoom_api.py)
        #   8분 가까이 걸릴 수 있는데, 이게 메인루프 안에서 동기 실행되고
        #   있어서 그동안 heartbeat가 안 찍혀 워치독이 5분마다 daybot을
        #   계속 재시작시키고 있었음(실측: 11:46~15:37 사이 수십 차례).
        #   스캔을 백그라운드 스레드로 분리해서 메인루프(heartbeat/포지션
        #   감시/EOD청산)가 스캔 소요시간과 무관하게 계속 돌게 한다.
        self._scan_thread: threading.Thread = None
        self._sector_gate = SectorGate()                       # ★ 10-30 하락장 슬롯 주도 섹터 관문
        self._dip_uni     = (None, {})                         # ★ 10-30 음봉 엔진 오늘 후보군(날짜, {코드: …})
        self._last_dip_ts = 0.0
        self._dip_sit = ("", False, "")              # ★ 10-31 (날짜, 켤까, 설명)
        # ★ 11-04 이벤트 섹터 엔진 — 날짜, 테마, {코드: 이름}, 지수 -2% 처음 본 시각, 지켜보기 끝 시각, 새 저가, 산 뒤 끝
        self._sw = {}              # ★ 12-03 단기 스윙 엔진 진행(date·tried·ts)
        self._bb = {"date": None, "done": [], "ts": 0.0, "kind_ts": 0.0}   # ★ 11-07 자사주 엔진(오늘 본 공시 접수번호)
        self._evt = {"date": None, "theme": None, "why": "", "codes": {}, "t0": None, "start": None, "lows": {},
                     "done": False, "ts": 0.0}
        # ★ 스캔이 백그라운드 스레드로 도는 이상, self.positions에 키를
        #   추가/삭제하는 지점(_do_buy/_do_sell)과 그걸 통째로 직렬화하는
        #   _save_state()가 동시에 돌면 "dictionary changed size during
        #   iteration"로 죽을 수 있어 락으로 보호.
        self._positions_lock = threading.Lock()

        self.kiwoom = KiwoomAPI()

        # KIS 웹소켓 — 체결통보(H0STCNI0, 기존) + 실시간 체결가(H0STCNT0, 신규, opt-in)
        self._ws = KisWebSocket(
            appkey=os.getenv("KIS_APPKEY"),
            secret=os.getenv("KIS_SECRET"),
            cano  =os.getenv("KIS_CANO"),
            acnt  =os.getenv("KIS_ACNT_PRDT_CD"),
        )
        self._ws.start()

    # ============================================================
    # 알림
    # ============================================================
    def _notify(self, msg: str, critical: bool = False):
        self.notifier.send(msg, critical=critical)

    def _name(self, code: str) -> str:
        return self.code_name_map.get(code, code)

    # ============================================================
    # 상태 저장/복구
    # ============================================================
    def _save_state(self):
        with self._positions_lock:
            positions_snapshot = dict(self.positions)   # 얕은 복사 — json 직렬화 중
                                                          # 스캔스레드가 키 추가/삭제해도 안전
            # ★ 2026-10-06 — code_name_map도 스캔스레드가 갱신하므로 같이 복사
            #   (직렬화 중 "dictionary changed size during iteration" 방지)
            name_map_snapshot = dict(self.code_name_map)
        # ★ 2026-10-03 — write_state()(전체덮어쓰기)를 쓰고 있었던 버그:
        #   매 루프(5초)마다 여기서 positions/sold_today 등 5개 키만 있는
        #   dict로 상태파일 전체를 갈아치워서, 키키가 그 사이에 써놓은
        #   paused/pending_cmd/cmd_result가 한 루프 안에 지워짐(!daybot정지
        #   가 5초 만에 자동 해제되던 원인). update_state()(부분병합+락)로
        #   교체 — sbot.py가 이미 쓰는 검증된 패턴과 동일.
        update_state(BOT_STATE_FILE,
            positions=positions_snapshot,
            sold_today=self.sold_today,
            sold_today_date=self._sold_today_date,
            code_name_map=name_map_snapshot,
            sell_verify=self._sell_verify,
            cancel_reconcile=self._cancel_reconcile,
            partial_verify=self._partial_verify,
            # ★ 11-06 이벤트 섹터 엔진 진행(지수 -3% 본 시각·바닥 추적·끝남) — 장중 재시작해도 20분 지켜보기를 처음부터 안 하게
            event_state={k: self._evt.get(k) for k in ("date", "t0", "start", "idx", "done")},
            buyback_state={"date": self._bb.get("date"), "done": list(self._bb.get("done") or [])},
            last_update=now_hms(),
        )

    def _restore_state(self):
        """재시작 시 daybot 자신의 상태를 복구하고 실계좌와 교차확인.
        ★ 대원전선처럼 daybot이 모르는 종목은 절대 자동입양하지 않는다
        (core/account_sync.py::sync_positions()는 계좌의 모든 미인식
        종목을 자동으로 흡수하는 구조라 여기선 재사용 금지)."""
        saved = _read_state()
        self.positions       = saved.get("positions", {})
        self.sold_today      = saved.get("sold_today", {})
        self._sold_today_date = saved.get("sold_today_date", today_str())
        self.code_name_map.update(saved.get("code_name_map", {}))
        # ★ 2026-10-06 — 재시작 직전에 걸려있던 체결확인 대기건 복구.
        #   ts가 이미 지났으므로 첫 잔고대조 때 바로 처리된다.
        self._sell_verify      = saved.get("sell_verify", {}) or {}
        self._cancel_reconcile = saved.get("cancel_reconcile", {}) or {}
        self._partial_verify   = saved.get("partial_verify", {}) or {}
        self._evt_saved        = saved.get("event_state") or {}
        _bbs = saved.get("buyback_state") or {}
        if _bbs.get("date") == today_str():           # ★ 11-07 재시작해도 오늘 본 자사주 공시는 다시 안 봄
            self._bb.update(date=_bbs["date"], done=list(_bbs.get("done") or []))

        # ★ 11-16 대장 "카스 3일째인가?" — 여기서 날짜만 오늘로 바꾸고 보유일 +1을 안 해서, 그날 첫 루프 전에
        #   재시작하면 그 거래일이 통째로 빠졌음(11-13 패치 재시작·11-16 02:17 전체재시작 → 카스 3일째인데 0).
        #   → 날짜는 그대로 두고(메인루프 5)가 거래일에만 +1·초기화), 보유일은 매수일 이후 '끝난 거래일 수'로 다시 맞춤.
        if self._sold_today_date != today_str():
            self.sold_today = {}
            self._sold_today_date = today_str()
        trading_today = datetime.date.today().weekday() < 5
        if trading_today:
            try:
                trading_today = self.api.is_market_open() is not False   # 판단불가(None)면 거래일로 봄
            except Exception:
                pass
        with self._positions_lock:
            for code, pos in self.positions.items():
                done = _completed_trading_days(pos.get("buy_ts"))
                if done is None:
                    continue
                try:                                            # ★ 12-08 아라 B-2: 오늘 산 종목은 0일(재시작하면 1로 부풀어 하루 일찍 정리됐음)
                    if datetime.datetime.fromtimestamp(float(pos.get("buy_ts"))).date() == datetime.date.today():
                        continue
                except (TypeError, ValueError):
                    pass
                want = done + (1 if trading_today else 0)      # 매수 뒤 끝난 거래일 + 오늘(거래일이면)
                if want > pos.get("held_trading_days", 0):
                    print(f"🔧 [daybot] {code} 보유 거래일 보정 {pos.get('held_trading_days', 0)} → {want}")
                    pos["held_trading_days"] = want

        real_pos = self.api.get_current_positions()
        if real_pos is None:
            print("⚠️ 재시작 시 실계좌 조회 실패 — 저장된 상태 그대로 신뢰")
        else:
            for code in list(self.positions.keys()):
                if code not in real_pos:
                    self._notify(f"⚠️ {code} 재시작 시 계좌에 없음 — 포지션 제거", critical=False)
                    self.positions.pop(code, None)
                elif (int(real_pos[code]["qty"]) > int(self.positions[code].get("qty", 0))
                      and code not in self._sell_verify and code not in self._cancel_reconcile
                      and code not in self._partial_verify):
                    # ★ 10-27 — 꺼져 있는 동안(또는 재시작 직전) 대장이 더 산 수량도 평단·장부까지 맞춤(예전엔 수량만 바꿨음)
                    self._adopt_manual_add(code, int(real_pos[code]["qty"]), float(real_pos[code].get("entry_price") or 0))
                else:
                    self.positions[code]["qty"] = real_pos[code]["qty"]

            unknown = set(real_pos.keys()) - set(self.positions.keys())
            if unknown:
                print(f"ℹ️ 계좌 내 daybot 소관 외 종목 (건드리지 않음): {unknown}")

        for code in self.positions:
            self._ws.subscribe_price(code)

        print(f"📦 [daybot] 상태복구 완료 — 보유 {len(self.positions)}종목")

    # ============================================================
    # 디스코드 명령 처리 (키키 !daybot매도 등)
    # ============================================================
    def _handle_pending_command(self, st: dict):
        """★ 2026-10-03 신규 — interface/kiki_cmd.py의 cmd_sell()이
        pending_cmd={"type":"sell","code":...}를 상태파일에 써놓고
        cmd_result를 기다리는데, daybot은 이걸 소비하는 로직이 아예
        없어서 !daybot매도가 항상 "응답 없음"으로 타임아웃됐음(sbot.py의
        _handle_pending_command와 동일 패턴으로 신설). 호출부는 sbot과
        동일하게 주말/휴장 continue보다 먼저 와야 한다(그래야 장외에
        보낸 명령도 바로 처리됨 — 08-30에 sbot에서 겪은 것과 같은 유형의
        버그를 daybot에서는 애초에 피해간다)."""
        pending = st.get("pending_cmd")
        if not pending:
            return
        if pending.get("type") != "sell":
            return

        sell_code = pending.get("code", "")
        if sell_code not in self.positions:
            update_state(BOT_STATE_FILE,
                         cmd_result=f"⚠️ {sell_code} daybot 보유 중이 아님",
                         pending_cmd=None)
            return

        price = self._get_current_price(sell_code)
        if price <= 0:
            update_state(BOT_STATE_FILE,
                         cmd_result=f"⚠️ {sell_code} 시세조회 실패 — 다음 명령 재시도 필요",
                         pending_cmd=None)
            return

        qty = self.positions[sell_code]["qty"]
        # ★ 2026-10-06 — _do_sell() 결과를 안 보고 항상 "완료"라고 답하던
        #   문제 수정(장외/주말엔 주문 자체가 거부되는데도 완료로 보였음).
        if self._do_sell(sell_code, qty, "즉시매도(AI비서)", price):
            result = (f"✅ [DAYBOT] {sell_code} 매도주문 접수 — "
                      f"{SELL_VERIFY_SEC}초 뒤 잔고로 체결 재확인")
        else:
            result = (f"❌ [DAYBOT] {sell_code} 매도주문 실패 — "
                      f"장 운영시간/주문가능수량 확인 필요")
        update_state(BOT_STATE_FILE, cmd_result=result, pending_cmd=None)

    # ============================================================
    # 가격 조회 (실시간 우선, REST 폴백)
    # ============================================================
    def _get_current_price(self, code: str) -> float:
        tick = self._ws.live_prices.get(code)
        if tick and time.time() - tick["ts"] < 30:
            return tick["price"]
        mdata = self.api.get_market_data(code) or {}
        try:
            return float(mdata.get("stck_prpr", 0) or 0)
        except (TypeError, ValueError):
            return 0.0

    # ============================================================
    # 매도 판단 — 고정% 손절 + (+2.5% 도달 후) 트레일링스탑
    # ============================================================
    def _print_holdings_view(self, view: dict, every: int = 60):
        """★ 12-21 대장 "콘솔 디스플레이를 sbot 기준으로 비슷하게" — sbot처럼 1분마다 보유 현황 한 묶음.
        매도 점검 때 이미 받은 값만 씀(시세 API 더 안 부름)."""
        now_ts = time.time()
        if now_ts - getattr(self, "_view_ts", 0) < every:
            return
        self._view_ts = now_ts
        import weather_control
        tag_name = {swing_pick.TAG: "스윙", buyback_signal.TAG: "자사주", dip_leader.TAG: "음봉"}
        src_name = {"rubber": "고무공", "counter": "반작용", "semi": "반도체"}
        print(f"\n⏰ {now_hms()} | 📏 국면 {f"{self._regime[1]:.0f}" if self._regime[1] is not None else '-'}% | "
              f"🌦️ 날씨 {weather_control.today_weather(_read_state()) or '-'} | 종목당 {BUY_AMT_PER_SLOT:,}원")
        print(f"📦 [DAYBOT] 보유종목 {len(self.positions)}/{MAX_POSITIONS}")
        total = 0.0
        for code, pos in self.positions.items():
            cur, rate = view.get(code, (0.0, None))
            entry, qty = float(pos.get("entry_price") or 0), int(pos.get("qty") or 0)
            if cur > 0 and entry > 0:
                total += (cur - entry) * qty
            tag = pos.get("buy_tag", "")
            label = tag_name.get(tag, tag or "?") + (f"-{src_name.get(pos.get('swing_src'), pos.get('swing_src'))}" if pos.get("swing_src") else "")
            if tag == swing_pick.TAG:
                stop = entry * (1 - (swing_pick.BEAR_TURN_STOP_PCT if self._bear_turn_today() else swing_pick.STOP_PCT) / 100)
            elif tag in (buyback_signal.TAG, dip_leader.TAG):
                stop = entry * (1 - 0.10)
            else:
                stop = float(pos.get("stop_price") or 0)
            peak = pos.get("peak_price")
            nxt = f"고점:{int(peak):,}" if peak else f"추적:{int(entry * (1 + swing_pick.START_PCT / 100)):,}"
            r = f"{rate:+.2f}%" if rate is not None else "  -  "
            print(f"  💼 {self._name(code)}({label}) {r} | 현재:{int(cur):,} | 손절:{int(stop):,} {nxt}")
        print(f"📈 총손익: {int(total):,}원")

    def _check_all_positions_for_exit(self):
        """★ 2026-09-29 밤 대장 지정 — 급등주는 오르면 10%+ 가는 경우가
        많아 +2.5% 찍었다고 바로 전량매도하지 않고 트레일링모드로
        전환한다. 트레일링 진입 전까지는 기존처럼 고정 손절(-3.5%)만
        체크, 진입 후엔 고점(peak_price) 대비 트레일링 하락시에만 매도
        — 원 손절선은 진입 시점부터 현재가보다 한참 아래라 트레일링이
        항상 먼저 걸리므로 별도 분기 불필요.
        ★ 2026-10-03 대장 지정 — 고점 변동률 2.5~4.5% 구간은
        TRAILING_STOP_PCT_TIGHT(1.5%)로 좁혀서 수수료 공제 후에도
        최소 수익을 확보(2.5%에서 바로 꺾이면 기존 2.0% 트레일링으론
        거의 본전이었음), 4.5% 초과 급등주는 기존 TRAILING_STOP_PCT
        (2.0%)로 여유를 준다. MIN_LOCKED_PROFIT_PCT(1.0%)는 혹시
        모를 경우를 대비한 최종 하한선.
        ★ 2026-10-02 대장 지정 — 당일 EOD 강제청산 폐지, 대신 트레일링
        미진입 상태로 HOLD_DAYS_LIMIT(3일) 지나면 손익 무관 강제청산
        (손실 종목을 매일 억지로 끊다 조금씩 손실이 쌓이던 패턴 방지).
        트레일링 진입(이미 수익중) 종목은 기한 체크 자체를 안 함."""
        view = {}
        for code in list(self.positions.keys()):
            pos     = self.positions[code]
            current = self._get_current_price(code)
            if current <= 0:
                continue
            entry = pos["entry_price"]
            rate  = (current - entry) / entry * 100 if entry > 0 else 0
            view[code] = (current, rate)

            # ★ 10-31 대장 결정 — 음봉 엔진 종목은 따로: +5%에 50% 익절 → 나머지 고점 -5% 트레일링(본전 보호),
            #   그 전엔 손절 -10%, 산 날 포함 5거래일째 15:10 이후 정리(기존 -3.5% 손절·3일 기한 안 씀)
            if pos.get("buy_tag") == swing_pick.TAG:          # ★ 12-03 단기 스윙 — 리나 일반 규칙 + 손절 -15% + 7거래일
                self._check_swing_exit(code, pos, rate, current)
                continue
            if pos.get("buy_tag") == dip_leader.TAG:
                self._check_dip_exit(code, pos, entry, rate, current)
                continue
            # ★ 11-07 자사주 엔진 — 손절 -10%, 산 날 포함 5거래일째 15:10 이후 정리(백테스트 5일 종가)
            # ★ 11-27 대장 "6%대 수익 중인데 그냥 두면 안 되지 — 일반 엔진처럼 1차 익절하고 트레일링":
            #   +5%(TAKE_PROFIT_PCT) 찍으면 아래 일반 규칙으로 넘김 = 30% 익절 + 고점 -2% 트레일링(최소 +1% 보장),
            #   트레일링 들어간 뒤엔 5일 기한 없음(일반 엔진과 같이 수익 나는 건 날짜로 안 끊음).
            if pos.get("buy_tag") == buyback_signal.TAG and pos.get("peak_price") is None:
                if rate <= -buyback_signal.STOP_PCT:
                    self._do_sell(code, pos["qty"], f"자사주손절({rate:.2f}%)", current)
                    continue
                if pos.get("held_trading_days", 0) >= buyback_signal.HOLD_DAYS - 1 and now_hhmm() >= "1510":
                    self._do_sell(code, pos["qty"], f"자사주기한정리({buyback_signal.HOLD_DAYS}거래일, {rate:+.2f}%)", current)
                    continue
                if rate < TAKE_PROFIT_PCT:
                    continue

            if pos.get("peak_price") is not None:
                if current > pos["peak_price"]:
                    pos["peak_price"] = current
                if not pos.get("partial_done") and rate >= FIRST_TP_PCT:
                    self._do_partial_sell(code, rate, current)   # 트레일링 중 +5% 도달(프리장 재시도 포함)
                peak_rate  = (pos["peak_price"] - entry) / entry * 100
                trail_pct  = (TRAILING_STOP_PCT if peak_rate > TRAILING_STOP_WIDEN_PCT
                              else TRAILING_STOP_PCT_TIGHT)
                trail_stop = pos["peak_price"] * (1 - trail_pct / 100)
                floor_price = entry * (1 + MIN_LOCKED_PROFIT_PCT / 100)
                trail_stop  = max(trail_stop, floor_price)
                if current <= trail_stop:
                    self._do_sell(code, pos["qty"],
                                  f"트레일링청산(고점{pos['peak_price']:,.0f}대비"
                                  f"-{trail_pct:.1f}%, 총{rate:+.2f}%)", current)
                continue

            if rate >= TAKE_PROFIT_PCT:
                pos["peak_price"] = current
                print(f"📈 [daybot] {code} +{rate:.2f}% 도달 — 트레일링 모드 전환 "
                      f"(고점:{current:,.0f}, -{TRAILING_STOP_PCT_TIGHT:.1f}% 밀리면 매도)")
                if not pos.get("partial_done") and rate >= FIRST_TP_PCT:
                    self._do_partial_sell(code, rate, current)
                continue
            if rate <= STOP_LOSS_PCT:
                self._do_sell(code, pos["qty"], f"손절({rate:.2f}%)", current)
                continue

            held = pos.get("held_trading_days", 0)
            if held >= HOLD_DAYS_LIMIT:
                self._do_sell(code, pos["qty"],
                              f"보유기한청산({held}영업일, {rate:+.2f}%)", current)
        try:
            self._print_holdings_view(view)          # ★ 12-21 sbot 모양 콘솔 현황(1분마다)
        except Exception as e:
            print(f"⚠️ [daybot] 현황 출력 오류(매매엔 영향 없음): {e}")

    def _check_swing_exit(self, code: str, pos: dict, rate: float, current: float):
        """단기 스윙 매도(core/swing_pick.exit_action) — 30% 익절은 _do_partial_sell, 나머지는 전량."""
        act = swing_pick.exit_action(pos, rate, current, now_hhmm(),
                                     swing_pick.BEAR_TURN_STOP_PCT if self._bear_turn_today() else None)   # ★ 12-19 안건 9
        if act["type"] == "start":
            print(f"📈 [daybot] 스윙 {code} {act['reason']}(고점 {current:,.0f})")
        elif act["type"] == "partial":
            self._do_partial_sell(code, rate, current, ratio=swing_pick.TP1_RATIO, label="스윙익절30%")
        elif act["type"] == "sell":
            self._do_sell(code, pos["qty"], act["reason"], current)

    def _swing_due(self, now_t: str) -> bool:
        return ((swing_pick.BUY_FROM <= now_t < swing_pick.BUY_UNTIL or self._release_window(now_t))
                and time.time() - self._sw.get("ts", 0) >= 60)

    @staticmethod
    def _release_window(now_t: str, state: dict = None) -> bool:
        """★ 12-08 대장 "날씨 해제하면 1시간 정도 사는 시간을 주는 것도 아침 1시간과 같은 효과" — 오늘 대장이 `!날씨해제`한
        시각부터 RELEASE_WINDOW_MIN분 동안 스윙 매수 창을 다시 엶(15:20 이후는 안 엶 — 다음 날 갭을 바로 안게 됨)."""
        w = ((state if state is not None else _read_state()) or {}).get("weather") or {}
        at = w.get("override_at")
        if not (w.get("override") and at and w.get("date") == today_str()):
            return False
        end = (datetime.datetime.strptime(at, "%H%M") + datetime.timedelta(minutes=RELEASE_WINDOW_MIN)).strftime("%H%M")
        return at <= now_t[:4] < min(end, "1520")

    def _apply_seed_amount(self, level: int):
        """★ 12-05 대장 시드 계단 — 종목당 금액(BUY_AMT_PER_SLOT)·방어 금액(DOWN_AMOUNT, 환경변수로 안 정했을 때) 갱신."""
        global BUY_AMT_PER_SLOT, DOWN_AMOUNT
        BUY_AMT_PER_SLOT = seed_ladder.slot_amount("daybot", level)
        global DAILY_LOSS_LIMIT
        if level and not int(os.getenv("DAYBOT_DAILY_LOSS_LIMIT", "0") or 0):
            DAILY_LOSS_LIMIT = -int(level) * 5 // 100       # ★ 12-08 아라 B-9: 손실 한도도 시드 계단(5%)과 같이
        if not int(os.getenv("DAYBOT_DOWN_AMOUNT", "0") or 0):
            DOWN_AMOUNT = BUY_AMT_PER_SLOT // 2

    def _seed_ladder_check(self, today: str, now_t: str):
        """하루 한 번(08:30~) 계좌 총액 → 100만 단위 터치하면 종목당 금액 올림, 목표(500만) 넘으면 출금 알림."""
        st = _read_state()
        r = seed_ladder.daily_check("daybot", self.api, st, today, now_t)
        if not r:
            return
        if r["updates"]:
            update_state(BOT_STATE_FILE, **r["updates"])
        self._apply_seed_amount(r["level"])
        if r["total"] is None:
            return
        print(f"🪜 [daybot] 시드 — 총액 {r['total']:,.0f}원 · 종목당 {r['amount']:,}원(5칸)")
        if r["raised"] or r.get("lowered"):          # ★ 12-25 매수 터널: 시드 ÷ 5칸, 5만 단위 — 올라갈 때도 내려갈 때도(아라 #30⑦)
            self._notify(f"🪜 daybot 총액 {r['total'] // 10000:,.0f}만 — 종목당 {r['amount'] // 10000:,}만으로 "
                         f"{'올림' if r['raised'] else '내림'}(시드 ÷ 5칸)", critical=True)
        if r["over"] > 0:
            self._notify(f"🎯 daybot 총액 {r['total'] // 10000:,.0f}만 — 목표 500만 넘음, "
                         f"넘은 {r['over'] // 10000:,}만 출금하면 돼요(대장 규칙)", critical=True)

    def _run_swing_engine(self):
        """★ 12-03 대장 — 단기 스윙 엔진: 오늘 06:00 후보(고무공·반도체·반작용)로 빈 스윙 슬롯 채우기(09:01~10:00).
        반작용 전용 1슬롯 · 나머지는 국면 50%↑ 고무공 먼저/그 밑 반도체 먼저 · 날씨 '방어'면 반작용 슬롯만
        · ★ 12-05 하락장(<35%): 고무공·반도체 1 + 반작용 1, 금액은 날씨(방어 50만·보통/공격 100만)."""
        sw = self._sw
        sw["ts"] = time.time()
        today = today_str()
        if sw.get("date") != today:
            sw.update(date=today, tried=[], note=False)
        if self._daily_loss_hit():
            return
        if self._pace_block():                 # ★ 12-15 해제 뒤 나눠 사기 — 기다리는 동안은 엔진이 후보를 안 건드림(아라 검토)
            return
        picks = swing_pick.load_picks(today)
        if not picks:
            if not sw.get("note"):
                sw["note"] = True
                print("⏭️ [daybot] 스윙 엔진 — 오늘 06:00 후보가 아직 없음(리나 morning_picks) → 1분마다 다시")
            return
        breadth = self._market_breadth()
        down = self._down_market(breadth)
        try:
            import weather_control
            defend = weather_control.today_weather(_read_state()) == "방어"
        except Exception:
            defend = False
        main_free, ctr_free = swing_pick.free_slots(self.positions, {buyback_signal.TAG})
        if down:
            # ★ 12-05 대장 — 하락장은 전용 엔진만: 고무공·반도체 1 + 반작용 1 = 2종목, 깊이는 날씨가 금액으로 통제
            #   (방어 → 절반 DOWN_AMOUNT, 보통·공격 → 한 슬롯 다; 쉼은 날씨가 아예 매수 정지)
            # ★ 12-08 아라 B-10: 옛 엔진 남은 보유도 슬롯 셈에 넣음(스윙만 세면 총 3종목까지 가능했음, 자사주 전용은 제외)
            sw_pos = [p for p in self.positions.values() if p.get("buy_tag") != buyback_signal.TAG]
            ctr_held = sum(1 for p in sw_pos if p.get("swing_src") == "counter")
            main_free = min(main_free, max(0, swing_pick.DOWN_MAIN_SLOTS - (len(sw_pos) - ctr_held)))
            ctr_free = min(ctr_free, max(0, swing_pick.COUNTER_SLOTS - ctr_held))
        elif defend:
            main_free = 0                                  # 보통·상승장의 방어: 반작용(대칭점)만
        if main_free <= 0 and ctr_free <= 0:
            _m, _c = swing_pick.candidates(picks, breadth)
            self._swing_shadow(_c + _m)                    # ★ 12-31 그림자 판정(칸 없어 못 사는 후보 — 판정만, 주문 0)
            self._swing_heartbeat(
                f"스윙 대기 — 빈 슬롯 없음(보유 {len(self.positions)}/{MAX_POSITIONS}, 날씨 {'방어' if defend else '정상'})"
            )
            return
        # ★ 12-08 아라 지도 검토 B-1·대장 (가): 하락장(<35%)은 날씨로 금액을 정하는데 약한 장(35~50%)만 국면으로 절반이라
        #   더 나쁜 장에서 두 배로 사지는 역전이 있었음 → 국면 무관 '깊이는 날씨로'(방어 → 절반, 보통·공격 → 한 슬롯 다)
        amount = DOWN_AMOUNT if defend else BUY_AMT_PER_SLOT
        held = set(self.positions) | set(self.sold_today) | _lina_all_watches() | self._in_flight()   # ★ 12-06 아라 1-3
        if get_all_positions:
            try:
                held |= {p["code"] for p in get_all_positions() if p["bot_type"] != "daybot"}
            except Exception:
                pass
        main, ctr = swing_pick.candidates(picks, breadth)
        total_bought = 0
        for lst, free in ((ctr, ctr_free), (main, main_free)):
            bought = 0
            if free <= 0:
                self._swing_shadow(lst)                    # ★ 12-31 이 목록만 칸이 없음(예: 방어 → 주 슬롯 0) — 그림자 판정만
                continue
            for code, name, src in lst:
                if bought >= free:
                    break
                if code in held or code in sw["tried"]:
                    continue
                sw["tried"].append(code)
                price = self._get_current_price(code)
                if price <= 0:
                    md = self.api.get_market_data(code) or {}
                    try:
                        price = float(md.get("stck_prpr") or 0)
                    except (TypeError, ValueError):
                        price = 0
                if price <= 0:
                    continue
                self.code_name_map.setdefault(code, name)
                self._swing_src_hint = getattr(self, "_swing_src_hint", {})
                self._swing_src_hint[code] = src               # ★ 12-25 2차 ⑤-나②: 터널이 고무공 갭 대기를 알게
                ok = self._do_buy(code, name, price, swing_pick.TAG, amount_cap=amount)
                if not ok and getattr(self, "_tunnel_last", {}).get(code) == "wait":
                    sw["tried"].remove(code)               # ★ 12-25 터널 대기 — 다음 1분에 다시(10시 뒤엔 _tunnel_retry가)
                rel = not (swing_pick.BUY_FROM <= now_hhmm() < swing_pick.BUY_UNTIL)   # ★ 12-08 해제 뒤 1시간 창에서 산 것(따로 평가)
                self.db.log_candidate(code, name, f"swing_{src}" + ("_rel" if rel else ""), price, 0.0, bought=ok,
                                      skip_reason="" if ok else "매수실패:" + getattr(self, "_last_buy_fail", ""))
                if not ok and getattr(self, "_last_buy_fail", "").startswith(("현금부족", "해제 뒤")):   # ★ 12-15 아라: 나눠 사기로 막힌 것도
                    # ★ 12-04 버그: 현금부족 실패도 '오늘 시도함'으로 남겨, 그 뒤 대장이 판 돈이 들어와도 그 후보를 다시 안 샀음
                    #   → 현금부족이면 표시 지우고 이번 바퀴 끝(다음 분에 같은 순서로 다시)
                    sw["tried"].remove(code)
                    return
                if ok:
                    with self._positions_lock:
                        if code in self.positions:
                            self.positions[code]["swing_src"] = src
                            if rel:
                                self.positions[code]["swing_release"] = True
                    held.add(code)
                    bought += 1
                    total_bought += 1
                    self._notify(f"🔁 [daybot] 스윙 매수 {name}({code}) — {swing_pick.SRC_LABEL[src]} 후보"
                                 + (" (날씨 해제 뒤 1시간 창)" if rel else "") + " · "
                                 f"+{swing_pick.START_PCT:g}% 추적 → +{swing_pick.TP1_PCT:g}% 30% 익절 → 고점 -{swing_pick.TRAIL1_PCT:g}/-{swing_pick.TRAIL2_PCT:g}% · "
                                 f"손절 -{swing_pick.STOP_PCT:g}% · 최대 {swing_pick.HOLD_DAYS}거래일", critical=True)
                    # ★ 12-08 아라 B-10: 하락장 반작용 1종목 산 직후 return이라 주 슬롯이 1분 늦었음 → 이 목록만 끝내고 다음 목록으로
        if total_bought == 0:
            self._swing_heartbeat(
                f"스윙 대기 — 빈 슬롯 주{main_free}·반작용{ctr_free}, 매수 가능 후보 없음(시도 {len(sw['tried'])}종목)"
            )

    def _check_dip_exit(self, code: str, pos: dict, entry: float, rate: float, current: float):
        """음봉 엔진 매도(dip_leader.TP_PCT/TP_RATIO/TRAIL_PCT/STOP_PCT/HOLD_DAYS)."""
        if pos.get("partial_done"):
            pos["peak_price"] = max(pos.get("peak_price") or current, current)
            stop = max(entry, pos["peak_price"] * (1 - dip_leader.TRAIL_PCT / 100))
            if current <= stop:
                self._do_sell(code, pos["qty"], f"음봉트레일링(고점{pos['peak_price']:,.0f}대비 "
                              f"-{dip_leader.TRAIL_PCT:g}%·본전보호, {rate:+.2f}%)", current)
                return
        elif rate >= dip_leader.TP_PCT:
            pos["peak_price"] = current
            if self._do_partial_sell(code, rate, current, ratio=dip_leader.TP_RATIO, label="음봉익절50%"):
                return
        elif rate <= -dip_leader.STOP_PCT:
            self._do_sell(code, pos["qty"], f"음봉손절({rate:.2f}%)", current)
            return
        if pos.get("held_trading_days", 0) >= dip_leader.HOLD_DAYS - 1 and now_hhmm() >= "1510":
            self._do_sell(code, pos["qty"], f"음봉기한정리({dip_leader.HOLD_DAYS}거래일, {rate:+.2f}%)", current)

    # ============================================================
    # 매수/매도 실행
    # ============================================================
    def _bear_turn_today(self) -> bool:
        """★ 12-19 안건 9(대장 전체 OK) — 어제 국면 ≥35%였는데 오늘(전 거래일 종가) <35%로 떨어진 '하락장 전환일'인가.
        그날만 스윙 손절 -15 → -10, 산야에 sbot 홀드 종목 다시 확인 알림(하루 한 번)."""
        today = today_str()
        if self._bear_turn[0] == today:
            return self._bear_turn[1]
        turn = False
        try:
            h = market_regime.history(2)
            if len(h) == 2 and PAUSE_BELOW_PCT > 0:
                turn = h[0][1] is not None and h[1][1] is not None and h[0][1] >= PAUSE_BELOW_PCT > h[1][1]
        except Exception as e:
            print(f"⚠️ [daybot] 하락장 전환일 확인 오류(평소 손절 유지): {e}")
        self._bear_turn = (today, turn)
        if turn:
            try:
                import json as _j
                holds = _j.load(open(os.path.join(os.path.dirname(BOT_STATE_FILE), "sbot_state.json"), encoding="utf-8")).get("hold_codes") or []
            except Exception:
                holds = []
            msg = (f"🌧️ [daybot] 하락장 전환일 — 국면 {h[0][1]:.0f}% → {h[1][1]:.0f}%(< {PAUSE_BELOW_PCT:.0f}%) · 오늘만 스윙 손절 "
                   f"-{swing_pick.STOP_PCT:g}% → -{swing_pick.BEAR_TURN_STOP_PCT:g}%"
                   + (f"\n   ⚠️ sbot 홀드(!h) 종목 {len(holds)}개: {', '.join(holds)} — 하락장 들어가니 계속 홀드할지 다시 확인(`!r`로 해제)" if holds
                      else "\n   sbot 홀드(!h) 종목 없음"))
            print(msg)
            self._notify(msg, critical=True)
        return turn

    def _market_breadth(self):
        """오늘 처음 부를 때 한 번 계산(전 거래일 종가 기준), 실패하면 None(축소 안 함)."""
        today = today_str()
        if self._regime[0] != today:
            cur = market_regime.latest()
            b = cur[1] if cur else None
            self._regime = (today, b)
            if b is not None:
                msg = (f"📏 [daybot] 시장 국면 {b:.0f}% ({cur[0]} 종가, 20일선 위 종목 비율) — "
                       + ((f"하락장(< {PAUSE_BELOW_PCT:.0f}%) → 스윙 전용 엔진만: 고무공·반도체 1 + 반작용 1 "
                            f"(날씨 방어면 {DOWN_AMOUNT // 10000}만, 보통·공격이면 {BUY_AMT_PER_SLOT // 10000}만)"
                           if DOWN_SLOTS > 0 else
                           f"하락장(< {PAUSE_BELOW_PCT:.0f}%) → 오늘 신규매수 쉬기(후보 기록·보유분 매도는 그대로)")
                          if self._down_market(b)
                          else "정상 매수" if market_regime.is_strong(b) or WEAK_MARKET_RATIO >= 1
                          else f"약한 장 → 매수금 {WEAK_MARKET_RATIO:.0%}"))
                print(msg)
                self._scan_notifier.send(msg, critical=False)  # ★ 2026-10-08 대장 지정 — 산야로
        return self._regime[1]

    def _buy_fail(self, code: str, why: str):
        """★ 11-11 매수 못 한 이유 — 후보 기록(candidate_log)에 남기고, 같은 종목·이유는 하루 한 번만 화면에."""
        self._last_buy_fail = why
        key = (today_str(), code, why)
        seen = getattr(self, "_buy_fail_seen", set())
        if key not in seen:
            seen.add(key)
            self._buy_fail_seen = seen
            print(f"⏭️ [daybot] {code} 매수 못 함 — {why}")

    @staticmethod
    def _down_market(breadth) -> bool:
        """전날 국면이 하락장 기준 미만이면 True — 국면을 못 구했거나 기준 0(끔)이면 막지 않음."""
        return PAUSE_BELOW_PCT > 0 and breadth is not None and breadth < PAUSE_BELOW_PCT

    def _swing_heartbeat(self, msg: str):
        """★ 12-18 대장(아라): 스윙 대기 중 로그가 완전히 조용해 멈춘 것처럼 보이는 문제 — 사유 바뀌거나 10분마다 1줄."""
        now_ts = time.time()
        if getattr(self, "_sw_hb_msg", "") != msg or now_ts - getattr(self, "_sw_hb_ts", 0) >= 600:
            self._sw_hb_msg, self._sw_hb_ts = msg, now_ts
            print(f"💓 [daybot] {msg}")

    def _pace_block(self) -> str:
        """★ 12-15 대장·아라 — 아침 방어·쉼을 대장이 해제한 날은 나눠 사기(자동 매수 한 건 뒤 30분, 11:50 전엔 남은 슬롯 절반).
        → 지금 못 사면 이유('해제 뒤 …'), 살 수 있으면 ''. 확인 오류는 막지 않음."""
        try:
            import weather_control
            st = _read_state()
            if not weather_control.paced_day(st):
                return ""
            ok, why = weather_control.pace_check(st, now_hms()[:5].replace(":", ""), MAX_POSITIONS - len(self.positions))
            now_ts = time.time()
            if not ok and (getattr(self, "_pace_note", "") != why or now_ts - getattr(self, "_pace_note_ts", 0) >= 600):
                self._pace_note, self._pace_note_ts = why, now_ts
                print(f"🪜 [daybot] {why}")
            elif ok and getattr(self, "_pace_note", ""):
                self._pace_note = ""
                print("✅ [daybot] 나눠 사기 대기 해제 — 매수 재개")
            return "" if ok else why
        except Exception as e:
            print(f"⚠️ [daybot] 나눠 사기 확인 오류(막지 않음): {e}")
            return ""

    def _tunnel_gate(self, code: str, name: str, price: float, source_tier: str, amount: int, psbl_cash: int,
                     amount_cap: int = 0) -> tuple:
        """★ 12-25 매수 터널(core/buy_tunnel.py, 대장 12-23 설계) → (살까?, 금액). 자사주 엔진 = 'buyback'(전용 1칸, 쉼에도).
        판정 오류면 옛 방식(fail-open) · BUY_TUNNEL=log면 기록만."""
        import buy_tunnel
        md = buy_tunnel.mode()
        if md == "off":
            return True, amount
        engine = "buyback" if source_tier == buyback_signal.TAG else (source_tier or "")
        sub = (getattr(self, "_swing_src_hint", {}) or {}).get(code, "") if source_tier == swing_pick.TAG else ""
        try:
            st = _read_state()
            with self._positions_lock:
                held = list(self.positions) + [c for c in self._pending_orders if c not in self.positions]
                pos = {c: {"engine": "buyback" if (self.positions.get(c) or {}).get("buy_tag") == buyback_signal.TAG else
                           (self.positions.get(c) or {}).get("buy_tag", "")} for c in held}
            res = buy_tunnel.judge(
                "daybot", code, name, price, engine, positions=pos, other_codes=buy_tunnel.held_codes("sbot"),
                state=st, psbl_cash=psbl_cash, seed=st.get("seed_total") or 0, quote=buy_tunnel.quote_of(self.api, code),
                rest_buys_today=buy_tunnel.rest_buys_today("daybot"),
                waited_min=buy_tunnel.waited_minutes("daybot", code), sub=sub)
            buy_tunnel.log("daybot", res, code, name, price,
                           args={"price": price, "source_tier": source_tier, "amount_cap": amount_cap, "swing_src": sub})
        except Exception as e:
            print(f"⚠️ [매수 터널] 판정 오류 — 옛 방식으로 진행: {e}")
            return True, amount
        if not hasattr(self, "_tunnel_last"):
            self._tunnel_last = {}
        self._tunnel_last[code] = res["action"]
        if md == "log":
            return True, amount
        if res["action"] != "buy":
            self._buy_fail(code, f"터널 {'대기' if res['action'] == 'wait' else 'skip'}: " + " · ".join(res["why"]))
            return False, amount
        ta = int(res.get("amount") or 0)
        if ta > 0:
            amount = min(ta, psbl_cash) if res["factors"].get("high_price") else min(amount, ta)
        return True, amount

    def _swing_shadow(self, lst, top: int = 6):
        """★ 12-31 대장 "매수 터널이 쉬고 있어 곤란" — 칸이 없어(날씨 방어로 주 슬롯 0 포함) 못 사는 스윙 후보를 터널에 '그림자'로만 통과.
        buy_tunnel.shadow()가 'daybot_shadow'로 따로 적음(대기 목록·재시도·매수와 안 섞임) · 주문 0 · 종목당 하루 1번(대기는 10분 뒤 다시)."""
        try:
            import buy_tunnel
            if buy_tunnel.mode() == "off":
                return
            st, n = None, 0
            for code, name, src in (lst or [])[:top]:
                if code in self.positions or code in self.sold_today or not buy_tunnel.shadow_due("daybot", code):
                    continue
                price = self._get_current_price(code)
                if price <= 0:
                    md = self.api.get_market_data(code) or {}
                    try:
                        price = float(md.get("stck_prpr") or 0)
                    except (TypeError, ValueError):
                        price = 0
                if price <= 0:
                    continue
                if st is None:
                    st = _read_state()
                    with self._positions_lock:
                        held = list(self.positions) + [c for c in self._pending_orders if c not in self.positions]
                        pos = {c: {"engine": "buyback" if (self.positions.get(c) or {}).get("buy_tag") == buyback_signal.TAG else
                                   (self.positions.get(c) or {}).get("buy_tag", "")} for c in held}
                res = buy_tunnel.shadow(
                    "daybot", code, name, price, swing_pick.TAG, positions=pos, other_codes=buy_tunnel.held_codes("sbot"),
                    state=st, psbl_cash=0, seed=st.get("seed_total") or 0, quote=buy_tunnel.quote_of(self.api, code),
                    rest_buys_today=buy_tunnel.rest_buys_today("daybot"), sub=src)
                n += 1 if res else 0
            if n:
                print(f"👻 [daybot] 그림자 판정 {n}종목(칸 없어 판정만 — buy_tunnel.db daybot_shadow)")
        except Exception as e:
            print(f"⚠️ [daybot] 그림자 판정 오류(매매엔 영향 없음): {e}")

    def _tunnel_retry(self):
        """★ 12-25 터널에서 '대기'된 종목을 1분마다 다시 판정 — 스윙 엔진은 10시에 닫혀 대기 종목이 그대로 버려지던 것.
        15:20 지나면 buy_tunnel.pending()이 skip으로 닫음."""
        if time.time() - getattr(self, "_tunnel_retry_ts", 0) < 60:
            return
        self._tunnel_retry_ts = time.time()
        try:
            import buy_tunnel
            if buy_tunnel.mode() != "on":
                return
            items = buy_tunnel.pending("daybot")
        except Exception:
            return
        for it in items:
            code, a = it["code"], it.get("args") or {}
            if code in self.positions or code in self._pending_orders or code in self.sold_today:
                continue
            price = self._get_current_price(code)
            if price <= 0:
                continue
            src = a.get("swing_src") or ""
            if src:
                self._swing_src_hint = getattr(self, "_swing_src_hint", {})
                self._swing_src_hint[code] = src
            ok = self._do_buy(code, it.get("name") or self._name(code), price, a.get("source_tier") or it.get("engine") or "",
                              amount_cap=int(a.get("amount_cap") or 0))
            if ok and src:                                 # ★ 12-25 대기 뒤 산 스윙 종목도 출처 남김(반작용 칸 셈·성적표)
                with self._positions_lock:
                    if code in self.positions:
                        self.positions[code]["swing_src"] = src
                try:                                       # ★ 아라 #34③: 후보 기록도(_wait = 터널 대기 뒤 매수 — 01-16 따로 성적)
                    self.db.log_candidate(code, it.get("name") or self._name(code), f"swing_{src}_wait", price, 0.0,
                                          bought=True, skip_reason="")
                except Exception:
                    pass

    def _do_buy(self, code: str, name: str, price: float, source_tier: str,
                is_last_slot: bool = False, amount_cap: int = 0) -> bool:
        with self._order_guard():                         # ★ 12-06 아라 1-3 — 보충매수와 같은 현금을 동시에 보지 않게
            return self._do_buy_locked(code, name, price, source_tier, is_last_slot, amount_cap)

    def _do_buy_locked(self, code: str, name: str, price: float, source_tier: str,
                       is_last_slot: bool = False, amount_cap: int = 0) -> bool:
        self._last_buy_fail = ""
        if code in self.positions or code in self._pending_orders:      # ★ 12-25 아라 #30③: 두 엔진이 같은 종목을 동시에
            self._buy_fail(code, "이미 보유·주문 중")
            return False
        _why = self._pace_block()               # ★ 12-15 해제 뒤 나눠 사기 — 엔진 앞에서도 보지만 마지막 안전망
        if _why:
            self._buy_fail(code, _why)
            return False
        import never_buy
        if never_buy.blocked(code):             # ★ 12-16 대장 '아무리 좋아도 사지 말자'(유한양행)
            self._buy_fail(code, "매수 금지 종목")
            return False
        psbl_cash = self.api.get_psbl_order_cash(code, price)
        min_cash = LAST_SLOT_MIN_CASH if (is_last_slot or amount_cap) else MIN_ANALYSIS_CASH
        if psbl_cash < min_cash:
            self._buy_fail(code, f"현금부족({psbl_cash // 10000}만<{min_cash // 10000}만)")
            return False
        # ★ 12-07 대장: 마지막 슬롯도 '남은 현금 전부'가 아니라 20만 이상 ~ 종목당 최대 금액까지(하한만 20만으로 낮춤)
        amount = min(BUY_AMT_PER_SLOT, psbl_cash)
        breadth = self._market_breadth()
        if amount_cap:                                   # ★ 10-26 하락장 1슬롯 — 고정 금액(약한 장 절반 안 곱함)
            amount = min(amount_cap, psbl_cash)
        elif WEAK_MARKET_RATIO < 1 and breadth is not None and not market_regime.is_strong(breadth):
            # ★ 2026-10-12 — 마지막 슬롯(가용현금 전부)에도 절반만 곱해 89.5만이 나갔음(상신이디피,
            #   대장 지적 "약한 장인데 89.5만"). 약한 장은 "종목당 100만 → 50만"이라 마지막 슬롯도
            #   100만 한도를 먼저 건 뒤 절반.
            amount = int(min(amount, BUY_AMT_PER_SLOT) * WEAK_MARKET_RATIO)
            print(f"📏 [daybot] 약한 장(20일선 위 {breadth:.0f}%) — {code} 매수금 {amount:,}원으로 축소")
        _ok, amount = self._tunnel_gate(code, name, price, source_tier, amount, psbl_cash, amount_cap)   # ★ 12-25 매수 터널
        if not _ok:
            return False
        ok, orgno, odno, qty = self.api.buy(
            code, price, amount, code_name_map=self.code_name_map,
            psbl_cash=psbl_cash, round_over=BUY_ROUND_OVER,       # ★ 12-08 고가주 반올림(sbot과 같게)
        )
        if not ok or qty <= 0:
            self._buy_fail(code, "주문실패·수량0")
            return False
        try:
            import buy_tunnel
            buy_tunnel.mark_bought("daybot", code, qty, price)
        except Exception:
            pass

        now = now_hms()
        with self._positions_lock:
            self.positions[code] = {
                "entry_price": price, "qty": qty, "buy_time": now,
                "source_tier": source_tier, "buy_tag": source_tier,
                "peak_price": None,   # +2.5% 도달 전까지는 None(트레일링 미활성)
                "buy_ts": time.time(),  # ★ 수동매도 오탐 방지 가드용(아래 _check_manual_sells)
                "held_trading_days": 0,  # ★ 보유기한청산용 — 실제 영업일만 셈(아래 일일초기화 참고)
                # ★ 2026-10-06 — 목표금액(amount) 저장. _run_amount_topup()이
                #   실제 체결금액과 비교해 미달분을 판단하는 데 씀.
                "target_amount": amount,
            }
            self.code_name_map[code] = name
        self._pending_orders[code] = (orgno, odno, qty, time.time())
        self._ws.subscribe_price(code)

        self.db.save_buy(code, price, qty, stock_name=name, buy_tag=source_tier)
        try:
            import weather_control
            weather_control.pace_record(BOT_STATE_FILE, now_hms()[:5].replace(":", ""))   # ★ 12-15 나눠 사기용 매수 시각
        except Exception as e:
            print(f"⚠️ [daybot] 나눠 사기 기록 오류: {e}")
        if _master_upsert:
            _master_upsert(bot_type="daybot", code=code, stock_name=name,
                            entry_price=price, current_price=price, qty=qty,
                            buy_time=now, buy_tag=source_tier)

        self._notify(f"🚀 [daybot] 매수 {code}({name}) | {qty}주 @{price:,.0f}원 | [{source_tier}]")
        print(f"🚀 [daybot] 매수 {code}({name}) | {qty}주 @{price:,.0f}원 | [{source_tier}]")
        return True

    def _run_amount_topup(self):
        """★ 2026-10-06 대장 지정 — 1차매수가 목표금액(target_amount)의
        AMOUNT_TOPUP_MIN_FILL_RATIO 미만만 체결된 경우, 가격이 매수가
        대비 오르지 않았으면(동일가 또는 이하만 — 추격매수 방지) 부족분을
        재매수해서 최대한 목표금액에 채운다. 종목당 하루 1회만(topup_done)."""
        # ★ 12-08 아라 B-4: 동시호가(15:20~15:30)엔 주문이 거부돼 '실패 → 영구 포기'가 됐음, 손실 한도도 안 봤음
        if "1520" <= now_hhmm() < "1530" or self._daily_loss_hit():
            return
        for code, pos in list(self.positions.items()):
            if pos.get("topup_done"):
                continue
            if code in self._sell_verify or code in self._cancel_reconcile or code in self._pending_orders:
                continue  # 매도/취소 확인·첫 주문 체결 대기중 — 건드리지 않음
            target = pos.get("target_amount", 0)
            if target <= 0:
                pos["topup_done"] = True
                continue
            entry = pos.get("entry_price", 0)
            qty   = pos.get("qty", 0)
            if entry <= 0 or qty <= 0:
                continue
            filled = entry * qty
            if filled >= target * AMOUNT_TOPUP_MIN_FILL_RATIO:
                pos["topup_done"] = True
                continue

            mdata = self.api.get_market_data(code)
            try:
                current = float(mdata.get("stck_prpr", 0) or 0) if mdata else 0
            except (TypeError, ValueError):
                current = 0
            if current <= 0:
                continue
            if current > entry:
                # ★ 대장 지정 — "동일가나 이하"만 재매수. 오르면 추격매수가
                #   되니 이번 루프는 건너뛰고 다음 루프에 재확인(가격이
                #   내려오면 그때 보충).
                continue

            # ★ 12-06 아라 검토(1-3): 보충매수(메인 루프)와 신규 매수 엔진(스캔 스레드)이 같은 현금을 동시에 보지 않게 주문 잠금
            with self._order_guard():                       # 현금 확인 → 주문까지 한 번에
                psbl_cash = self.api.get_psbl_order_cash(code, current)
                if psbl_cash < MIN_ANALYSIS_CASH:
                    continue
                shortfall = min(int(target - filled), psbl_cash)
                if shortfall < current:
                    pos["topup_done"] = True
                    continue

                name = self._name(code)
                print(f"🔁 [daybot] {code}({name}) 부족분 보충매수 — "
                      f"목표{target:,}원 중 {filled:,.0f}원만 체결 → {shortfall:,}원 보충 시도 "
                      f"(현재가 {current:,.0f} <= 매수가 {entry:,.0f})")
                ok, orgno, odno, add_qty = self.api.buy(
                    code, current, shortfall, code_name_map=self.code_name_map,
                    psbl_cash=psbl_cash,
                )
            if ok and add_qty > 0:
                with self._positions_lock:
                    old_qty = self.positions[code]["qty"]
                    old_avg = self.positions[code]["entry_price"]
                    new_qty = old_qty + add_qty
                    new_avg = (old_avg * old_qty + current * add_qty) / new_qty
                    self.positions[code]["qty"]         = new_qty
                    self.positions[code]["entry_price"]  = new_avg
                    self.positions[code]["topup_done"]   = True
                    # ★ 2026-11-13 (제미나이 리뷰 1번) — 보충매수도 미체결 감시에 등록. 예전엔 접수만 되면 수량을 올리고
                    #   _pending_orders에 안 넣어서, 안 잡힌 주문이 취소 없이 남았다가 나중에 체결되면 '대장 추가매수'로
                    #   오인·잔고 대조는 줄어든 수량을 '수동일부매도'로 잘못 기록했음. 취소되면 기존 취소→실잔고 대조
                    #   (_reconcile_cancelled_buys)가 실제 체결 수량·평단으로 되살림.
                    # ★ 12-06 아라 검토(1-3): 보충매수 표시(+보충 전 수량·평단) — 취소돼도 본 물량은 감시에서 안 빼게
                    self._pending_orders[code] = (orgno, odno, add_qty, time.time(), {"topup": True, "qty": old_qty, "avg": old_avg})
                self.db.update_open_buy(code, qty=new_qty, buy_price=new_avg)
                if _master_upsert:
                    _master_upsert(bot_type="daybot", code=code, stock_name=name,
                                    entry_price=new_avg, current_price=current, qty=new_qty,
                                    buy_tag=pos.get("buy_tag", ""))
                self._notify(f"🔁 [daybot] {code}({name}) 보충매수 {add_qty}주 @{current:,.0f}원 "
                             f"— 평단 {new_avg:,.0f}원, {new_qty}주")
            else:
                pos["topup_done"] = True  # 실패시 이번 포지션은 더 재시도 안 함

    def _do_sell(self, code: str, qty: int, reason: str, price: float) -> bool:
        """매도주문 접수까지만 처리하고 bool 반환.
        ★ 2026-10-06 — 기존엔 api.sell()의 True(=접수)를 체결로 간주해
        바로 포지션을 지우고 DB에 매도를 기록했음. 애프터장 지정가가 안
        잡히면 주식은 계좌에 남았는데 감시만 끊기는 구조라, 이제 장부 반영은
        _verify_sells()가 SELL_VERIFY_SEC 뒤 실계좌로 체결을 확인한 다음에 한다."""
        name = self._name(code)
        fail = self._sell_fail.get(code)
        if fail and time.time() < fail["until"]:
            return False

        # ★ 2026-10-08 대장 지정 — 정규장 끝(15:20) 이후엔 매도 시도 자체를
        #   보류. 장종료동시마감/애프터마켓은 주문코드가 불안정해(위 주석
        #   참고) 재시도해도 계속 거부되니, 다음 정규장까지 조용히 대기만
        #   한다. 프리장(08:00~09:00, 기존 62코드 경로)은 그대로 둠 —
        #   오늘 문제는 장마감 쪽이라 거기만 막음.
        if sell_closed(now_hhmm()):
            self._sell_fail[code] = {"count": 0, "until": time.time() + SELL_FAIL_RETRY_SEC}
            return False
        # ★ 12-23 대장 "프리장과 애프터장은 익절만"(sbot 로보티즈 12-22 19:44 애프터장 손절 계기, daybot도 같이) —
        #   장외엔 평단 아래 자동 매도(손절·기한정리·트레일링이 손실인 것) 보류 → 다음 정규장(09:00)에서. 대장 즉시매도는 그대로.
        try:
            import market_hours as _mh
            _ep = float(self.positions.get(code, {}).get("entry_price") or 0)
            if _mh.offhours_loss_block(now_hhmm(), _ep, price, reason):
                self._sell_fail[code] = {"count": 0, "until": time.time() + SELL_FAIL_RETRY_SEC}
                print(f"⏸️ [daybot] {name}({code}) {reason} — 장외라 손절 보류(익절만), 정규장에서 다시 판단")
                return False
        except Exception as e:
            print(f"⚠️ [daybot] 장외 손절 보류 판정 오류(그대로 진행): {e}")

        # 프리장(NXT 지정가 — kis_api가 NXT 현재가 -2호가로 냄)은 현재가를 넘기고, 정규장은
        # 시장가, 애프터장은 kis_api가 현재가-3호가로 체결보장가를 합성(price=0).
        order_price = int(price) if now_hhmm() < "0900" else 0
        ok = self.api.sell(code, qty, price=order_price)
        if not ok and (now_hhmm() < "0900" or now_hhmm() >= AFTER_SELL_START):
            # ★ 11-04 프리장·애프터장은 NXT 종목만·08:50~09:00은 주문 자체가 안 됨 — 그 시간 실패는 조용히 다시(알림 X)
            self._sell_fail[code] = {"count": 0, "until": time.time() + SELL_FAIL_RETRY_SEC}
            return False
        if not ok:
            count = (fail or {}).get("count", 0) + 1
            self._sell_fail[code] = {"count": count, "until": time.time() + SELL_FAIL_RETRY_SEC}
            print(f"⚠️ [daybot] 매도 실패 {code} ({count}회째) — {SELL_FAIL_RETRY_SEC}초 뒤 재시도")
            # ★ 손절이 막혀있는데 아무도 모르는 상황 방지 — 첫 실패와 이후
            #   10회마다 critical 알림(매5초 스팸은 위 백오프로 차단).
            if count == 1 or count % 10 == 0:
                self._notify(f"🚨 [daybot] 매도 실패 {code}({name}) {count}회째 | {reason}\n"
                             f"   {SELL_FAIL_RETRY_SEC}초마다 재시도 중 — 계속되면 HTS로 직접 확인해줘",
                             critical=True)
            return False
        self._sell_fail.pop(code, None)

        with self._positions_lock:
            pos = self.positions.pop(code, {})
        entry_price = pos.get("entry_price", price)
        # ★ 2026-10-02 대장 지정 — sbot/sbo2/cbot과 동일 정책(09-21 통일)으로
        #   맞춤: 손실/본절(수익 없음)로 판 종목만 당일 재매수 금지, 소규모
        #   익절이라도 수익 났으면 당일 재매수 허용(회전매매 취지상 같은
        #   종목이 다시 신호를 줄 수 있음). reason 문자열 매칭이 아니라
        #   실제 손익 부호로 판단(sbot.py와 동일 이유).
        is_loss = price <= entry_price

        _o = getattr(self.api, "last_sell_order", None) or {}
        self._sell_verify[code] = {
            "ts": time.time(), "pos": pos, "qty": qty,
            "price": price, "reason": reason,
            "order": _o if _o.get("code") == code else {},     # ★ 12-06 아라 검토(1-1) — 미체결분 취소용 주문번호
        }
        self._pending_orders.pop(code, None)
        if is_loss:
            self.sold_today[code] = now_hms()
        self._ws.unsubscribe_price(code)

        emoji = "💔" if is_loss else "💰"
        self._notify(f"{emoji} [daybot] 매도 {code}({name}) | {reason} @{price:,.0f}원")
        print(f"{emoji} [daybot] 매도 {code}({name}) | {reason} @{price:,.0f}원")
        return True

    def _do_partial_sell(self, code: str, rate: float, price: float,
                         ratio: float = FIRST_TP_RATIO, label: str = "1차익절30%") -> bool:
        """★ 2026-10-12 — 1차 익절(+5%) 30%. 접수되면 추적 수량을 바로 줄이고(트레일링은 나머지로),
        장부 기록은 _verify_partials()가 SELL_VERIFY_SEC 뒤 잔고로 체결을 확인한 다음에 한다.
        한 번 시도하면(실패·건너뜀 포함) 그 포지션에선 다시 안 함 — 트레일링이 본 업무."""
        pos = self.positions.get(code)
        if not pos:
            return False
        qty  = int(pos.get("qty", 0))
        part = int(qty * ratio)
        if part < 1 and qty >= 2:            # ★ 12-08 아라 B-6: 2~3주면 30%가 0주라 건너뛰었음 → 리나처럼 1주
            part = 1
        if part < 1 or qty - part < 1 or code in self._partial_verify:
            pos["partial_done"] = True
            return False
        hh = now_hhmm()
        if sell_closed(hh):
            return False
        fail = self._sell_fail.get(code)
        if fail and time.time() < fail["until"]:
            return False
        # ★ 11-27 대장 "프리장에서도 매도 되잖아" — 프리장·애프터장(NXT 지정가)도 1차 익절. 그 시간 실패(NXT 없는 종목 등)는
        #   partial_done 안 걸고 SELL_FAIL_RETRY_SEC 뒤 다시(정규장 열리면 시장가로 나감). 정규장 실패만 '건너뛰고 전량 트레일링'.
        ext = hh < "0900" or hh >= AFTER_SELL_START
        reason = f"{label}({rate:+.2f}%)"
        if not self.api.sell(code, part, price=int(price) if hh < "0900" else 0):
            if ext:
                self._sell_fail[code] = {"count": 0, "until": time.time() + SELL_FAIL_RETRY_SEC}
                return False
            pos["partial_done"] = True
            print(f"⚠️ [daybot] {label} 주문 실패 {code} — 건너뛰고 전량 트레일링")
            return False
        pos["partial_done"] = True
        with self._positions_lock:
            pos["qty"] = qty - part
        _o = getattr(self.api, "last_sell_order", None) or {}
        self._partial_verify[code] = {"ts": time.time(), "qty": part, "price": price, "reason": reason,
                                      "order": _o if _o.get("code") == code else {},   # ★ 12-06 미체결분 취소용
                                      "entry_price": pos.get("entry_price", price),
                                      "buy_tag": pos.get("buy_tag", "")}
        msg = f"💰 [daybot] {label} {code}({self._name(code)}) {part}주 @{price:,.0f}원 — 나머지 {qty - part}주 트레일링"
        self._notify(msg)
        print(msg)
        return True

    def _verify_partials(self, real_pos: dict):
        """1차 익절 체결 확인 — 잔고가 추적 수량보다 많으면 그만큼 미체결로 보고 되돌림."""
        now_ts = time.time()
        for code, v in list(self._partial_verify.items()):
            if now_ts - v.get("ts", 0) < SELL_VERIFY_SEC:
                continue
            self._partial_verify.pop(code, None)
            part = int(v.get("qty", 0))
            unfilled = 0
            if code not in self.positions and code not in self._sell_verify:
                # ★ 2026-11-13 (제미나이 리뷰 4번) — 1차익절 확인 전에 나머지가 이미 다 팔려 정리됐으면, 실잔고에 남은
                #   주식이 곧 1차익절 미체결분 → 그만큼 빼고 기록(예전엔 0으로 보고 미체결분까지 '체결'로 기록).
                #   (전량 매도 확인(_sell_verify)이 아직 진행 중이면 그쪽이 잔고를 처리하므로 여기선 안 셈)
                unfilled = max(0, min(part, int(real_pos.get(code, {}).get("qty", 0))))
            if code in self.positions:
                real = int(real_pos.get(code, {}).get("qty", 0))
                unfilled = max(0, min(part, real - int(self.positions[code].get("qty", 0))))
                if unfilled:
                    self._cancel_open_sell(code, v.get("order") or {}, unfilled)                 # ★ 12-06 걸린 주문부터 취소
                    with self._positions_lock:
                        self.positions[code]["qty"] += unfilled
                    self._notify(f"⚠️ [daybot] {code}({self._name(code)}) 1차익절 {unfilled}/{part}주 미체결 "
                                 f"— 다시 감시", critical=True)
            filled = part - unfilled
            if filled <= 0:
                continue
            self.db.save_sell(code, v["price"], v["reason"], sold_qty=filled)
            if _master_record:
                _master_record(bot_type="daybot", code=code, stock_name=self._name(code),
                               buy_price=v.get("entry_price", v["price"]), sell_price=v["price"],
                               qty=filled, sell_reason=v["reason"], buy_tag=v.get("buy_tag", ""),
                               is_partial=True)   # ★ 11-13 (리뷰 5번) 분할매도 — 거래 건수·승률에서 빼고 수익 금액엔 포함

    def _record_sell(self, code: str, v: dict, sold_qty: int, remain_qty: int):
        """체결이 확인된 매도분을 DB/master_db에 반영(_verify_sells 전용)."""
        name = self._name(code)
        pos  = v.get("pos", {})
        entry_price = pos.get("entry_price", v["price"])
        self.db.save_sell(code, v["price"], v["reason"],
                          sold_qty=0 if remain_qty <= 0 else sold_qty)
        if _master_record:
            _master_record(bot_type="daybot", code=code, stock_name=name,
                            buy_price=entry_price,
                            sell_price=v["price"], qty=sold_qty, sell_reason=v["reason"],
                            buy_tag=pos.get("buy_tag", ""))
        if _master_remove and remain_qty <= 0:
            _master_remove("daybot", code)

    def _readopt(self, code: str, pos: dict, qty: int, why: str):
        """체결 안 된 수량을 다시 감시 대상으로 되살린다."""
        pos = dict(pos)
        pos["qty"] = qty
        with self._positions_lock:
            self.positions[code] = pos
        self._ws.subscribe_price(code)
        if _master_upsert:
            _master_upsert(bot_type="daybot", code=code, stock_name=self._name(code),
                            entry_price=pos.get("entry_price", 0),
                            current_price=pos.get("entry_price", 0), qty=qty,
                            buy_time=pos.get("buy_time", ""), buy_tag=pos.get("buy_tag", ""))
        msg = f"⚠️ [daybot] {code}({self._name(code)}) {why} — {qty}주 다시 감시 시작"
        self._notify(msg, critical=True)
        print(msg)

    def _check_pending_orders(self):
        """미체결 주문이 PENDING_ORDER_TIMEOUT_SEC 이상 지나면 취소 시도.
        취소 성공(=진짜 미체결) → 포지션/pending 정리, 실패(=이미 체결됨)
        → pending만 정리(포지션은 정상 유지). 부분체결 대비 웹소켓
        체결통보(H0STCNI0)가 알고 있는 실제 체결수량으로 qty 보정
        (ws.positions는 코드별 dict라 daybot이 산 종목 조회는 대원전선과
        섞일 위험 없음 — "모르는 종목 자동입양" 문제와는 다른 얘기)."""
        now_ts = time.time()
        for code, (orgno, odno, qty, placed_ts, *_extra) in list(self._pending_orders.items()):
            _meta = _extra[0] if _extra and isinstance(_extra[0], dict) else {}
            if now_ts - placed_ts < PENDING_ORDER_TIMEOUT_SEC:
                continue
            if not odno:
                self._pending_orders.pop(code, None)
                continue
            ok = self.api.cancel_order(orgno, odno, code, qty)
            if ok and _meta.get("topup"):
                # ★ 12-06 아라 검토(1-3): 보충매수만 취소된 것 — 본 물량은 그대로 감시, 수량·평단은 실잔고로 맞춤
                real = {}
                try:
                    real = (self.api.get_current_positions(force=True) or {}).get(code) or {}
                except Exception:
                    pass
                rq, ra = int(real.get("qty", 0) or 0), float(real.get("entry_price", 0) or 0)
                with self._positions_lock:
                    if code in self.positions:
                        self.positions[code]["qty"] = rq if rq > 0 else _meta.get("qty", self.positions[code]["qty"])
                        self.positions[code]["entry_price"] = ra if (rq > 0 and ra > 0) else _meta.get("avg", self.positions[code]["entry_price"])
                if code in self.positions:
                    self.db.update_open_buy(code, qty=self.positions[code]["qty"], buy_price=self.positions[code]["entry_price"])
                print(f"🚫 [daybot] 보충매수 미체결 취소: {code} — 본 물량 유지({self.positions.get(code, {}).get('qty')}주)")
                self._pending_orders.pop(code, None)
                continue
            if ok:
                print(f"🚫 [daybot] 미체결 취소: {code} — {SELL_VERIFY_SEC}초 뒤 부분체결 확인")
                # ★ 2026-10-06 — 취소 "성공"은 남은 수량을 취소했다는 뜻일 뿐,
                #   그 전에 일부가 체결됐을 수 있음(QTY_ALL_ORD_YN=Y). 기존엔
                #   여기서 바로 포지션/DB를 통째로 지워서 부분체결분이 감시
                #   없이 계좌에 남았음. 이제 _reconcile_cancelled_buys()가
                #   실계좌 잔고로 체결수량을 확인한 뒤 되살리거나(void_buy 대신
                #   수량 보정) 정말 0주면 그때 정리한다(0035S0 유령거래 정리
                #   취지는 그대로 유지).
                with self._positions_lock:
                    pos = self.positions.pop(code, None)
                if pos is not None:
                    self._cancel_reconcile[code] = {"ts": time.time(), "pos": pos}
            else:
                real_qty = self._ws.positions.get(code, {}).get("qty")
                if real_qty and code in self.positions:
                    self.positions[code]["qty"] = real_qty
            self._pending_orders.pop(code, None)

    # ============================================================
    # 실계좌 잔고 대조 (수동매도 감지 + 매도체결 확인 + 취소후 부분체결)
    # ============================================================
    def _verify_due_items(self) -> list:
        now_ts = time.time()
        return [code for code, v in list(self._sell_verify.items()) + list(self._cancel_reconcile.items())
                + list(self._partial_verify.items())
                if now_ts - v.get("ts", 0) >= SELL_VERIFY_SEC]

    def _reconcile_due(self) -> bool:
        since = time.time() - self._last_manual_check_ts
        if since >= MANUAL_SELL_CHECK_INTERVAL_SEC:
            return bool(self.positions or self._sell_verify or self._cancel_reconcile or self._partial_verify)
        return since >= RECONCILE_MIN_INTERVAL_SEC and bool(self._verify_due_items())

    def _reconcile_with_account(self):
        """MANUAL_SELL_CHECK_INTERVAL_SEC 주기(검증 대기건이 만기되면 더
        빨리)로 실계좌 잔고를 한 번 조회해 세 가지를 같이 처리한다."""
        # 체결 확인이 걸린 경우만 60초 캐시를 무시(그 외엔 기존처럼 캐시 허용)
        real_pos = self.api.get_current_positions(force=bool(self._verify_due_items()))
        if real_pos is None:
            return  # API 실패 — 다음 체크에서 재시도, 기존 상태 유지

        # ★ sbot과 동일한 {} 방어 — 한투가 오류 시 빈 dict를 주는 경우가 있어,
        #   추적중인 게 있는데 {}면 바로 믿지 않는다(이 계좌엔 대원전선이
        #   상주해서 진짜 0종목일 가능성도 낮음). 연속 N회면 그때는 신뢰.
        tracking = self.positions or self._sell_verify or self._cancel_reconcile or self._partial_verify   # ★ 12-08 아라 B-9
        if real_pos == {} and tracking:
            self._empty_balance_streak += 1
            if self._empty_balance_streak < EMPTY_BALANCE_TRUST_AFTER:
                print(f"⚠️ [daybot] 잔고조회 빈값 {self._empty_balance_streak}회 — API오류로 보고 이번 대조 스킵")
                return
        else:
            self._empty_balance_streak = 0

        self._check_manual_sells(real_pos)
        self._verify_partials(real_pos)        # _verify_sells보다 먼저(같은 종목 전량매도가 뒤따른 경우)
        self._verify_sells(real_pos)
        self._reconcile_cancelled_buys(real_pos)

    def _in_flight(self) -> set:
        """★ 12-06 아라 검토(1-3): 매도 체결 확인·매수 취소 대조 중인 종목 — 그 사이 같은 종목을 또 사지 않게."""
        return set(getattr(self, "_sell_verify", {}) or {}) | set(getattr(self, "_cancel_reconcile", {}) or {})

    def _order_guard(self):
        """★ 12-06 매수 주문 잠금(보충매수·신규 엔진 공용). 테스트용 가짜 봇엔 잠금이 없으면 그냥 통과."""
        lk = getattr(self, "_order_lock", None)
        if lk is None:
            import contextlib
            return contextlib.nullcontext()
        return lk

    def _cancel_open_sell(self, code: str, order: dict, qty: int):
        """★ 12-06 아라 검토(1-1): 미체결로 되살리기 전에 호가창에 남은 매도 주문을 취소 — 안 하면 그 주문이 잔고를 묶어
        다시 팔 때 '매도가능수량 부족'으로 거부됨(프리장·애프터장 지정가에서 생김). 주문번호 없으면 그냥 넘어감."""
        if not order.get("odno") or qty <= 0:
            return False
        try:
            ok = self.api.cancel_order(order.get("orgno", ""), order["odno"], code, qty, excg=order.get("excg"))
            print(f"🚫 [daybot] {code} 미체결 매도 {qty}주 주문 취소 {'성공' if ok else '실패(이미 체결·취소됐을 수 있음)'}")
            return ok
        except Exception as e:
            print(f"⚠️ [daybot] {code} 미체결 매도 취소 오류: {e}")
            return False

    def _verify_sells(self, real_pos: dict):
        now_ts = time.time()
        for code, v in list(self._sell_verify.items()):
            if now_ts - v.get("ts", 0) < SELL_VERIFY_SEC:
                continue
            self._sell_verify.pop(code, None)
            ordered = int(v.get("qty", 0))
            remain  = int(real_pos.get(code, {}).get("qty", 0))
            if code in self.positions:
                # 그 사이 같은 종목을 새로 산 경우 — 잔고로는 구분이 안 되니 전량체결로 본다
                remain = 0
            if remain > 0:
                self._cancel_open_sell(code, v.get("order") or {}, min(remain, ordered))   # ★ 12-06 걸린 주문부터 취소
            if remain <= 0:
                self._record_sell(code, v, sold_qty=ordered, remain_qty=0)
            elif remain < ordered:
                self._record_sell(code, v, sold_qty=ordered - remain, remain_qty=remain)
                self._readopt(code, v.get("pos", {}), remain,
                              f"매도주문 일부만 체결({ordered - remain}/{ordered}주)")
            else:
                self._readopt(code, v.get("pos", {}), remain,
                              f"매도주문({v.get('reason', '')}) 후에도 잔고에 그대로 남아있음(미체결)")

    def _reconcile_cancelled_buys(self, real_pos: dict):
        now_ts = time.time()
        for code, v in list(self._cancel_reconcile.items()):
            if now_ts - v.get("ts", 0) < SELL_VERIFY_SEC:
                continue
            self._cancel_reconcile.pop(code, None)
            filled = int(real_pos.get(code, {}).get("qty", 0))
            if filled > 0 and code not in self.positions:
                pos = dict(v.get("pos", {}))
                avg = float(real_pos[code].get("entry_price", 0) or 0)
                if avg > 0:
                    pos["entry_price"] = avg
                self.db.update_open_buy(code, qty=filled, buy_price=pos.get("entry_price"))
                self._readopt(code, pos, filled, "미체결 취소 전에 일부 체결돼 있었음")
            else:
                # ★ 2026-09-30: 취소된 매수는 실제 거래가 아니므로 DB/
                #   master_db 기록도 같이 정리(0035S0 유령거래 실사례)
                self._ws.unsubscribe_price(code)
                self.db.void_buy(code)
                if _master_remove:
                    _master_remove("daybot", code)

    def _master_manual(self, code: str, pos: dict, sell_price: float, qty: int, reason: str):
        """★ 2026-10-13: 수동매도도 master_trades에 — 안 넣어서 저녁 성적표·합산 손실 한도에서 빠졌음(대장 지적, 가온전선)"""
        if not (_master_record and qty and sell_price and pos.get("entry_price")):
            return
        try:
            _master_record(bot_type="daybot", code=code, stock_name=self._name(code),
                           buy_price=pos["entry_price"], sell_price=sell_price, qty=qty,
                           sell_reason=reason, buy_tag=pos.get("buy_tag", ""))
        except Exception as e:
            print(f"⚠️ master_db 기록 오류: {e}")

    def _adopt_manual_add(self, code: str, real_qty: int, real_avg: float):
        """★ 2026-10-27 대장 — "같이 관리해야 해": daybot 종목을 대장이 HTS로 더 사면(한미반도체 2주 → 3주)
        예전엔 늘어난 수량을 몰라서 매도 때 daybot 수량만 팔고 대장 몫이 계좌에 남았음 → 잔고 수량·평단으로 맞춰 같이 관리.
        daybot 자기 주문이 걸려 있으면(체결 대기·매도 확인·1차익절 확인·취소 정리) 호출부에서 건너뜀."""
        with self._positions_lock:
            pos = self.positions.get(code)
            if not pos:
                return
            old_qty = int(pos.get("qty", 0))
            avg = real_avg or pos.get("entry_price", 0)
            pos["qty"], pos["entry_price"] = real_qty, avg
        name = self._name(code)
        self.db.update_open_buy(code, qty=real_qty, buy_price=avg)
        if _master_upsert:
            _master_upsert(bot_type="daybot", code=code, stock_name=name, entry_price=avg,
                            current_price=avg, qty=real_qty, buy_tag=pos.get("buy_tag", ""))
        print(f"🔍 [daybot] 수동 추가매수 감지: {code} {old_qty}→{real_qty}주, 평단 {avg:,.0f}원")
        self._notify(f"➕ [daybot] {code}({name}) 대장 추가매수 반영 {old_qty}→{real_qty}주 · 평단 {avg:,.0f}원 "
                     f"— 손절·트레일링을 {real_qty}주 전체에 적용")

    def _check_manual_sells(self, real_pos: dict):
        """★ 2026-10-01 대장 지정 — 대장이 HTS/MTS로 daybot 보유종목을
        직접 매도할 계획이라 sbot의 수동매도 감지 패턴을 이식(bots/sbot.py
        참고). daybot이 추적 중인 포지션이 실계좌에서 사라졌으면 수동매도로
        간주 — DB/master_db 정리 + 재매수 허용(sold_today 등록 안 함).
        ★ 2026-10-06 — 일부만 판 경우(잔고 수량 < 추적 수량)도 수량을 맞춤.
        안 그러면 손절 때 원래 수량으로 주문이 나가 "주문가능수량 초과"로
        계속 거부됐음."""
        if not self.positions:
            return

        now_ts = time.time()
        manual_sold = []
        for code in list(self.positions.keys()):
            buy_ts = self.positions[code].get("buy_ts", 0)
            if now_ts - buy_ts < BUY_SYNC_GUARD_SEC:
                continue  # 매수직후 — 실계좌 반영 지연일 수 있어 스킵
            if code in real_pos:
                real_qty = int(real_pos[code].get("qty", 0))
                old_qty  = int(self.positions[code].get("qty", 0))
                if 0 < real_qty < old_qty:
                    mdata = self.api.get_market_data(code) or {}
                    try:
                        sell_price = float(mdata.get("stck_prpr", 0) or 0)
                    except (TypeError, ValueError):
                        sell_price = 0.0
                    sell_price = sell_price or self.positions[code].get("entry_price", 0)
                    self.db.save_sell(code, sell_price, "수동일부매도", sold_qty=old_qty - real_qty)
                    self._master_manual(code, self.positions[code], sell_price, old_qty - real_qty, "수동일부매도")
                    with self._positions_lock:
                        if code in self.positions:
                            self.positions[code]["qty"] = real_qty
                            # ★ 11-27 대장이 +5% 넘은(트레일링 중) 종목을 직접 일부 팔면 = 1차 익절 대신 한 것 → 봇이 또 30% 안 팖
                            #   (케이엔제이: 대장 애프터장 지정가로 7주, 봇은 NXT 없는 종목이라 월요일 09:00에 또 팔 뻔)
                            if self.positions[code].get("peak_price") is not None:
                                self.positions[code]["partial_done"] = True
                    print(f"🔍 [daybot] 수동 일부매도 감지: {code} {old_qty}→{real_qty}주")
                elif (real_qty > old_qty and code not in self._pending_orders
                      and code not in self._sell_verify and code not in self._cancel_reconcile
                      and code not in getattr(self, "_partial_verify", {})):   # 1차익절 체결 확인 중이면 잔고가 커 보임
                    self._adopt_manual_add(code, real_qty, float(real_pos[code].get("entry_price") or 0))
                continue
            manual_sold.append(code)
        if not manual_sold:
            return

        today_ymd = datetime.datetime.now().strftime("%Y%m%d")
        profit_rows = {}
        try:
            pdata = self.api.get_period_trade_profit(today_ymd, today_ymd)
            profit_rows = {r["pdno"]: r for r in pdata.get("trades", [])}
        except Exception:
            pass

        for code in manual_sold:
            print(f"🔍 [daybot] 수동매도 감지: {code} → 재매수 허용")
            old_pos = self.positions.get(code, {})
            name = self._name(code)
            row = profit_rows.get(code)
            if row and int(row.get("sll_qty", 0) or 0) > 0:
                sell_price = float(row.get("sll_pric", 0) or 0)
                buy_price  = float(row.get("pchs_unpr", 0) or 0) or old_pos.get("entry_price", 0)
                sell_qty   = int(row.get("sll_qty", 0) or 0) or old_pos.get("qty", 0)
            else:
                mdata = self.api.get_market_data(code) or {}
                try:
                    sell_price = float(mdata.get("stck_prpr", 0) or 0)
                except (TypeError, ValueError):
                    sell_price = old_pos.get("entry_price", 0)
                buy_price = old_pos.get("entry_price", 0)
                sell_qty  = old_pos.get("qty", 0)

            self.db.save_manual_trade(code, name, buy_price, sell_price, sell_qty,
                                       "수동매도", buy_tag=old_pos.get("buy_tag", "수동"))
            self._master_manual(code, dict(old_pos, entry_price=buy_price), sell_price, sell_qty, "수동매도")
            if _master_remove:
                _master_remove("daybot", code)

            with self._positions_lock:
                self.positions.pop(code, None)
            self._pending_orders.pop(code, None)
            self._ws.unsubscribe_price(code)
            # ★ 수동매도는 sold_today에 등록 안 함 — 같은날 재매수 허용(sbot과 동일 정책)

    # ============================================================
    # 종목소스 — 키움 조건검색 스캔 + 우선순위 워터폴
    # ============================================================
    def _scan_conditions(self):
        """core/kiwoom_api.py의 get_condition_codes()를 그대로 재사용
        (재구현 금지 — code_multi_tag_map이 이미 겹침추적 해줌).
        ★ 2026-10-02 — 이번 스캔에서 관측된 태그를 self._recent_tags에
        누적(+타임스탬프)하고, OVERLAP_WINDOW_SEC보다 오래된 태그는 버려서
        스캔 사이클을 넘나드는 겹침도 잡아낸다(위 OVERLAP_WINDOW_SEC
        코멘트 참고)."""
        code_name_map, code_multi_tag_map = {}, {}
        codes, cond_ok = [], set()
        use_kiwoom = SCAN_SOURCE != "python" and self.kiwoom.enabled
        if not use_kiwoom and SCAN_SOURCE == "kiwoom":
            return [], {}
        keywords = CONDITION_KEYWORDS
        # ★ 10-22 파이썬판 모드라도 파이썬판이 없는 검색식(090930타점)은 키움에 2분마다 따로 물어봄
        if self._kiwoom_only_due():
            use_kiwoom, keywords = True, KIWOOM_ONLY_KEYWORDS
            self._last_kiwoom_only = time.time()
        scan_ok = False
        if use_kiwoom:
            loop = asyncio.new_event_loop()
            try:
                codes = loop.run_until_complete(
                    self.kiwoom.get_condition_codes(
                        use_keywords=keywords,
                        code_name_map=code_name_map,
                        code_multi_tag_map=code_multi_tag_map,
                        cond_ok=cond_ok,
                        # 파이썬판이 메워주는 모드면 재시도(65초씩 대기) 없이 한 번만
                        max_retry=0 if SCAN_SOURCE in ("fallback", "union", "python") else None,
                    )
                )
                scan_ok = True
            except Exception as e:
                print(f"⚠️ [daybot] 조건검색 오류: {e}")
                self.kiwoom.reset_token()
                codes = []
            finally:
                loop.close()
        if scan_ok:
            # 파이썬판 검색식과 자동 대조용 원본 기록(실패해도 매매 영향 없음).
            # 조회 실패한 스캔은 기록 안 함 — "키움이 봤는데 0개"로 오해하지 않게
            log_kiwoom_hits(code_multi_tag_map, code_name_map, cond_ok=cond_ok)

        if SCAN_SOURCE in ("fallback", "union", "python"):
            codes = self._merge_python_hits(codes, code_multi_tag_map, code_name_map, cond_ok)
        with self._positions_lock:
            self.code_name_map.update(code_name_map)

        now_ts = time.time()
        if not hasattr(self, "_first_seen"):
            self._first_seen = {}
        for code, tags in code_multi_tag_map.items():
            self._first_seen.setdefault(code, now_ts)   # ★ 10-26 동일 순위 안에선 먼저 잡힌 순
            bucket = self._recent_tags.setdefault(code, {})
            for tag in tags:
                bucket[tag] = now_ts
        for code in list(self._recent_tags.keys()):
            bucket = self._recent_tags[code]
            for tag in list(bucket.keys()):
                if now_ts - bucket[tag] > OVERLAP_WINDOW_SEC:
                    del bucket[tag]
            if not bucket:
                del self._recent_tags[code]
                self._first_seen.pop(code, None)

        return codes, code_multi_tag_map

    def _kiwoom_only_due(self) -> bool:
        """파이썬판 모드에서 키움 전용 검색식(090930)을 물을 차례인지 — 간격 + 매분 45초 이후(1분봉이 찬 뒤)."""
        return (SCAN_SOURCE == "python" and self.kiwoom.enabled and bool(KIWOOM_ONLY_KEYWORDS)
                and time.time() - self._last_kiwoom_only >= KIWOOM_ONLY_INTERVAL_SEC
                and datetime.datetime.now().second >= KIWOOM_ONLY_MIN_SEC)

    def _merge_python_hits(self, codes: list, tag_map: dict, name_map: dict, cond_ok: set) -> list:
        """파이썬판 통과 종목을 키움 결과 형식으로 합침(SCAN_SOURCE에 따라).
        fallback: 키움에서 조회 실패한(타임아웃) 검색식만 채움 / union·python: 전부."""
        hits, names, latest = python_scan_hits()
        used = {}
        for code, tags in hits.items():
            for tag in tags:
                kiwoom_ok = any(tag in n for n in cond_ok)
                if SCAN_SOURCE == "fallback" and kiwoom_ok:
                    continue
                if tag in tag_map.get(code, []):
                    continue
                tag_map.setdefault(code, []).append(tag)
                name_map.setdefault(code, names.get(code, code))
                if code not in codes:
                    codes.append(code)
                used[tag] = used.get(tag, 0) + 1
        stale = [t for t, ts in latest.items() if ts is None]
        if used:
            print(f"🐍 [daybot] 파이썬판 후보 반영({SCAN_SOURCE}): "
                  + ", ".join(f"{t} {n}개" for t, n in used.items()))
        if stale and datetime.datetime.now().strftime("%H%M") >= "0905":
            print(f"⚠️ [daybot] 파이썬판 오늘 기록 없음: {', '.join(stale)} (리나 동작 확인)")
        return codes

    def _load_scout_tier3_picks(self) -> list:
        """day_trade_scout.py가 저장한 공유후보 JSON에서 3순위 fallback
        코드 목록을 읽는다. 오래됐으면(2시간+) 빈 리스트."""
        try:
            with open(SCOUT_CANDIDATES_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
            updated = datetime.datetime.fromisoformat(data["updated_at"])
            if (datetime.datetime.now() - updated).total_seconds() > SCOUT_STALE_SEC:
                return []
            with self._positions_lock:
                for c in data.get("candidates", []):
                    self.code_name_map.setdefault(c["code"], c["name"])
            return [c["code"] for c in data.get("candidates", [])]
        except Exception:
            return []

    def _rank_candidates(self, codes: list, code_multi_tag_map: dict):
        """★ 2026-10-03 대장 재지정 — 4개 소스(주도주검색식3/단타000/
        3개월수급 당일주도주/섹터로테이션) 기준으로 전면 재설계:
        1순위 겹침(4개 소스 중 2개 이상 동시충족) → 2순위 주도주/3개월
        수급 당일주도주 단독(★ 2026-10-05: 3개월수급도 주도주와 동급으로
        승격 — _check_spike_quality()와 10시 매수마감으로 품질 통제함)
        → 3순위 섹터 단독 → 4순위(마지막) 단타000 단독 → scout fallback
        (★ 2026-10-26: 주도주·단타000·090930 단독은 모두 2순위 동급, 먼저 잡힌 순 — 섹터 단독·scout는 그 뒤)
        (최후, 후보고갈 방지용).
        ★ 10-02엔 단타000/090930타점 단독 히트를 아예 매수 안 했는데,
        이번에 "마지막 순위"로 재활성화 — 완전 배제가 아니라 우선순위
        최하단으로 내림(섹터를 4번째 소스로 추가해 겹침 풀이 넓어진 것도
        감안).
        ★ 겹침 판정은 이번 스캔의 code_multi_tag_map이 아니라
        self._recent_tags(스캔 여러 사이클 누적, OVERLAP_WINDOW_SEC 윈도우)
        사용 — 사이클이 갈려도 겹침을 놓치지 않게(10-02 동국산업 사례).
        반환값: (순위리스트, {code: source_label})."""
        sector_codes = self._get_sector_rotation_boost_codes()

        tier1, tier2, tier3, tier4 = [], [], [], []
        source_label = {}
        # ★ 2026-10-26 대장 지정 — "겹침만 최우선, 주도주·단타000·090930은 동일선상(그래야 평가가 정확)".
        #   단독 3개는 한 줄(tier2)에 두고 먼저 잡힌 순서로 — 검색식 조회 순서가 순위를 정하지 않게.
        for code in codes:
            tags = set(self._recent_tags.get(code, {}).keys()) or set(code_multi_tag_map.get(code, []))
            if code in sector_codes:
                tags = tags | {"섹터"}
            if len(tags) >= 2:
                tier1.append(code)
                source_label[code] = "tier1_overlap"
            elif tags == {"주도주검색식3"}:
                tier2.append(code)
                source_label[code] = "tier2_주도주"
            elif tags == {COND_3MONTH_LEADER}:
                # ★ 2026-10-05 대장 지정 — "3개월수급 당일주도주" 단독
                #   히트를 주도주검색식3과 동급(tier2)으로 승격. 매집/
                #   설거지 2차 필터(_check_spike_quality)+10시 매수마감
                #   (COND_3MONTH_LEADER_BUY_CUTOFF_TIME)으로 품질을 이미
                #   따로 통제하므로 단타000/090930타점급 최하위에 둘
                #   이유가 없다는 판단.
                tier2.append(code)
                source_label[code] = "tier2_3개월수급"
            elif tags == {"섹터"}:
                tier3.append(code)
                source_label[code] = "tier3_섹터"
            elif tags == {"단타000"}:
                tier2.append(code)
                source_label[code] = "tier2_단타000"
            elif tags == {COND_0909}:
                tier2.append(code)
                source_label[code] = "tier2_090930"
        first_seen = getattr(self, "_first_seen", {})
        tier2.sort(key=lambda c: first_seen.get(c, float("inf")))

        tier5 = []
        for code in self._load_scout_tier3_picks():
            if code not in tier1 and code not in tier2 and code not in tier3 and code not in tier4:
                tier5.append(code)
                source_label[code] = "tier3_scout"

        return tier1 + tier2 + tier3 + tier4 + tier5, source_label

    def _get_sector_rotation_boost_codes(self) -> set:
        """★ 2026-10-03 — intelligence/sector_monitor.py의 detect_baton_touch()
        로 최근 5분간 "급가속"(flow_rate>30%) 테마를 찾고, 그 테마에 속한
        종목코드를 반환. _rank_candidates()가 이 결과를 "섹터" 태그로
        취급해 4개 소스(주도주검색식3/단타000/3개월수급 당일주도주/섹터)
        겹침판정과 3순위(섹터 단독) 분류에 사용(10-01 설계과제, 10-03 전면 재설계로
        모든 슬롯에 적용 — 처음엔 2번째 슬롯부터만이었는데 섹터를 정식
        소스로 승격하며 구분 없앰). 실패해도 조용히 빈 set 반환 — 이
        기능이 daybot 핵심 매수로직을 막으면 안 됨."""
        if _detect_baton_touch is None or _SECTOR_DB_PATH is None:
            return set()
        try:
            conn = _sqlite3.connect(_SECTOR_DB_PATH, timeout=5)
            signals = _detect_baton_touch(conn)
            accel_themes = {s["theme_nm"] for s in signals if "급가속" in s.get("status", "")}
            if not accel_themes:
                conn.close()
                return set()
            placeholders = ",".join("?" * len(accel_themes))
            rows = conn.execute(f"""
                SELECT DISTINCT code FROM stock_momentum
                WHERE theme_nm IN ({placeholders})
                AND ts >= datetime('now', '-10 minutes', 'localtime')
            """, tuple(accel_themes)).fetchall()
            conn.close()
            if accel_themes:
                print(f"🔥 [daybot] 섹터로테이션 감지: {', '.join(accel_themes)}")
            return {r[0] for r in rows}
        except Exception as e:
            print(f"⚠️ [daybot] 섹터로테이션 체크 오류: {e}")
            return set()

    def _check_spike_quality(self, code: str, current_price: float) -> tuple:
        """★ 2026-10-05 — "3개월수급 당일주도주"(COND_3MONTH_LEADER) 후보
        전용 2차 필터. 조건식은 거래대금만 보므로, 최근 SPIKE_LOOKBACK_DAYS
        내 최대거래대금일(스파이크)을 찾아 세 가지를 확인한다:
        기준1(캔들 모양) — 스파이크일 종가가 당일 변동폭 상위 65% 안에
        있어야 함(위꼬리 길게 달고 밀린 "설거지"면 탈락).
        기준2(눌림목 건전성) — 현재가가 스파이크 이전 수준으로 거의
        되돌아왔으면 탈락("세력이 이미 털고 나간" 정황).
        기준3(당일 상승률) — 스파이크일 전일종가 대비 등락률이
        SPIKE_MIN_DAY_RETURN_PCT 미만이면 탈락("거래대금만 터지고 주가는
        그대로"인 매물소화 실패 의심 — 대장 공유 코드 아이디어 반영).
        ★ daily는 get_daily_ohlc() 계약대로 "최신→과거" 순서가 보장돼야
        기준3의 "전일종가"(daily[spike_idx+1])가 맞게 나온다.
        데이터 부족/조회 실패시엔 통과시킨다(섹터로테이션과 동일 원칙 —
        보조 필터가 핵심 매수로직을 막으면 안 됨).
        반환: (통과여부, 사유)"""
        try:
            daily = self.api.get_daily_ohlc(code, days=SPIKE_LOOKBACK_DAYS + 30)
        except Exception as e:
            return True, f"일봉조회오류(통과): {e}"
        if len(daily) < 30:
            return True, "일봉데이터부족(통과)"

        # index 0 = 오늘(아직 형성중일 수 있어 스파이크 탐색에서 제외)
        window = daily[1:1 + SPIKE_LOOKBACK_DAYS]
        if len(window) < 10:
            return True, "스파이크 탐색기간 부족(통과)"

        spike = max(window, key=lambda r: r["close"] * r["volume"])
        spike_value = spike["close"] * spike["volume"]
        if spike_value < SPIKE_MIN_VALUE_WON:
            return True, "스파이크기준미달(조건식에서 이미 필터됨, 통과)"

        spike_idx = daily.index(spike)

        candle_range = spike["high"] - spike["low"]
        close_pos = ((spike["close"] - spike["low"]) / candle_range
                     if candle_range > 0 else 1.0)
        if close_pos < SPIKE_CLOSE_POS_MIN:
            return False, f"스파이크일 종가위치{close_pos:.0%}(설거지의심)"

        if spike_idx + 1 < len(daily):
            prev_close = daily[spike_idx + 1]["close"]
            day_return = ((spike["close"] - prev_close) / prev_close * 100
                          if prev_close > 0 else 0)
            if day_return < SPIKE_MIN_DAY_RETURN_PCT:
                return False, f"스파이크일 상승률{day_return:.1f}%(대금 대비 미달)"

        pre_spike_bars = daily[spike_idx + 1: spike_idx + 6]
        if len(pre_spike_bars) < 3:
            return True, "스파이크이전데이터부족(통과)"
        pre_spike_baseline = sum(r["close"] for r in pre_spike_bars) / len(pre_spike_bars)
        if current_price <= pre_spike_baseline * SPIKE_RETRACE_MAX_PCT:
            return False, (f"현재가{current_price:,.0f}가 스파이크이전수준"
                            f"{pre_spike_baseline:,.0f}근처로복귀(설거지의심)")

        return True, "매집패턴확인"

    def _daily_loss_hit(self) -> bool:
        realized = self.db.get_today_realized()
        if realized > DAILY_LOSS_LIMIT:
            return False
        today = today_str()
        if getattr(self, "_loss_notified", None) != today:
            self._loss_notified = today
            self._notify(f"🛑 [daybot] 오늘 실현손익 {realized:+,}원 ≤ 한도 {DAILY_LOSS_LIMIT:,}원 — "
                         f"오늘 신규매수 중단(보유 종목 손절·트레일링은 계속, 내일 자동 해제)",
                         critical=True)
        return True

    def _dip_count(self) -> int:
        """음봉 슬롯을 쓰는 보유 수 — 음봉 엔진 종목 + ★ 11-05 음봉 슬롯을 빌려 산 이벤트 섹터 종목(slot="dip")."""
        return sum(1 for p in self.positions.values() if p.get("buy_tag") == dip_leader.TAG or p.get("slot") == "dip")

    def _bb_count(self) -> int:
        return sum(1 for p in self.positions.values() if p.get("buy_tag") == buyback_signal.TAG)

    def _regular_count(self) -> int:
        """양봉 엔진 보유 수 — ★ 10-30 음봉 전용 슬롯·★ 11-07 자사주 전용 슬롯 종목은 빼고 셈."""
        return len(self.positions) - self._dip_count() - self._bb_count()

    def _dip_due(self, now_t: str) -> bool:
        """음봉 엔진을 돌릴 때인가 — 음봉 전용 슬롯이 비었고 dip_leader.START(10-31부터 14:30)~매수마감, 60초마다(국면 무관 — 지수 조건은 엔진 안에서)."""
        if DIP_SLOTS <= 0 or self._dip_count() >= DIP_SLOTS:
            return False
        return dip_leader.START <= now_t < NEW_BUY_END_TIME and time.time() - self._last_dip_ts >= 60

    def _run_dip_engine(self):
        """★ 2026-10-30 대장 결정 — 음봉 엔진: 중기 주도주(60일 +30%↑·거래대금 100억↑) 중 오늘 -5%↓ & 5일 고점 -10%↓인 종목을
        당일 저가 대비 반등 큰 순으로 1종목, 음봉 전용 슬롯(50만).
        ★ 10-31 대장 결정(분봉 검증): 지수(코스피·코스닥 중 하나) 장중 -2%↓ 찍은 날 14:30부터, 단 그 지수가 첫 하락날이거나
        20일 고점 -15%↓ 무너진 장이면 그날은 안 삼(dip_leader.situation). 매도는 _check_dip_exit(+5% 50%·트레일 -5%·손절 -10%·5거래일)."""
        self._last_dip_ts = time.time()
        if self._daily_loss_hit():
            return
        if self._pace_block():                 # ★ 12-15 해제 뒤 나눠 사기 — 기다리는 동안은 엔진이 후보를 안 건드림(아라 검토)
            return
        st = dip_leader.index_status()
        idx = {k: v[0] for k, v in st.items()}
        if not dip_leader.index_hit(st):              # ★ 10-31 오늘 장중 -2%↓ 찍은 지수가 있어야
            return
        today = today_str()
        if self._dip_sit[0] != today:                 # ★ 10-31 첫 하락날·-15%↓ 무너진 장이면 그날은 안 삼(하루 한 번 판단)
            ok, why = dip_leader.situation(self.api, st, today)
            if ok is None:                            # ★ 11-01 점검 — 조회 실패는 그날 '쉼'으로 굳히지 않고 다음 분에 다시
                print(f"⚠️ [daybot] 음봉 엔진 상황 판단 보류 — {why}")
                return
            self._dip_sit = (today, ok, why)
            print(f"🕯️ [daybot] 음봉 엔진 오늘 {'켬' if ok else '쉼'} — {why}")
        if not self._dip_sit[1]:
            return
        if self._dip_uni[0] != today:
            try:
                self._dip_uni = (today, dip_leader.universe(today))
            except Exception as e:
                print(f"⚠️ [daybot] 음봉 엔진 후보군 계산 오류: {e}")
                self._dip_uni = (today, {})
            try:   # ★ 10-30 대장 — NEW·SUB 관심그룹과 겹치는 종목만(하루 한 번)
                watch = dip_leader.watch_codes(self.api, os.getenv("KIS_HTS_ID2", os.getenv("KIS_HTS_ID", "")))
            except Exception as e:
                print(f"⚠️ [daybot] 음봉 엔진 관심그룹 조회 오류: {e}")
                watch = set()
            full = self._dip_uni[1]
            if not watch or not full:   # ★ 11-01 점검 — 관심그룹·일봉 조회가 한 번 실패하면 그날 내내 빈 후보로 굳던 것 → 다음 분에 다시
                print(f"⚠️ [daybot] 음봉 엔진 후보군 비어 있음(관심그룹 {len(watch)} · 주도주 {len(full)}) — 1분 뒤 다시")
                self._dip_uni = (None, {})
                return
            self._dip_uni = (today, {c: u for c, u in full.items() if c in watch})
            print(f"🕯️ [daybot] 음봉 엔진 오늘 후보군 {len(self._dip_uni[1])}종목(60일 +30%↑·거래대금 100억↑ {len(full)} ∩ "
                  f"NEW·SUB {len(watch)})")
        uni = self._dip_uni[1]
        if not uni:
            return
        held = set(self.positions) | set(self.sold_today) | _lina_all_watches() | self._in_flight()   # ★ 12-06 아라 1-3
        if get_all_positions:
            try:
                held |= {p["code"] for p in get_all_positions() if p["bot_type"] != "daybot"}
            except Exception:
                pass
        picks = dip_leader.pick(uni, self.api.get_multi_price(list(uni), pause=0.1), exclude=held)
        reb = " · ".join(f"{k} 저가 대비 +{v[1]:.2f}%" for k, v in st.items())
        print(f"🕯️ [daybot] 음봉 엔진 — 코스피 {idx.get('kospi', 0):+.2f}% · 코스닥 {idx.get('kosdaq', 0):+.2f}% ({reb}) · "
              f"조건 통과 {len(picks)}종목" + (f" (1순위 {picks[0][1]} {picks[0][3]:+.1f}%, 저가 대비 +{picks[0][5]:.1f}%)" if picks else ""))
        for code, name, price, chg, from_hi, bounce in picks[:3]:
            if self._dip_count() >= DIP_SLOTS:
                break
            self.code_name_map.setdefault(code, name)
            ok = self._do_buy(code, name, price, dip_leader.TAG, amount_cap=DIP_AMOUNT)
            self.db.log_candidate(code, name, dip_leader.TAG, price, chg, bought=ok,
                                  skip_reason="" if ok else "매수실패:" + getattr(self, "_last_buy_fail", ""))
            if ok:
                self._notify(f"🕯️ [daybot] 음봉 엔진 매수 {name}({code}) {chg:+.1f}% · 저가 대비 +{bounce:.1f}% · 5일 고점 {from_hi:+.1f}% "
                             f"— 지수 코스피 {idx.get('kospi', 0):+.1f}%/코스닥 {idx.get('kosdaq', 0):+.1f}%({reb}) · "
                             f"+{dip_leader.TP_PCT:g}%에 {dip_leader.TP_RATIO:.0%} 익절 → 나머지 고점 -{dip_leader.TRAIL_PCT:g}% 트레일링(본전 보호), "
                             f"손절 -{dip_leader.STOP_PCT:g}%, {dip_leader.HOLD_DAYS}거래일 정리 · {self._dip_sit[2]}", critical=True)
                break

    # ============================================================
    # ★ 2026-11-04 이벤트 섹터 엔진(음봉 엔진 2) — core/event_sector.py 설명 참고
    # ============================================================
    def _evt_load(self):
        """오늘 이벤트 테마 1~3위(MTN 아침이 고른 것) 읽기 — 없으면 5분마다 다시."""
        today = today_str()
        if self._evt["date"] != today:
            self._evt = {"date": today, "theme": None, "themes": {}, "why": "", "codes": {}, "t0": None, "start": None,
                         "lows": {}, "done": False, "ts": 0.0, "loaded": 0.0}
            saved = getattr(self, "_evt_saved", None) or {}
            if saved.get("date") == today:            # ★ 11-06 장중 재시작 — 오늘 진행분 이어받기
                self._evt.update({k: saved.get(k) for k in ("t0", "start", "idx", "done") if saved.get(k) is not None})
        if self._evt["theme"] or time.time() - self._evt.get("loaded", 0) < 300:
            return
        self._evt["loaded"] = time.time()
        names, why = event_sector.load_theme(today)
        if not names:
            return
        try:
            import theme_open_obs
            allt = theme_open_obs.load_themes()
        except Exception as e:
            print(f"⚠️ [daybot] 이벤트 섹터 종목 조회 오류: {e}")
            return
        themes = {th: dict(allt.get(th, [])) for th in names if allt.get(th)}
        if themes:
            codes = {c: n for m in themes.values() for c, n in m.items()}
            self._evt.update(theme="·".join(themes), themes=themes, why=why, codes=codes)
            print(f"🎯 [daybot] 오늘 이벤트 섹터: {self._evt['theme']} ({len(codes)}종목) — {why}")

    def _evt_hunting(self) -> bool:
        """이벤트 섹터 엔진이 종목을 찾는 중인가(테마 있음 · 지수 -3% 봄 · 아직 안 삼) — 그동안 일반 엔진은 슬롯 1개를 비워 둠.
        ★ 11-04 대장: 국면 35%↑에서는 일반 슬롯이 다 열리니까 하루 종일 멈추면 안 됨 → '1슬롯 양보'로.
          하락장(1슬롯)이면 결과적으로 일반 매수는 멈춤, 정상장(3슬롯)이면 2슬롯은 일반 엔진이 씀. 산 뒤에는 양보 끝."""
        e = getattr(self, "_evt", None) or {}
        return bool(e.get("date") == today_str() and e.get("theme") and e.get("t0") and not e.get("done"))

    def _evt_due(self, now_t: str) -> bool:
        self._evt_load()
        return (bool(self._evt["theme"]) and not self._evt["done"] and BUY_START_TIME <= now_t < NEW_BUY_END_TIME
                and time.time() - self._evt["ts"] >= 60)

    def _run_event_engine(self):
        e = self._evt
        e["ts"] = time.time()
        if self._daily_loss_hit():
            return
        if self._pace_block():                 # ★ 12-15 해제 뒤 나눠 사기 — 기다리는 동안은 엔진이 후보를 안 건드림(아라 검토)
            return
        now_t = now_hhmm()
        st = dip_leader.index_status()
        lows_pct = dip_leader.low_change(st)
        if any(v <= -event_sector.PANIC_DROP for v in lows_pct.values()):
            e["done"] = True                          # ★ 11-05 대장 — 지수 저가 -5%↓ 폭락날은 이벤트 엔진도 쉼
            self._notify(f"🎯 [daybot] 지수 장중 -{event_sector.PANIC_DROP:g}%↓ 폭락 — 오늘 이벤트 섹터 엔진 쉼")
            return
        if not e["t0"]:
            if not any(v <= -event_sector.INDEX_DROP for v in lows_pct.values()):
                return                                # ★ 11-04 대장 — 이벤트 엔진은 지수 장중 -3%↓ 날만
            e["t0"], e["start"] = now_t, event_sector.plus_min(now_t, event_sector.WAIT_MIN)
            idx = " · ".join(f"{k} {v[0]:+.1f}%" for k, v in st.items())
            self._notify(f"🎯 [daybot] 지수 장중 -{event_sector.INDEX_DROP:g}% ({idx}) — 이벤트 섹터 '{e['theme']}' 1슬롯 확보(살 때까지 일반 엔진 양보), "
                         f"{e['start'][:2]}:{e['start'][2:]} 뒤 지수 바닥 확인(저가 +{event_sector.BOTTOM_REBOUND:g}%·{event_sector.BOTTOM_QUIET_MIN}분 새 저가 없음)되면 대장주 강반등 1종목")
        event_sector.track_index(e, lows_pct, now_t)
        if now_t < e["start"]:
            return
        if not event_sector.bottom_ok(e, st, now_t):  # ★ 11-05 대장 — 지수 바닥 확인 전엔 안 삼(새 저가 기준도 그때부터)
            e["lows"] = {}
            return
        held = set(self.positions) | set(self.sold_today) | _lina_all_watches() | self._in_flight()   # ★ 12-06 아라 1-3
        if get_all_positions:
            try:
                held |= {p["code"] for p in get_all_positions() if p["bot_type"] != "daybot"}
            except Exception:
                pass
        allq = self.api.get_multi_price(list(e["codes"]), pause=0.1)
        lead = event_sector.leaders(allq, e.get("themes") or {"": e["codes"]})   # ★ 11-05 대장 — 1·2·3위 테마 대장주만
        quotes = {c: allq[c] for c in lead}
        first = not e["lows"]
        event_sector.update_lows(e["lows"], quotes)
        if first:
            return                                    # 첫 분은 새 저가 기준만 잡음
        best = event_sector.pick(quotes, e["lows"], exclude=held)
        if not best:
            return
        code, price, chg, bounce = best
        name = e["codes"].get(code, code)
        down = self._down_market(self._market_breadth())
        limit = DOWN_SLOTS if down else MAX_POSITIONS
        use_dip = False
        if self._regular_count() >= limit:
            # ★ 11-05 대장 "유연하게 써야지" — 일반 슬롯이 이미 차 있으면(09:01 현대제철이 같은 분에 먼저 들어감) 비어 있는 음봉 슬롯을 빌림
            if DIP_SLOTS > 0 and self._dip_count() < DIP_SLOTS:
                use_dip = True
            else:
                msg = f"⏭️ [daybot] 이벤트 섹터 {name} 반등 +{bounce:.1f}% — 슬롯 찼음(일반 {self._regular_count()}/{limit}·음봉 {self._dip_count()}/{DIP_SLOTS})"
                if e.get("last_skip") != (code, "slot"):        # ★ 11-06 로그 정리 — 같은 종목·같은 사유는 한 번만
                    print(msg)
                e["last_skip"] = (code, "slot")
                return
        self.code_name_map.setdefault(code, name)
        amt = DIP_AMOUNT if use_dip else (DOWN_AMOUNT if down else 0)
        ok = self._do_buy(code, name, price, event_sector.TAG, amount_cap=amt)
        self.db.log_candidate(code, name, event_sector.TAG, price, chg, bought=ok,
                              skip_reason="" if ok else "매수실패:" + getattr(self, "_last_buy_fail", ""))
        if ok:
            if use_dip:
                with self._positions_lock:
                    if code in self.positions:
                        self.positions[code]["slot"] = "dip"
            e["done"] = True
            self._notify(f"🎯 [daybot] 이벤트 섹터 매수 {name}({code}) {chg:+.1f}% · "
                         f"지수 바닥 확인 뒤 새 저가 대비 +{bounce:.1f}% — '{lead.get(code, '')}' 대장(테마 {e['theme']}) · "
                         f"매도는 일반 규칙(손절 -3.5%·+5% 30% → 트레일링)" + (" · 음봉 슬롯 빌려 씀" if use_dip else ""), critical=True)

    # ============================================================
    # ★ 2026-11-07 자사주 엔진 — core/buyback_signal.py 설명 참고(50만 전용 1슬롯, 국면 무관)
    # ============================================================
    def _bb_due(self, now_t: str) -> bool:
        return (self._bb_count() < 1 and BUY_START_TIME <= now_t < NEW_BUY_END_TIME
                and time.time() - self._bb.get("ts", 0) >= 60)

    def _run_buyback_engine(self):
        b = self._bb
        b["ts"] = time.time()
        today, now_t = today_str(), now_hhmm()
        if b.get("date") != today:
            b.update(date=today, done=[], prev_done=False)
        if self._daily_loss_hit():
            return
        d = _prev_trading_day(today)        # ★ 12-08 아라 B-8: 주말만 건너뛰어 공휴일 다음 날 전 거래일 장후 공시를 놓칠 수 있었음
        if time.time() - b.get("kind_ts", 0) >= 120:   # KIND 오늘 공시 새로 읽기(2분마다)
            b["kind_ts"] = time.time()
            try:
                import kind_disclosure
                if not b.get("prev_done"):            # ★ 하루 처음엔 전 거래일 저녁 공시(리나 수집 18:30 뒤)도 다시 읽음
                    kind_disclosure.collect(d.isoformat())
                    b["prev_done"] = True
                kind_disclosure.collect(today)
            except Exception as e:
                print(f"⚠️ [daybot] KIND 공시 조회 오류: {e}")
        held = set(self.positions) | set(self.sold_today) | _lina_all_watches() | self._in_flight()   # ★ 12-06 아라 1-3
        if get_all_positions:
            try:
                held |= {p["code"] for p in get_all_positions() if p["bot_type"] != "daybot"}
            except Exception:
                pass
        for acpt, date, tm, code, comp, kind in buyback_signal.todays_events(today, d.isoformat()):
            if acpt in b["done"]:
                continue
            ready = "0905" if (date != today or tm < "09:00") else (
                datetime.datetime.strptime(tm, "%H:%M") + datetime.timedelta(minutes=2)).strftime("%H%M")
            if now_t < ready:
                continue
            if code in held:
                b["done"].append(acpt)
                continue
            det = buyback_signal.detail(acpt, kind)
            if not (det["shares"] or det["amount"] or det["purpose"]):
                continue                                # 본문 못 읽음 → 다음 분에 다시
            md = self.api.get_market_data(code) or {}
            try:
                price, listed = float(md.get("stck_prpr") or 0), float(md.get("lstn_stcn") or 0)
                chg = float(md.get("prdy_ctrt") or 0)
            except (TypeError, ValueError):
                continue
            if price <= 0:
                continue
            b["done"].append(acpt)
            ok, why = buyback_signal.judge(det, kind, listed, price,
                                           down=self._down_market(self._market_breadth()))   # ★ 11-12 하락장엔 시총 1천억↑만
            name = comp or self._name(code)
            self.code_name_map.setdefault(code, name)
            if not ok:
                print(f"⏭️ [daybot] 자사주 {name}({code}) 패스 — {why}")
                self.db.log_candidate(code, name, buyback_signal.TAG, price, chg, skip_reason="자사주:" + why[:20])
                continue
            ok = self._do_buy(code, name, price, buyback_signal.TAG, amount_cap=buyback_signal.AMOUNT)
            if not ok and getattr(self, "_last_buy_fail", "").startswith("해제 뒤"):
                b["done"].remove(acpt)               # ★ 12-15 나눠 사기로 막힌 공시는 30분 뒤 다시 보게(아라 검토)
                break
            self.db.log_candidate(code, name, buyback_signal.TAG, price, chg, bought=ok,
                                  skip_reason="" if ok else "매수실패:" + getattr(self, "_last_buy_fail", ""))
            if ok:
                self._notify(f"🏦 [daybot] 자사주 엔진 매수 {name}({code}) {chg:+.1f}% — {why} · 공시 {date[5:]} {tm} · "
                             f"{buyback_signal.HOLD_DAYS}거래일 보유(손절 -{buyback_signal.STOP_PCT:g}%)", critical=True)
                break

    def _index_dropped_today(self) -> bool:
        """★ 11-04 대장 결정 — 지수(코스피·코스닥 중 하나)가 오늘 장중 -2%↓를 찍었고 아직 마이너스면 일반 엔진 신규매수 멈춤.
        그 지수가 양전환(0% 이상)하면 다시 가동(대장 "지수가 양전환하면 일반 가동").
        근거: 9/30~11/3 daybot 일반 매매 — 매수일 지수 저가 -2%↓ 34건 승률 29%·평균 -1.60% vs 그 외 21건 -0.34%.
        멈춘 동안은 음봉 엔진(14:30)·이벤트 섹터 엔진만 일함. 지수 조회 실패는 막지 않음."""
        # ★ 11-17 대장 — 키키 관제 날씨판이 '방어'면 하루 종일 일반 매수 멈추고 음봉·이벤트 엔진만(core/weather_control.py)
        try:
            import weather_control
            if weather_control.today_weather(_read_state()) == "방어":
                if getattr(self, "_wx_def_note", "") != today_str():
                    self._wx_def_note = today_str()
                    self._notify("🟠 [daybot] 키키 날씨판 '방어' — 오늘 일반 매수 멈춤, 음봉·이벤트 엔진만")
                return True
        except Exception as e:
            print(f"⚠️ [daybot] 날씨판 확인 오류(막지 않음): {e}")
        try:
            st = dip_leader.index_status()
        except Exception as e:
            print(f"⚠️ [daybot] 지수 확인 오류(막지 않음): {e}")
            return False
        hit = [k for k, v in dip_leader.low_change(st).items() if v <= -dip_leader.INDEX_DROP]
        paused = any(st[k][0] < 0 for k in hit)
        was = getattr(self, "_idx_paused", (None, False))
        today = today_str()
        if paused and was != (today, True):
            print(f"⏸️ [daybot] 일반 매수 멈춤 — 지수 장중 -{dip_leader.INDEX_DROP:g}%↓ 뒤 아직 마이너스")
            self._notify(f"⏸️ [daybot] 지수 장중 -{dip_leader.INDEX_DROP:g}% — 일반 매수 멈춤(양전환하면 다시, 그동안 음봉·이벤트 엔진만)")
        elif not paused and was == (today, True):
            self._notify("▶️ [daybot] 지수 양전환 — 일반 매수 다시 가동")
        self._idx_paused = (today, paused)
        return paused

    def _run_candidate_scan_and_maybe_buy(self):
        if self._index_dropped_today():
            return                                     # ★ 11-06 로그 정리 — 멈춤/재가동은 _index_dropped_today가 바뀔 때만 알림·기록
        reserve = 1 if self._evt_hunting() else 0   # ★ 11-04 이벤트 섹터 엔진이 찾는 중이면 1슬롯 양보
        if self._daily_loss_hit():
            print(f"🛑 [daybot] 일손실 한도({DAILY_LOSS_LIMIT:,}원) — 오늘 신규매수 없음")
            return
        if self._pace_block():                 # ★ 12-15 해제 뒤 나눠 사기 — 기다리는 동안은 엔진이 후보를 안 건드림(아라 검토)
            return
        codes, code_multi_tag_map = self._scan_conditions()
        if not codes:
            return
        ranked, source_label = self._rank_candidates(codes, code_multi_tag_map)
        if not ranked:
            return

        held_elsewhere = set()
        if get_all_positions:
            try:
                held_elsewhere = {p["code"] for p in get_all_positions()
                                   if p["bot_type"] != "daybot"}
            except Exception:
                pass
        held_elsewhere |= _lina_all_watches()   # ★ 10-30 대장 "종목이 달라야 다양하게 공략" — 양봉 엔진도 다른 계좌 보유분 제외

        # ★ 2026-10-01 대장 지정 — 기본 2슬롯 꽉 찼을 때만 매수가능금액을
        #   확인해서 3번째 보너스슬롯 오픈 여부 판단(매 스캔마다 1회, REST
        #   호출 최소화 — 대표종목 005930 기준으로 계좌 전체 여력 조회).
        effective_max = BASE_MAX_POSITIONS
        if self._regular_count() >= BASE_MAX_POSITIONS:
            psbl = self.api.get_psbl_order_cash("005930") or 0
            if psbl >= BONUS_SLOT_MIN_CASH:
                effective_max = BASE_MAX_POSITIONS + 1
        effective_max -= reserve

        for code in ranked:
            if self._regular_count() >= effective_max:
                break
            if now_hhmm() >= NEW_BUY_END_TIME:      # 스캔 도중 신규매수 마감 시각을 넘김
                print(f"⏰ [daybot] 신규매수 마감({NEW_BUY_END_TIME[:2]}:{NEW_BUY_END_TIME[2:]}) — 남은 후보 매수 안 함")
                break
            if code in self.positions or code in self.sold_today:
                continue
            # ★ 2026-10-06 — 매도/취소 체결확인 대기중인 종목은 잔고로 구분이
            #   안 되므로 확인 끝날 때까지 재매수 보류
            if code in self._sell_verify or code in self._cancel_reconcile:
                continue
            if code in held_elsewhere:
                continue
            # ★ 2026-09-30/10-01 대장 지정 — 주도주검색식3은 거래대금 등
            #   기준이라 당일 하락 중인 종목도 걸릴 수 있어 제외. 09:40
            #   이전("1차")엔 막 초입 모멘텀만(3~8%), 이후("2차")엔 이미
            #   어느정도 오른 종목까지 허용(0~15%) — 대장의 실제 수동단타
            #   진입기준을 그대로 반영.
            tier = source_label.get(code, "unknown")
            mdata = self.api.get_market_data(code) or {}
            try:
                price = float(mdata.get("stck_prpr", 0) or 0)
                chg   = float(mdata.get("prdy_ctrt", 0) or 0)
            except (TypeError, ValueError):
                continue
            if price <= 0:
                continue
            # ★ 2026-11-06 대장 결정 — 일반 엔진 시총 하한 1조(후보 10-06~11-05: 1조 미만 당일 -1.8~-2.2%·다음날 -5%대,
            #   실제 매매 소형 9건 1승). "요즘은 시총 큰 것도 쉽게 10%씩 가니 하한 1조도 좋은 선택" — 횡보·상승장 오면 다시 볼 것.
            try:
                cap_eok = float(mdata.get("hts_avls", 0) or 0)
            except (TypeError, ValueError):
                cap_eok = 0
            if MIN_CAP_EOK and 0 < cap_eok < MIN_CAP_EOK:
                print(f"⏭️ [daybot] {code} 패스 — 시총 {cap_eok:,.0f}억 < {MIN_CAP_EOK:,.0f}억")
                self.db.log_candidate(code, self._name(code), tier, price, chg,
                                       skip_reason="시총미달", raw_market_data=mdata)
                continue
            if now_hhmm() < EARLY_ENTRY_CUTOFF_TIME:
                lo = early_min_change(set(self._recent_tags.get(code, {}).keys()) or set(code_multi_tag_map.get(code, [])))
                if not (lo <= chg <= EARLY_MAX_CHANGE_PCT):
                    print(f"⏭️ [daybot] {code} 패스 — 1차구간(09:40전) 등락률 {chg:+.2f}%"
                          f"가 {lo}~{EARLY_MAX_CHANGE_PCT}% 범위 밖")
                    self.db.log_candidate(code, self._name(code), tier, price, chg,
                                           skip_reason="등락률범위밖", raw_market_data=mdata)
                    continue
            else:
                if not (0 < chg <= LATE_MAX_CHANGE_PCT):
                    print(f"⏭️ [daybot] {code} 패스 — 2차구간(09:40후) 등락률 {chg:+.2f}%"
                          f"가 0~{LATE_MAX_CHANGE_PCT}% 범위 밖")
                    self.db.log_candidate(code, self._name(code), tier, price, chg,
                                           skip_reason="등락률범위밖", raw_market_data=mdata)
                    continue
            # ★ 2026-10-05 대장 지정 — "3개월수급 당일주도주" 태그가 붙은
            #   후보만 (1) 10시 이후 매수 금지 + (2) 매집/설거지 2차 필터
            #   (_check_spike_quality) 적용. 다른 소스(주도주검색식3/
            #   단타000/섹터) 단독 후보는 "과거 거래대금 스파이크" 개념
            #   자체가 없어 해당 없음.
            code_tags = set(self._recent_tags.get(code, {}).keys()) or set(code_multi_tag_map.get(code, []))
            if COND_3MONTH_LEADER in code_tags:
                if now_hhmm() >= COND_3MONTH_LEADER_BUY_CUTOFF_TIME:
                    print(f"⏭️ [daybot] {code} 패스 — 3개월수급 10시 매수마감 경과")
                    self.db.log_candidate(code, self._name(code), tier, price, chg,
                                           skip_reason="3개월수급10시마감경과", raw_market_data=mdata)
                    continue
                ok_spike, spike_reason = self._check_spike_quality(code, price)
                if not ok_spike:
                    print(f"⏭️ [daybot] {code} 패스 — {spike_reason}")
                    self.db.log_candidate(code, self._name(code), tier, price, chg,
                                           skip_reason=spike_reason, raw_market_data=mdata)
                    continue
            # ★ 2026-09-29 대장 지정 — 매도잔량이 매수잔량의 3배 이상
            #   ("눌린 스프링", core/kis_api.py:get_hoga() 자체 표현)일
            #   때만 매수 진행. get_hoga()는 이미 있던 기존 메서드 재사용
            #   (sbot이 AI참고용으로만 쓰던 걸 daybot은 매수게이트로 사용).
            hoga = self.api.get_hoga(code) or {}
            if hoga.get("ask_bid_ratio", 0) < HOGA_ASK_BID_RATIO_MIN:
                print(f"⏭️ [daybot] {code} 패스 — 매도/매수잔량비 "
                      f"{hoga.get('ask_bid_ratio', 0):.2f} < {HOGA_ASK_BID_RATIO_MIN}")
                self.db.log_candidate(code, self._name(code), tier, price, chg,
                                       ask_bid_ratio=hoga.get("ask_bid_ratio", 0),
                                       skip_reason="호가비율미달",
                                       raw_market_data=mdata, raw_hoga_data=hoga)
                continue
            down = self._down_market(self._market_breadth())
            if down and self._regular_count() >= DOWN_SLOTS - reserve:   # ★ 10-26 하락장엔 DOWN_SLOTS개까지만(0이면 완전 쉬기, 10-30 음봉 슬롯 제외, 11-04 이벤트 양보)
                print(f"⏭️ [daybot] {code} 패스 — 하락장 쉬기(국면 {self._regime[1]:.0f}% < {PAUSE_BELOW_PCT:.0f}%, "
                      f"하락장 {DOWN_SLOTS}슬롯 찼음)")
                self.db.log_candidate(code, self._name(code), tier, price, chg,
                                       ask_bid_ratio=hoga.get("ask_bid_ratio", 0),
                                       skip_reason="하락장쉬기",
                                       raw_market_data=mdata, raw_hoga_data=hoga)
                continue
            if down:   # ★ 10-30 대장 결정 — 하락장 슬롯은 그 시각 주도 섹터(프리장→본장 15분마다 상위 5) 안 종목만
                ok_sector, why_sector = self._sector_gate.allows(code)
                if not ok_sector:
                    print(f"⏭️ [daybot] {code} 패스 — {why_sector}")
                    self.db.log_candidate(code, self._name(code), tier, price, chg,
                                           ask_bid_ratio=hoga.get("ask_bid_ratio", 0),
                                           skip_reason="섹터밖",
                                           raw_market_data=mdata, raw_hoga_data=hoga)
                    continue
            # ★ 2026-10-06 대장 지정 — 이 매수로 effective_max에 도달하면
            #   (마지막 슬롯) 금액 캡 없이 최대까지 매수. ★ 11-11: 하락장 1슬롯도 마지막 슬롯(20만 하한, 금액은 DOWN_AMOUNT 캡).
            is_last_slot = down or (self._regular_count() + 1 >= effective_max)
            ok = self._do_buy(code, self._name(code), price, tier, is_last_slot=is_last_slot,
                              amount_cap=DOWN_AMOUNT if down else 0)
            # ★ 11-11 기록은 실제 매수 결과로(예전엔 매수 전에 bought=True — 현금부족으로 못 산 34건이 '매수'로 남았음)
            self.db.log_candidate(code, self._name(code), tier, price, chg,
                                   ask_bid_ratio=hoga.get("ask_bid_ratio", 0),
                                   bought=ok, skip_reason="" if ok else "매수실패:" + getattr(self, "_last_buy_fail", ""),
                                   raw_market_data=mdata, raw_hoga_data=hoga)

    # ============================================================
    # 메인 루프
    # ============================================================
    def run(self):
        self._notify("🚀 [DAYBOT] 단타봇 가동", critical=True)
        # ★ 12-07 옛 단타 규칙(익절 +5%·손절 -3.5%·3일) 문구가 남아 있었음 → 12-03 단기 스윙 규칙으로
        print(f"🚀 [DAYBOT] 단기 스윙 가동 | 스윙 {swing_pick.SLOTS}슬롯(반작용 {swing_pick.COUNTER_SLOTS} 고정) + 자사주 1슬롯 | "
              f"종목당 {BUY_AMT_PER_SLOT:,}원 | +3% 추적 → +5% 30% 익절 → 고점 -4/-3% · 손절 -{swing_pick.STOP_PCT:g}% · "
              f"최대 {swing_pick.HOLD_DAYS}거래일 | "
              f"신규매수 {BUY_START_TIME[:2]}:{BUY_START_TIME[2:]}~{NEW_BUY_END_TIME[:2]}:{NEW_BUY_END_TIME[2:]}")
        self._restore_state()
        self._apply_seed_amount(int(_read_state().get("seed_level") or 0))   # ★ 12-05 재시작해도 오른 계단 유지

        while True:
            try:
                today = today_str()
                now_t = now_hhmm()

                # 1) heartbeat — 항상 최우선(continue 게이트보다 앞)
                pathlib.Path(HB_FILE).touch()

                # 2) 토큰 갱신 — 역시 continue 게이트보다 앞
                self.api.refresh_token_if_needed()

                # 2-1) 키키 !daybot매도 등 명령 처리 — sbot과 동일하게
                #      주말/휴장 continue보다 먼저 처리(장외에 보낸
                #      명령도 다음 개장까지 묵히지 않기 위함).
                self._handle_pending_command(_read_state())

                # 3) 주말
                # ★ 2026-10-06 대장 지적 — 주말/휴장일에도 웹소켓(H0STCNI0/
                #   H0STCNT0)은 __init__에서 한 번 start()된 채 메인루프와
                #   무관하게 계속 돌아서, KIS 서버가 휴장일엔 연결을 끊어
                #   버리니 "연결종료→5초후재연결" 스팸이 계속 찍히고 있었음.
                #   메인루프가 쉬는 동안 웹소켓도 같이 멈췄다가, 정상 개장일로
                #   돌아오면 다시 start()한다.
                if is_weekend():
                    if not self._ws_paused:
                        self._ws.stop(); self._ws_paused = True
                    time.sleep(HOLIDAY_SLEEP_SEC); continue

                # 4) 휴장일 (None-safe — 판단불가면 캐시 안 하고 다음 루프 재시도)
                if self._holiday_checked != today:
                    _open = self.api.is_market_open()
                    if _open is not None:
                        self._is_holiday = not _open
                        self._holiday_checked = today
                if self._is_holiday:
                    if not self._ws_paused:
                        self._ws.stop(); self._ws_paused = True
                    time.sleep(HOLIDAY_SLEEP_SEC); continue

                # 4-0) ★ 12-05 시드 계단(하루 한 번 08:30~) — 실패해도 매매는 그대로
                try:
                    self._seed_ladder_check(today, now_t)
                except Exception as e:
                    print(f"⚠️ [daybot] 시드 계단 오류: {e}")

                # ★ 웹소켓 재개는 아래 6)번(세션시간 체크) 통과 시점에서만
                #   한다 — 여기서 바로 재개하면 "주말/휴장은 아니지만 아직
                #   세션 시작 전(예: 새벽 3시)"인 구간에서 재개→6)번 게이트
                #   에 바로 걸려 재정지, 매 루프 start/stop이 반복되는
                #   낭비가 생김.

                # 4-1) 키키 !daybot정지/!daybot시작 반영 — sbot과 동일 패턴:
                #      정지돼도 보유종목 매도체크는 계속 돌고, 신규매수(9번)만 멈춘다.
                _st_now = _read_state()
                self._is_paused = _st_now.get("paused", False)
                # ★ 12-25 매수 터널: 날씨판 멈춤(weather_rest)이면 — 아침 쉼은 공격 분야 1칸 열기(_rest_mode), 자사주 칸은 쉼에도(대장)
                self._rest_mode = self._weather_pause = False
                try:
                    import buy_tunnel
                    if self._is_paused and _st_now.get("pause_reason") == "weather_rest" and buy_tunnel.mode() == "on":
                        self._weather_pause = True
                        self._rest_mode = buy_tunnel.rest_mode(_st_now)
                except Exception as e:
                    print(f"⚠️ [daybot] 아침 쉼 1칸 확인 오류(그대로 멈춤): {e}")
                # ★ 2026-10-06: 전봇 긴급중단(키키 !리스크중단)도 반영 — 기존엔 cbot만
                #   확인했음. 신규매수(9번)만 멈추고 매도감시는 계속.
                try:                                       # ★ 12-25 아라 #30①: 날씨 멈춤인 날도 !리스크중단(전봇 긴급)은 봐야 —
                    from master_db import is_paused_all as _is_paused_all          #   안 그러면 자사주·아침 쉼 1칸이 계속 삼
                    if _is_paused_all():
                        self._is_paused = True
                        self._rest_mode = self._weather_pause = False
                except Exception:
                    pass

                # 5) 일일 초기화 — 새 날이면 당일 관련 플래그 리셋.
                #    ★ 이 지점에 도달했다는 것 자체가 "오늘은 주말도 휴장일도
                #    아니다"(3)/4)번에서 이미 걸러짐)라는 뜻이므로, 보유중인
                #    포지션의 held_trading_days를 여기서 +1 해도 주말·휴장일이
                #    끼어드는 전환(예: 금요일→월요일)은 자동으로 1회만 카운트됨
                #    (보유기한청산 — HOLD_DAYS_LIMIT 참고, 2026-10-02 대장
                #    지정: 달력일 아니고 영업일 기준이어야 함).
                if today != self._sold_today_date:
                    self.sold_today = {}
                    self._sold_today_date = today
                    with self._positions_lock:
                        for pos in self.positions.values():
                            pos["held_trading_days"] = pos.get("held_trading_days", 0) + 1

                # 6) 세션 외 시간 (19:50~다음날 08:00) — EOD 강제청산 없이
                #    그냥 장외엔 감시를 쉰다(최대 3일 보유 허용이므로 매일
                #    밤 억지로 정리할 필요가 없어짐, 2026-10-02 대장 지정).
                #    ★ 2026-10-06 — 이 시간대도 웹소켓 같이 멈춤(위 주말/
                #    휴장일과 동일 이유 — KIS가 장외에 연결을 끊어서 계속
                #    재연결 스팸이 찍힘).
                if not (SESSION_START <= now_t <= SESSION_END):
                    if not self._ws_paused:
                        self._ws.stop(); self._ws_paused = True
                    time.sleep(60); continue

                if self._ws_paused:
                    self._ws.start(); self._ws_paused = False

                # 7) 미체결 주문 정리
                self._check_pending_orders()

                # 7-1) 수동매도 감지(60초 주기) — 대장이 HTS/MTS로 직접
                #      매도할 계획이라 daybot이 좀비 포지션을 안 만들게
                #      ★ 2026-10-06 — 매도체결 확인/취소후 부분체결 확인도
                #      같은 잔고조회로 처리(만기된 확인건이 있으면 더 일찍 돈다)
                if self._reconcile_due():
                    self._reconcile_with_account()
                    self._last_manual_check_ts = time.time()

                # 8) 포지션 실시간감시 (손절/트레일링/보유기한청산 전부 포함)
                self._check_all_positions_for_exit()

                # 8-1) 목표금액 미달분 보충매수(대장 지정, 2026-10-06) —
                #      매수시간대에만, 정지중이면 스킵(신규매수와 동일 게이트)
                if not self._is_paused and BUY_START_TIME <= now_t <= BUY_END_TIME:
                    self._run_amount_topup()

                # 9) 후보스캔(240초 주기, 슬롯 여유+매수시간대일 때만, 정지중이면 스킵)
                #     ★ 백그라운드 스레드로 실행 — 키움 조건검색이 타임아웃/
                #     재시도로 몇 분씩 걸려도 메인루프(heartbeat/포지션감시)는
                #     계속 돈다. 이전 스캔이 아직 안 끝났으면 새로 안 띄움
                #     (중복실행 방지).
                # 9-0) ★ 10-30 음봉 엔진(14:30~, 하락장 슬롯 비었을 때, 60초마다) — 스캔과 같은 스레드 칸을 써서 동시 매수 방지
                # 9-00) ★ 12-03 단기 스윙 엔진(09:01~10:00, 빈 스윙 슬롯 채우기, 60초마다)
                if ((not self._is_paused or self._rest_mode) and self._swing_due(now_t)
                        and (self._scan_thread is None or not self._scan_thread.is_alive())):
                    self._scan_thread = threading.Thread(target=self._run_swing_engine, daemon=True)
                    self._scan_thread.start()

                if (OLD_ENGINES and not self._is_paused and self._dip_due(now_t)
                        and (self._scan_thread is None or not self._scan_thread.is_alive())):
                    self._scan_thread = threading.Thread(target=self._run_dip_engine, daemon=True)
                    self._scan_thread.start()

                # 9-1) ★ 11-04 이벤트 섹터 엔진(MTN 아침 테마 있는 날 · 지수 -2% 뒤 20분 지나 강반등 1종목, 60초마다)
                if (OLD_ENGINES and not self._is_paused and self._evt_due(now_t)
                        and (self._scan_thread is None or not self._scan_thread.is_alive())):
                    self._scan_thread = threading.Thread(target=self._run_event_engine, daemon=True)
                    self._scan_thread.start()

                # 9-2) ★ 11-07 자사주 엔진(주주가치 목적·상장주식 1%↑ 자사주 취득 공시, 60초마다, 전용 1슬롯 50만)
                if ((not self._is_paused or self._weather_pause) and self._bb_due(now_t)
                        and (self._scan_thread is None or not self._scan_thread.is_alive())):
                    self._scan_thread = threading.Thread(target=self._run_buyback_engine, daemon=True)
                    self._scan_thread.start()

                if (OLD_ENGINES and not self._is_paused
                        and self._regular_count() < MAX_POSITIONS
                        and BUY_START_TIME <= now_t <= SCAN_END_TIME
                        and now_t < NEW_BUY_END_TIME
                        and (time.time() - self._last_scan_ts >= SCAN_INTERVAL_SEC
                             or self._kiwoom_only_due())
                        and (self._scan_thread is None or not self._scan_thread.is_alive())):
                    self._last_scan_ts = time.time()
                    self._scan_thread = threading.Thread(
                        target=self._run_candidate_scan_and_maybe_buy, daemon=True)
                    self._scan_thread.start()

                # 9-9) ★ 12-25 매수 터널 대기 종목 다시 판정(1분마다, 정규장만)
                if ((not self._is_paused or self._rest_mode) and BUY_START_TIME <= now_t < "1520"
                        and time.time() - getattr(self, "_tunnel_retry_ts", 0) >= 60
                        and (self._scan_thread is None or not self._scan_thread.is_alive())):
                    # ★ 12-25 아라 #30③: 메인 루프에서 바로 돌리면 손절·익절 감시가 늦어지고 스윙 엔진(스레드)과 같은 종목을
                    #   동시에 살 수 있었음 → 다른 엔진과 같은 스캔 스레드 칸으로
                    self._scan_thread = threading.Thread(target=self._tunnel_retry, daemon=True)
                    self._scan_thread.start()

                # 10) 상태 저장
                self._save_state()

                time.sleep(LOOP_SLEEP_SEC)

            except Exception as e:
                print(f"⚠️ [daybot] 루프 오류: {e}")
                time.sleep(10)


def main():
    bot = DayBot()
    bot.run()


if __name__ == "__main__":
    main()
