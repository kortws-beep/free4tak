"""
data_check.py — 수집 데이터 점검표 (2026-11-14, 대장 "생성되는 데이터의 체크리스트")
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
docs/DATA_CATALOG.md(사람이 읽는 데이터 지도)에 있는 '계속 쌓여야 하는' 표들을 하나씩 열어서
마지막 기록 날짜가 너무 오래되지 않았는지 본다. 서버를 새로 깔았거나(복구), 수집기가 조용히 죽었는지 의심될 때 실행.
  ✅ 정상 / ⚠️ 오래됨(허용 일수 넘김 — 수집기 확인) / ❌ 파일·표 없음 / ⏸️ 의도적으로 멈춘 자료(참고만)
날짜는 '오늘'과 비교한 달력 일수(주말·휴일 감안해 허용치를 넉넉히 잡음).
실행: venv/bin/python scripts/data_check.py
"""
import datetime
import os
import sqlite3

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# (파일, 표, 날짜 칸, 허용 일수, 설명) — 허용 일수 None = 의도적으로 멈춘 자료
CATALOG = [
    # ── 매매 기록 ──
    ("master_trades.db", "master_trades", "sell_time", 10, "봇 통합 매매 기록(성적표·손실한도)"),
    ("sbot_trade_history.db", "trades", "buy_time", 30, "sbot 매매"),
    ("sbot_trade_history.db", "candidate_log", "ts", 5, "sbot 후보(11-14~)"),
    ("daybot_trade_history.db", "trades", "buy_time", 30, "daybot 매매"),
    ("account_ledger.db", "fills", "synced_at", 3, "계좌 체결 장부(daybot·sbot, 주체 포함)"),
    ("intelligence/mtn_screen.db", "screens", "date", 3, "MTN 아침 화면 판독(표·자막·묶음 표)"),
    ("intelligence/mk_cards.db", "cards", "date", 3, "매경 일발장전 화면 추천 카드(추천/성과, 12-07~)"),
    ("intelligence/manual_daily.db", "kiwoom_daily", "date", None, "대장 키움 수동매매 당일 내역(캡처 옮김, 12-10~)"),
    ("intelligence/manual_daily.db", "eval_picks", "date", None, "평가서 보고 산 종목 실전 검증 장부(12-15~, 대장 말로)"),
    ("intelligence/ai_usage.db", "calls", "ts", 3, "AI 호출 토큰 계량기(기능·모델·입출력 토큰, 12-08~)"),
    ("intelligence/us_intraday.db", "ticks", "ts", 3, "우리 장중 미국(QQQ·SMH·NQ)·아시아·한국 1분 기록(12-07~)"),
    ("intelligence/low_pbr_watch.db", "picks2", "week", 10, "💰 저PBR2 주간 목록(중소형 저PBR × 영업이익 70%↑, 월요일 16:40)"),
    ("intelligence/prop_watch.db", "picks", "date", 4, "🏔️ 버팀목 vs 김태성표 매일 목록(나란히 쌓기, 12-28~ 06:00) — 1월 말 D+5·D+20 비교"),
    ("intelligence/theme_ledger.db", "theme_daily", "date", 4, "테마 장부 v1 — 키움 테마 전부 하루 한 줄(강15·약5, 일봉 기준, 2026-01~ 소급, 리나 21:00)"),
    ("intelligence/buy_tunnel.db", "tunnel_log", "day", None, "매수 터널 판정 기록(12-28~ 실전, 산 것·대기·skip 전부 + 12-31~ 👻 그림자(칸 없어 판정만, bot=*_shadow) — 1달 뒤 조이기)"),
    ("intelligence/buy_notes.db", "notes", "updated_at", None, "📝 대장 매수 메모(CARE ✏️ — 적은 날만 늘어남, 없어도 정상)"),
    ("intelligence/hold_overheat.db", "alerts", "date", None, "🔥 보유 과열 단계 기록(리나 21:05, 1단계↑만 — 없는 날 0줄 정상)"),
    ("intelligence/ls_market_flow.db", "market_investor", "date", 4, "🔌 LS 시장 투자자 수급 병행(t1665 K·N·U, 리나 18:30) — 네이버(KRX만) 이관 전(01-02~)"),
    ("intelligence/ls_flow.db", "flow", "date", 4, "🔌 LS 통합 수급 병행(t1717 U = KRX+NXT, 외인계·기관·연기금 등, 리나 18:00) — 20:10 키움 이관 전 2주 대조(01-02~)"),
    ("/mnt/old/data/minute/ls_minute_1m.db", "bars", "date", 4, "⏱️ 매수 타점 1분봉(LS t8412, 터널·신호·당일 부각 종목, 신호 날+2거래일, 09:01~20:00) — M.2, 리나 20:25 (12-31~)"),
    ("daybot_trade_history.db", "candidate_log", "ts", 5, "daybot 후보"),
    # ── 리나 관찰·시장 ──
    ("lina_bot/three_month_leader_log.db", "leader_obs", "date", None, "주도주검색식3 파이썬판 통과/탈락 — ★ 12-03 daybot 단기 스윙 전환으로 옛 엔진 끔(OLD_ENGINES=0) → 12-04에 멈춤(의도)"),
    ("lina_bot/three_month_leader_log.db", "danta_obs", "date", None, "단타000 파이썬판 — 옛 엔진 끔(12-04 멈춤, 의도)"),
    ("lina_bot/three_month_leader_log.db", "tml_obs", "date", 5, "3개월수급 당일주도주"),
    ("lina_bot/three_month_leader_log.db", "obs0909", "date", None, "090930타점 — 옛 엔진 끔(12-04 멈춤, 의도)"),
    ("lina_bot/three_month_leader_log.db", "sector_obs", "date", 5, "섹터 순위(3분)"),
    ("lina_bot/three_month_leader_log.db", "sector_alerts", "date", 10, "섹터 대장·2등 알림"),
    ("lina_bot/three_month_leader_log.db", "theme_open_obs", "date", 5, "본장 테마 순위"),
    ("lina_bot/three_month_leader_log.db", "theme_pre_top", "date", 5, "프리장 테마 상위"),
    ("lina_bot/three_month_leader_log.db", "kiwoom_cond_log", "date", None, "키움 조건검색 결과 — 옛 엔진 끔(12-03 멈춤, 의도)"),
    ("lina_bot/three_month_leader_log.db", "market_regime", "date", 5, "국면(20일선 위 비율)"),
    ("lina_bot/three_month_leader_log.db", "market_index", "date", 5, "지수 일봉"),
    ("lina_bot/three_month_leader_log.db", "market_investor", "date", 5, "투자자별 수급(시장)"),
    ("lina_bot/three_month_leader_log.db", "market_program", "date", 5, "프로그램 매매"),
    ("lina_bot/three_month_leader_log.db", "market_futures", "date", 5, "선물"),
    ("lina_bot/three_month_leader_log.db", "kofia_funds", "date", 7, "예탁금·미수·반대매매"),
    ("lina_bot/three_month_leader_log.db", "kofia_credit", "date", 7, "신용·대차"),
    ("lina_bot/three_month_leader_log.db", "manual_watch_log", "ts", 30, "리나등록 매매 이벤트"),
    ("lina_bot/lina_archive.db", "messages", "ts", 5, "리나가 보낸 메시지 원문(11-14~)"),
    ("lina_bot/lina_archive.db", "quotes_1m", "date", 5, "관심그룹 1분 시세(11-14~)"),
    ("lina_bot/kr_theme_finance.db", "kr_stock_daily_data", "date", 5, "전 종목 일봉+외인·기관(이름 기준)"),
    ("intelligence/intraday_flow.db", "flow", "date", 5, "장중 잠정 수급"),
    ("intelligence/intraday_flow.db", "broker", "date", 5, "거래원(외국계 창구)"),
    ("intelligence/sector_monitor.db", "sector_flow", "ts", 5, "키움 테마 흐름"),
    ("intelligence/sector_monitor.db", "stock_momentum", "ts", 5, "테마 내 종목 모멘텀"),
    ("intelligence/hot_pick.db", "snap", "date", 5, "⚡ 당일 부각 1분 시세(12-29~)"),
    ("intelligence/ls_theme.db", "theme_flow", "ts", 5, "LS 테마 264개 1분 흐름(12-30~, 병행 대조)"),
    ("intelligence/hot_pick.db", "cards", "date", 5, "⚡ 당일 부각 카드(12-29~)"),
    ("intelligence/market_concentration.db", "concentration_snapshot", "ts", None, "대형주 쏠림(12-05 수집 중단 — 날씨판이 대신)"),
    ("intelligence/kind_disclosure.db", "disc", "date", 5, "KIND 공시"),
    ("intelligence/feature_news.db", "news", "collected_at", 5, "[특징주] 뉴스"),
    ("intelligence/news_ledger.db", "kis_news", "collected_at", 1, "한투 뉴스 제목(인포스탁 증시요약·종목 특징·공시, 종목코드) — 리나 10분, 매일"),
    ("intelligence/news_ledger.db", "weather_news", "saved_at", 5, "날씨판 뉴스 층이 읽은 기사 전부(12-12~)"),
    ("intelligence/news_ledger.db", "theme_trend", "saved_at", 4, "인포스탁 오전·오후장 테마동향(강세·약세+이유) — 대장 📥 HTML 올리기(12-21~, 손으로 올려서 며칠 비어도 됨)"),
    ("intelligence/money_weather.db", "morning_snap", "date", 5, "07:10·08:55 미국 선물·원달러 스냅샷(12-12~)"),
    ("intelligence/hk_consensus.db", "reports", "date", 7, "한경 컨센서스 리포트"),
    ("intelligence/news_sentiment.db", "news_sentiment", "date", 5, "뉴스 감성(키워드)"),
    ("intelligence/mtn_morning.db", "mtn_morning", "date", 5, "MTN 아침 요약"),
    ("intelligence/youtube_picks.db", "youtube_picks", "created_at", 5, "유튜브 종목 추출"),
    ("intelligence/youtube_picks.db", "telegram_buzz", "created_at", 10, "방송 텔레그램 코너"),
    ("intelligence/ai_momentum_picks.db", "momentum_picks", "date", 5, "AI 모멘텀 픽"),
    ("backtest/data/backtest_data.db", "daily_ohlcv", "date", 5, "백테스트 일봉(200종목)"),
    ("backtest/data/backtest_data.db", "daily_leading_sectors", "date", 5, "주도 섹터(AI 판정)"),
    ("backtest/data/minute_cache.db", "bars", "date", 5, "한투 1분봉 캐시(신호 종목 16:05 수집 포함)"),
    # ── 자금시장 날씨판(11-17~, 키키 07:10) ──
    ("intelligence/money_weather.db", "global_daily", "date", 5, "글로벌 자금 지표(미국 지수·SOX·VIX·금리·달러·금·유가·BTC 등)"),
    ("intelligence/save_alerts.db", "alerts", "ts", 2, "세이브티커 알림 + 원래 기사 역추적(12-01~, 서버 크롬 켜져 있어야)"),
    ("intelligence/low_pbr_watch.db", "daily", "date", 4, "저PBR 추적(PBR<0.8·3년 흑자·시총 3천억↑) 매일 종가·PBR + 주주환원 공시(12-03~)"),
    ("intelligence/morning_picks_history.db", "picks", "date", 4, "오늘의 후보 날짜별 기록(고무공·반도체·반작용·방패 + 개수=회복 온도계, 12-02~)"),
    ("intelligence/sector_engine.db", "seen", "last_seen", 5, "섹터 엔진 — 들어온 종목(후보·리나 등록, 11-29~)"),
    ("intelligence/money_weather.db", "events", "created_at", 60, "이벤트 달력(실적·IPO·FOMC·금통위·규칙 달력·세이브티커·MTN — 출처 필수, 11-28 주기·섹터 칸)"),
    ("intelligence/money_weather.db", "board_daily", "date", 5, "날씨판 1차(07:10) 기록 — 키키 관제 근거"),
    ("intelligence/broker_view.db", "estimate", "snap_date", 3, "한투 종목 추정실적 매일 찍기(12-15~)"),
    ("intelligence/broker_view.db", "opinion", "date", 10, "한투 증권사별 투자의견(12-15 1년치 채움)"),
    ("intelligence/fair_value.db", "fair_value_daily", "date", 3, "💎 적정주가 3눈금(12-15~, 거래일 06:30 리나)"),
    ("intelligence/kiwoom_flow.db", "flow", "date", 3, "🧲 키움 통합(KRX+NXT) 기관·외국인 수급(12-17~, 1년치 채움, 거래일 20:10 리나)"),
    ("intelligence/money_weather.db", "intraday_weather", "date", None, "장중 날씨 판정 '걸렸을 것' 기록(12-15~, 관찰 — 안 걸린 날은 줄 없음)"),
    ("intelligence/money_weather.db", "midday_check", "date", 5, "2차 점검(11:50) 미국 야간선물·오전 흐름 기록"),
    ("intelligence/money_weather.db", "sector_board", "date", 5, "분야 날씨 기록(관찰)"),
    ("intelligence/money_weather.db", "news_board", "date", 5, "뉴스 층(1차 전일12~07시·2차 07~11:30, Claude 판단·출처)"),
    # ── 코인 ──
    ("backtestc/coin_backtest.db", "daily_ohlcv", "date", None, "코인 봉(12-06 cbot 접음)"),
    ("backtestc/coin_global.db", "funding", "ts", None, "펀딩비·김프 등 해외 지표(12-06 cbot 접음)"),
    # ── 의도적으로 멈춘 자료(참고) ── ★ 12-13 cbot·sbo2 DB는 보관 폴더(~/k-bot/archive_retired_bots_20261206/data)로 — 여기서 뺌
    ("lina_bot/kiwoom_pool_history.db", "kiwoom_pool_log", "scan_date", None, "키움 풀 추적(10-08 종료)"),
    ("backtest/data/backtest_data.db", "daily_flow", "date", None, "종목 수급(06-12 종료 — kr_stock_daily_data가 대신)"),
]


def last_date(path: str, table: str, col: str):
    c = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=5)
    try:
        v = c.execute(f"SELECT MAX({col}) FROM {table}").fetchone()[0]
        n = c.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    finally:
        c.close()
    return (str(v)[:10].replace("T", " ") if v else None), n


def main():
    today = datetime.date.today()
    bad = 0
    for path, table, col, allow, desc in CATALOG:
        full = os.path.join(BASE, path)
        if not os.path.exists(full):
            print(f"❌ {path}:{table} — 파일 없음 · {desc}")
            bad += 1
            continue
        try:
            d, n = last_date(full, table, col)
        except Exception as e:
            print(f"❌ {path}:{table} — {e} · {desc}")
            bad += 1
            continue
        if allow is None:
            print(f"⏸️ {path}:{table} 마지막 {d} ({n:,}줄) · {desc}")
            continue
        try:
            age = (today - datetime.date.fromisoformat(d[:10])).days if d else 9999
        except ValueError:
            age = 9999
        ok = age <= allow
        bad += not ok
        print(f"{'✅' if ok else '⚠️'} {path}:{table} 마지막 {d} ({age}일 전, {n:,}줄) · {desc}")
    print(f"\n{'🎉 전부 정상' if not bad else f'⚠️ 확인 필요 {bad}개'} — 지도: docs/DATA_CATALOG.md")


if __name__ == "__main__":
    main()
