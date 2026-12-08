"""
bot_maps.py — 🧭 봇 지도(대시보드 /botmap) (2026-12-08, 대장 "각 봇 지도 — 아라가 그리고 누리가 검수")
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
봇마다 '이 봇에 연결된 모든 것'을 한 장으로(★ 12-08 대장 "흐름도만으론 지도 아님 — 연결된 모든 프로그램·데이터 흐름·DB·외부 데이터"):
  ① 구성 프로그램(파일·역할·실행 방식) ② 데이터 흐름도(외부 → 수집 → DB → 봇 → 출력) ③ DB·파일(누가 쓰고 누가 읽나)
  ④ 외부 연결 ⑤ 이 봇을 보는 곳 ⑥ 실행·감시 + 한 줄 요약 · 하루 시간표 · 매수/매도 흐름도 · 안전장치 · 설정값.
작성: 아라(읽기 전용 분석) → 검수·수정: 누리(코드 대조) → 여기 게시. 순서 daybot(12-08) → sbot → 키키 → 리나·산야 → 기타.
코드가 바뀌면 이 지도도 같이 고칠 것(CHANGELOG 기준일을 'checked'에).
"""
import html as _h

MAPS = [
    {
        "id": "daybot", "name": "⚡ daybot — 단기 스윙 + 자사주", "checked": "2026-12-08 (아라 작성 · 누리 코드 대조)",
        "summary": "아침 후보(고무공·반도체·반작용)를 최대 7거래일 굴리는 단기 스윙 3슬롯(반작용 1 고정) + 자사주 공시를 잡는 전용 1슬롯. "
                   "12-03 전환으로 옛 엔진(조건검색·음봉·이벤트) 신규 매수는 꺼져 있고(DAYBOT_OLD_ENGINES=0) 남은 보유분 매도 감시만.",
        "timetable": [
            ("06:00", "리나가 오늘의 후보 계산(intelligence/morning_picks.json — 고무공·반도체·반작용·닻)"),
            ("07:10 · 08:55", "키키가 날씨 기록(쉼이면 신규 매수 정지, 방어면 금액 절반·반작용 위주)"),
            ("08:00", "감시 시작(5초 주기) — 보유 종목 매도 감시(프리장은 NXT 지정가)"),
            ("08:30", "시드 계단 점검 — 100만 단위 오르면 종목당 금액·일 손실 한도(5%) 올림, 500만 넘으면 출금 알림"),
            ("08:50~09:00", "주문 불가 구간(매도 보류)"),
            ("09:00", "자사주 엔진(공시 2분마다 수집, 장전 공시는 09:05부터, 장중 공시는 +2분 뒤)"),
            ("09:01~10:00", "단기 스윙 매수 창 · ★12-08 대장 !날씨해제 시 그때부터 60분 다시 열림(15:20까지)"),
            ("15:10", "기한 정리(스윙 7거래일째, 자사주 트레일링 전 5거래일째)"),
            ("15:20~15:30", "신규 매수 마감 · 동시호가 매도 보류"),
            ("15:30~19:50", "애프터장 매도(NXT, 없는 종목은 16:00~ KRX 애프터) — 익절 추적도 계속(대장 '줄 때 먹자')"),
        ],
        "buy": '''flowchart TD
    S["매수 점검"] --> G1{"정지·날씨 쉼·합산 손실 중단?"}
    G1 -->|"예"| X1["신규 매수 안 함"]
    G1 -->|"아니오"| G2{"daybot 일 손실 한도(시드 5%)?"}
    G2 -->|"예"| X2["오늘 신규 매수 끝"]
    G2 -->|"아니오"| R["국면 확인(20일선 위 종목 비율)"]
    R --> W1{"09:01~10:00 또는 날씨 해제 뒤 60분?"}
    R --> B1{"자사주 전용 1슬롯 비었나?"}
    W1 -->|"예"| P["오늘의 후보 읽기"]
    P --> D{"국면 35% 미만(하락장)?"}
    D -->|"예"| D2["고무공·반도체 1 + 반작용 1"]
    D -->|"아니오"| N2["3슬롯(반작용 1 고정) — 50%↑ 고무공 먼저 / 아래면 반도체 먼저"]
    N2 --> DF{"날씨 방어?"}
    DF -->|"방어"| CO["반작용 슬롯만"]
    D2 --> AMT["금액: 방어면 절반(57.5만), 보통·공격이면 전액(115만) — 국면 무관(12-08)"]
    DF -->|"보통·공격"| AMT
    CO --> AMT
    B1 -->|"예"| K["KIND 공시: 주주가치 목적 & 상장주식 1%↑ (하락장은 시총 1천억↑)"]
    K --> KA["금액 50만 고정"]
    AMT --> F["거르기: 보유·오늘 판 종목·리나 등록·다른 봇 보유·체결 대기"]
    KA --> F
    F --> C{"주문가능 현금 20만↑?"}
    C -->|"아니오"| SK["다음 분에 다시"]
    C -->|"예"| O["지정가 +1호가 · 수량 반올림(목표 +30%까지, 12-08)"]
    O --> V["30초 미체결이면 취소 → 실제 잔고로 맞춤"]''',
        "sell": '''flowchart TD
    P["보유 종목 현재가(웹소켓 → 안 되면 조회)"] --> T{"무엇으로 샀나"}
    T -->|"스윙"| S1{"-15% 이하?"}
    S1 -->|"예"| ALL["전량 매도"]
    S1 -->|"아니오"| S2{"7거래일째 15:10 이후?"}
    S2 -->|"예"| ALL
    S2 -->|"아니오"| S3{"+3% 닿았나(추적 시작)"}
    S3 -->|"추적 중"| S4{"+5% 30% 익절 했나"}
    S4 -->|"아직"| S5{"+5%?"}
    S5 -->|"예"| P30["30% 익절(2~3주면 1주, 12-08)"]
    S5 -->|"아니오, 고점 -4%"| ALL
    S4 -->|"했음"| S6{"고점 -3%?"}
    S6 -->|"예"| ALL
    T -->|"자사주"| B1{"트레일링 전: -10% 또는 5거래일째 15:10?"}
    B1 -->|"예"| ALL
    B1 -->|"+5%"| B2["30% 익절 → 고점 -2% 트레일링(최소 +1%)"]
    B2 --> ALL
    ALL --> TM{"매도 가능 시간?"}
    P30 --> TM
    TM -->|"08:50~09:00 · 15:20~15:30 · 20:00~08:00"| WAIT["보류"]
    TM -->|"가능"| EX["정규장 시장가 / 프리·애프터 NXT 지정가"]
    EX --> VF["90초 뒤 실제 잔고로 체결 확인 → 기록, 안 팔린 건 취소 후 다시"]''',
        "safety": [
            "날씨 쉼 → 신규 매수 정지(매도·손절 감시는 계속) · 대장 `!날씨해제`로 그날만 풀기",
            "daybot 일 손실 한도: 시드 계단의 5%(400만 → -20만, 12-08부터 계단 따라 올라감)",
            "4봇 합산 손실 한도 70만(키키 감시) → 넘으면 전봇 신규 매수 중단",
            "손실·본전으로 판 종목은 그날 다시 안 삼(익절은 허용)",
            "리나 등록 종목·다른 봇 보유·체결 대기 종목은 안 삼",
            "주문 가능 현금 20만 미만이면 안 삼 · 보충매수는 동시호가·손실 한도·첫 주문 체결 대기 중엔 안 함(12-08)",
        ],
        "settings": [
            ("스윙 슬롯", "3 (반작용 1 고정) · 하락장 주 1 + 반작용 1", "core/swing_pick.py SLOTS·COUNTER_SLOTS·DOWN_MAIN_SLOTS"),
            ("자사주 슬롯", "1 · 50만 고정", "core/buyback_signal.py AMOUNT"),
            ("종목당 금액", "115만(시드 400만) → 계단 따라 최대 150만 · 방어 절반", "BUY_AMT_PER_SLOT·DOWN_AMOUNT·seed_ladder"),
            ("스윙 매도", "+3% 추적 · +5% 30% 익절 · 고점 -4%/-3% · 손절 -15% · 최대 7거래일", "swing_pick START/TP1/TRAIL1/TRAIL2/STOP/HOLD_DAYS"),
            ("자사주 매도", "손절 -10% · 5거래일 · +5% 30% → 고점 -2%(최소 +1%)", "buyback_signal"),
            ("일 손실 한도", "시드 5%", "DAILY_LOSS_LIMIT"),
            ("수량 반올림", "목표 금액에 가장 가까운 주 수, 초과 30%까지", "BUY_ROUND_OVER"),
            ("해제 뒤 매수 창", "60분", "RELEASE_WINDOW_MIN"),
        ],
        "notes": "아라 검토(12-08) 10건 중 9건 수정 · 프리장·애프터 익절 추적은 대장 결정으로 그대로(리나는 정규장만 — 의도된 차이).",
    },
    {
        "id": "sbot", "name": "🤖 sbot — 스윙(6슬롯)", "checked": "2026-12-08 (아라 작성 · 누리 코드 대조)",
        "summary": "한투 스윙 계좌(리나 등록 키 @s). 5개 소스(관심그룹 NEW·SUB, 모멘텀, 완화, 유튜브 MTN·매경, S7 대형주 급락)를 한 줄로 경쟁시켜 "
                   "AI 점수 85점 이상만 6슬롯까지 삼. 손절 -10% 고정 · +5%에 30% 익절 → 고점 -3% 트레일링. 시드 계단 120만~200만(1,200만 넘으면 출금).",
        "timetable": [
            ("08:00", "일일 초기화 · 프리장 매도(NXT 지정가) 시작 · 20:00~08:00은 쉼"),
            ("08:30", "시드 계단 점검 — 100만 단위 오르면 종목당 금액 올림"),
            ("08:50~09:00", "주문 불가 구간"),
            ("09:20~", "신규 매수(5소스 후보 → AI 점수 → 85점 이상)"),
            ("10:00~14:30", "장중 하락 감지(코스피200·코스닥150 시가 -1.5%면 그날 매수 쉼)"),
            ("15:20~15:30", "동시호가 매도 보류"),
            ("15:30~20:00", "애프터장 매도(NXT, 없는 종목은 16:00~ KRX 애프터) · 저녁 보충 매수(70% 미만 체결분, 매수가 이하일 때만)"),
        ],
        "buy": '''flowchart TD
    S["매수 점검(60초)"] --> G1{"정지·날씨 쉼·합산 손실 중단?"}
    G1 -->|"예"| X1["신규 매수 안 함"]
    G1 -->|"아니오"| G2{"일 손실 -50만?"}
    G2 -->|"예"| X2["오늘 신규 매수 끝"]
    G2 -->|"아니오"| G3{"장중 하락 감지 켜짐?"}
    G3 -->|"예"| X3["오늘 남은 시간 쉼"]
    G3 -->|"아니오"| R{"하락장(국면 35% 미만)·전날 투매·날씨 방어?"}
    R -->|"예"| R1["1슬롯만"]
    R -->|"아니오"| R2["6슬롯(+익절 중 보너스)"]
    R1 --> C["후보: 관심그룹·모멘텀·완화·유튜브·S7"]
    R2 --> C
    C --> F["거르기: 보유·오늘 손실로 판 종목·리나 @s·시총·거래대금·60일 변동폭 3% 미만(하락장·S7 예외)"]
    F --> A["AI 점수(하이쿠) + 가산점 → 85점↑"]
    A --> RK["한 줄 순위(동점: 모멘텀>S7>완화>관심그룹>유튜브)"]
    RK --> AM["금액: 종목당 120만(계단) · 약한 장(국면 50% 미만) 절반 · 마지막 슬롯 20만~최대"]
    AM --> O["주문 · 수량 반올림(목표 +30%까지)"]
    O --> V["미체결 취소 시 실제 잔고로 맞춤"]''',
        "sell": '''flowchart TD
    P["보유 종목 현재가"] --> H{"!h 홀드?"}
    H -->|"예"| HOLD["매도 안 함"]
    H -->|"아니오"| S0{"단계 0: -10% 손절선?"}
    S0 -->|"닿음"| ALL["전량 매도"]
    S0 -->|"아니오"| T1{"+5%?"}
    T1 -->|"예"| P30["30% 익절 → 손절선 올림 → 단계 1"]
    T1 -->|"아니오"| WAIT0["계속 감시"]
    P30 --> S1{"단계 1: 고점 -3%?"}
    S1 -->|"예"| ALL
    ALL --> TM{"매도 가능 시간?"}
    TM -->|"08:50~09:00 · 15:20~15:30 · 20:00~08:00"| W["보류"]
    TM -->|"가능"| EX["정규장 시장가 / 프리·애프터 NXT 지정가"]
    EX --> PD["체결 대기(정규장 5분·장외 2분) → 잔고로 확인 뒤 기록"]
    PD -->|"안 팔림"| RB["남은 주문 취소 · 단계 되돌림 · 다음 루프에 다시"]''',
        "safety": [
            "날씨 쉼 → 정지 · 방어·하락장·전날 투매 → 1슬롯",
            "장중 하락 감지(10:00~14:30 -1.5%) → 그날 쉼",
            "일 손실 -50만 · 4봇 합산 -70만(키키) → 전봇 매수 중단",
            "손실·본전으로 판 종목 그날 재매수 금지(익절은 허용)",
            "리나가 관리하는 스윙 계좌 종목(@s)은 안 삼(12-07)",
            "매도는 체결 확인 뒤 기록 — 하한가 잠김·VI에도 가짜 기록 안 남음(12-08)",
        ],
        "settings": [
            ("슬롯", "6 (하락장·방어 1)", "MAX_POSITIONS·DOWN_SLOTS"),
            ("종목당 금액", "120만 → 계단 최대 200만 · 약한 장 절반", "BUY_1ST_AMT_BASE·seed_ladder"),
            ("매수 점수", "85점↑", "BUY_SCORE_ENTER"),
            ("손절", "-10% 고정(ATR 끔)", "core/sbot_strategy.py USE_ATR_STOP"),
            ("익절", "+5% 30% → 고점 -3%", "sbot_strategy"),
            ("변동폭 거르기", "60일 일간 3% 미만 제외", "LOW_VOL_PCT"),
            ("일 손실", "-50만", "DAILY_LOSS_LIMIT_KRW"),
            ("체결 대기", "정규장 300초 · 장외 120초", "PENDING_SELL_SEC_REGULAR·PENDING_SELL_SEC"),
        ],
        "notes": "아라 검토(12-08) P1·P2·P3 중 7건 수정 · 점수 계산 묶음(거래량 비율 미전달·신규 가산 중복·하이쿠 4.5)은 사는 종목이 바뀌어 12-19 평가 때.",
    },
]



# ★ 12-08 지도 본체 — 연결된 모든 것(코드에서 import·파일 경로·서비스·크론을 뽑아 누리가 정리)
PARTS = {
    "daybot": {
        "programs": [
            ("본체", "bots/daybot.py", "단기 스윙·자사주 매수, 매도 감시, 체결 확인, 키키 명령 처리", "systemd yeongam9-daybot(상시)"),
            ("부품", "core/swing_pick.py", "스윙 후보 읽기·슬롯 계산·매도 규칙(+3%·+5% 30%·-15%·7일)", "daybot이 불러 씀"),
            ("부품", "core/buyback_signal.py", "자사주 공시 분류·본문 읽기(주식 수·금액·목적)·매수 판정", "daybot이 불러 씀"),
            ("부품", "core/kis_api.py · core/kis_websocket.py", "한투 시세·주문·취소·잔고·주문가능 현금 / 실시간 체결가(웹소켓)", "daybot이 불러 씀"),
            ("부품", "core/daybot_db.py", "매매 기록·후보 로그 저장", "daybot이 불러 씀"),
            ("부품", "core/master_db.py", "4봇 통합 기록·보유(합산 손실 한도·성적표용)", "daybot이 불러 씀"),
            ("부품", "core/seed_ladder.py", "08:30 계좌 총액 → 시드 계단(종목당 금액·출금 알림)", "daybot이 불러 씀"),
            ("부품", "core/market_regime.py", "국면(20일선 위 종목 비율) 계산·기록", "daybot이 불러 씀"),
            ("부품", "core/weather_control.py", "오늘 날씨 읽기(쉼·방어·보통·공격·해제 시각)", "키키가 쓰고 daybot이 읽음"),
            ("부품", "core/common_utils.py · interface/notifier.py", "시간·상태 파일 잠금 읽기쓰기·호가 / 키키 DM 알림", "daybot이 불러 씀"),
            ("후보 공급", "intelligence/morning_picks.py", "06:00 고무공·반도체·반작용·닻 계산 → morning_picks.json", "리나 루프(06:00·09:10)"),
            ("후보 공급", "intelligence/rubber_ball.py · semi_pick.py · counter_pick.py", "고무공(3개월 주도 급락) · 반도체(김태성) · 반작용(AI 안 묻은 섹터)", "morning_picks가 불러 씀"),
            ("후보 공급", "intelligence/kr_heatmap.py · sector_watch", "한투 관심그룹 읽기·시세(분야 분류 원천)", "morning_picks가 불러 씀"),
            ("후보 공급", "intelligence/kind_disclosure.py", "거래소 KIND 오늘 공시 수집(자사주·소각 등)", "daybot 2분마다 + 리나 30분마다"),
            ("옛 엔진(꺼짐)", "intelligence/dip_leader.py · event_sector.py · sector_gate.py · theme_open_obs.py · kiwoom_api", "음봉·이벤트 섹터·섹터 관문·조건검색 — 12-03부터 신규 매수 안 함(남은 보유 매도만)", "daybot이 불러 씀"),
            ("관제", "interface/kiki.py · kiki_cmd.py · kiki_system.py", "!d 명령(상태·매도·정지), 날씨 기록, 로그 에러 재시작, 16:00 성적표", "systemd yeongam9-kiki"),
            ("기록", "core/account_ledger.py", "한투 계좌 체결 장부(산 주체: 봇·리나·대장)", "리나 20분마다"),
        ],
        "dataflow": '''flowchart LR
    subgraph 외부
      KIS["한투 API·웹소켓"]
      KIND["거래소 KIND 공시"]
      NAVER["네이버 재무·수정주가"]
      GRP["한투 관심그룹"]
    end
    subgraph 리나
      MP["morning_picks.py 06:00"]
      KD["kind_disclosure.py"]
      DD["collect_daily_data 20:10 일봉"]
    end
    subgraph 키키
      WX["날씨판 07:10·08:55"]
      KS["kiki_system 감시·성적표"]
    end
    GRP --> MP
    NAVER --> MP
    DD --> TF[("kr_theme_finance.db 일봉")]
    TF --> MP
    MP --> PJ[("morning_picks.json")]
    KIND --> KD --> KDB[("kind_disclosure.db")]
    WX --> ST[("daybot_state.json")]
    PJ --> DB1["⚡ daybot"]
    KDB --> DB1
    ST --> DB1
    TL[("three_month_leader_log.db 국면·지수")] --> DB1
    LW[("리나 manual_watch_state.json")] --> DB1
    KIS <--> DB1
    DB1 --> TH[("daybot_trade_history.db")]
    DB1 --> MD[("master_trades.db")]
    DB1 --> ST
    DB1 --> DM["키키 DM 알림"]
    MD --> KS
    TH --> DASH["대시보드"]
    KIS --> AL[("account_ledger.db")]''',
        "stores": [
            ("daybot_state.json", "보유 종목·추적 단계·날씨·정지·시드 계단·오늘 판 종목", "daybot · 키키(날씨·명령)", "키키 !d상태 · 대시보드 · 성적표"),
            ("daybot_trade_history.db", "trades(매매) · candidate_log(후보·건너뛴 이유)", "daybot", "성적표 · 대시보드 · 백테스트 · 계좌 장부(주체 판정)"),
            ("master_trades.db", "4봇 통합 매매·보유", "daybot·sbot", "합산 손실 한도(키키) · 성적표"),
            ("intelligence/morning_picks.json", "오늘의 후보(고무공·반도체·반작용·닻·방패)", "리나 morning_picks", "daybot 스윙 · 대시보드 🎯"),
            ("intelligence/kind_disclosure.db", "disc(공시 목록) · detail(자사주 본문 숫자)", "kind_disclosure(리나·daybot)", "daybot 자사주 엔진"),
            ("lina_bot/three_month_leader_log.db", "market_regime(국면) · market_index(지수 = 실제 거래일)", "리나·daybot", "국면·보유 거래일·직전 거래일"),
            ("lina_bot/kr_theme_finance.db", "일봉·종목 마스터·테마", "리나 크론(20:10 등)", "국면·후보 계산"),
            ("lina_bot/manual_watch_state.json", "리나 등록 종목(K·D·S)", "리나", "daybot이 겹치지 않게 제외"),
            ("account_ledger.db", "데이봇 계좌 체결 + 산 주체", "리나 20분마다", "성적표 📒 줄"),
            ("token_{계좌}.dat", "한투 토큰 캐시", "kis_api", "kis_api"),
        ],
        "external": [
            ("한투 OpenAPI", "시세·잔고·주문·취소·주문가능 현금·투자자 동향 · 웹소켓 체결가", "데이봇 기본 키(KIS_*)"),
            ("거래소 KIND", "오늘의 공시 목록·본문(키 없이)", "kind.krx.co.kr"),
            ("네이버 금융", "재무(올해 추정·분기)·수정주가 고점", "후보 계산(리나)"),
            ("한투 관심그룹", "대장이 앱에서 만든 분야 그룹(분류 원천)", "sector_watch"),
        ],
        "consumers": [
            ("키키", "!d상태·!d매도·정지·재시작, 16:00 성적표(데이봇 줄·📒·🪜), 로그 에러 자동 재시작, 합산 손실 한도"),
            ("대시보드", "메인 카드(손익), 🎯 후보, 🏁 대항전, 🤖 봇 기능, 🧭 지도"),
            ("리나", "D 계좌 등록 종목은 daybot이 안 건드림 · 계좌 장부 동기화"),
            ("외부 생존 신고", "yeongam9-daybot이 꺼지면 Healthchecks.io → 메일·산야"),
        ],
        "runs": [
            ("systemd yeongam9-daybot", "상시 · 루프 5초(장중)/60초(장외)"),
            ("timer yeongam9-watchdog-daybot", "30초마다 /tmp/hb_daybot 확인 → 5분 응답 없으면 재시작"),
            ("키키 kiki_system", "로그 에러(토큰·호출 한도) 2분 이어지면 재시작"),
            ("crontab heartbeat.sh", "5분마다 서비스 살아 있나 → Healthchecks.io"),
        ],
    },
    "sbot": {
        "programs": [
            ("본체", "bots/sbot.py", "5소스 후보 → AI 점수 → 6슬롯 매수, 매도 감시, 체결 대기·확인, 저녁 보충", "systemd yeongam9-sbot(상시)"),
            ("부품", "core/candidate_pool.py", "후보 풀: 관심그룹(NEW·SUB)·모멘텀·유튜브(MTN·매경, 2일 내 같은 전문가 1회)", "sbot이 불러 씀"),
            ("부품", "core/sbot_analyzer.py", "AI 점수(하이쿠) + 규칙 점수 · 결과 캐시", "sbot이 불러 씀"),
            ("부품", "core/sbot_strategy.py", "매도 규칙(-10%·+5% 30%·-3% 트레일링)·tracker", "sbot이 불러 씀"),
            ("부품", "core/sbot_db.py", "매매 기록·후보 로그·미체결 정리", "sbot이 불러 씀"),
            ("부품", "core/account_sync.py · risk_manager", "잔고 동기화(수동 매수·매도 감지) · 위험 계산", "sbot이 불러 씀"),
            ("부품", "core/intraday_guard.py", "장중 하락 감지(10:00~14:30 -1.5%)", "sbot이 불러 씀"),
            ("부품", "core/kis_api.py · kis_websocket.py · master_db · seed_ladder · market_regime · weather_control", "daybot과 같은 공용 부품", "sbot이 불러 씀"),
            ("후보 공급", "intelligence/youtube_stock_monitor.py · youtube_live_monitor.py", "유튜브 MTN·매경 추천 추출 → youtube_picks.db", "리나 안 스레드"),
            ("후보 공급", "AI 모멘텀(리나 am/pm)", "모멘텀 1픽 → ai_momentum_picks.db", "리나 루프"),
            ("후보 공급", "intelligence/sector_monitor.py", "섹터 순위·종목 모멘텀(거래량 비율·테마 가산점)", "systemd yeongam9-sector"),
            ("감시(알림만)", "intelligence/sbot_exit_watch.py", "예전 보유 종목 반등·꺾임 알림", "crontab 3분마다(장중)"),
            ("관제", "interface/kiki*.py", "!s 명령·!h 홀드·날씨·성적표·재시작", "systemd yeongam9-kiki"),
        ],
        "dataflow": '''flowchart LR
    subgraph 외부
      KIS["한투 API(스윙 계좌 KIS_*2)"]
      YT["유튜브 MTN·매경 라이브"]
      GRP["한투 관심그룹 NEW·SUB"]
      NEWS["뉴스"]
    end
    subgraph 리나
      YTM["유튜브 감시 → youtube_picks.db"]
      MOM["AI 모멘텀 → ai_momentum_picks.db"]
      CAP["15:40 투매 → cap_alert_state.json"]
      DD["일봉 → kr_theme_finance.db"]
    end
    SEC["sector_monitor(서비스) → sector_monitor.db"]
    WX["키키 날씨 → sbot_state.json"]
    YT --> YTM
    NEWS --> NS[("news_sentiment.db")]
    GRP --> CP["candidate_pool"]
    YTM --> CP
    MOM --> CP
    DD --> CP
    CP --> SB["🤖 sbot"]
    SEC --> SB
    CAP --> SB
    WX --> SB
    NS --> AI["sbot_analyzer(하이쿠)"]
    AI <--> SB
    AI --> AC[("sbot_ai_cache.db")]
    LW[("리나 manual_watch @s")] --> SB
    KIS <--> SB
    SB --> TH[("sbot_trade_history.db")]
    SB --> MD[("master_trades.db")]
    SB --> IG[("intraday_guard.json")]
    SB --> DM["키키 DM"]''',
        "stores": [
            ("sbot_state.json", "보유 추적(peak_tracker)·홀드·날씨·시드 계단·하락장 슬롯 종목·상태", "sbot · 키키", "키키 !s상태 · 대시보드"),
            ("sbot_trade_history.db", "trades · candidate_log", "sbot", "성적표 · 대시보드 · 백테스트 · 계좌 장부"),
            ("master_trades.db", "4봇 통합 매매·보유·위험", "sbot·daybot", "합산 손실 한도 · 성적표"),
            ("bots/sbot_ai_cache.db", "AI 점수 캐시", "sbot_analyzer", "sbot_analyzer(같은 날 재호출 줄임)"),
            ("intelligence/youtube_picks.db", "유튜브 추천(채널·전문가·목표가)", "리나 유튜브 감시", "candidate_pool"),
            ("intelligence/ai_momentum_picks.db", "AI 모멘텀 픽", "리나", "candidate_pool"),
            ("intelligence/sector_monitor.db", "섹터 순위·종목 모멘텀", "sector 서비스", "sbot 테마 가산점·거래량 비율"),
            ("intelligence/news_sentiment.db", "뉴스 감성", "news_crawler(07:50)", "sbot_analyzer"),
            ("lina_bot/cap_alert_state.json", "전날 투매 비율", "리나 15:40", "sbot 하락장 1슬롯"),
            ("core/intraday_guard.json", "오늘 장중 하락 감지 켜짐", "sbot", "sbot·키키"),
            ("lina_bot/kr_theme_finance.db", "일봉·마스터·테마", "리나 크론", "변동폭 거르기·국면·후보"),
            ("lina_bot/manual_watch_state.json", "리나 등록(@s = 스윙 계좌)", "리나", "sbot이 안 사고 관리에서 뺌"),
        ],
        "external": [
            ("한투 OpenAPI", "스윙 계좌(KIS_*2) 시세·잔고·주문·체결", "sbot"),
            ("유튜브 라이브", "MTN·매경 방송 음성(→ 종목 추출)", "리나 유튜브 감시"),
            ("Anthropic(클로드 하이쿠)", "후보 AI 점수", "sbot_analyzer"),
            ("한투 관심그룹", "NEW·SUB(대장 앱)", "candidate_pool"),
        ],
        "consumers": [
            ("키키", "!s상태·!h 홀드·!r 해제·매도·정지, 성적표, 재시작, 합산 손실 한도"),
            ("대시보드", "메인 카드, 🏁 대항전, 🤖 봇 기능, 🧭 지도"),
            ("sbot_exit_watch", "예전 보유 종목 알림"),
            ("리나", "S 계좌 등록 시 sbot이 넘겨줌(이관) · 계좌 장부"),
            ("외부 생존 신고", "yeongam9-sbot 꺼지면 알림"),
        ],
        "runs": [
            ("systemd yeongam9-sbot", "상시 · 60초 루프"),
            ("timer yeongam9-watchdog-sbot", "30초마다 하트비트 확인 → 5분 응답 없으면 재시작"),
            ("crontab sbot_exit_watch.py", "장중 3분마다(알림만)"),
            ("crontab news_crawler.py 07:50 · build_sector_db.py 16:30", "뉴스 감성 · 주도섹터"),
            ("crontab heartbeat.sh", "5분마다 → Healthchecks.io"),
        ],
    },
}

def _parts_html(bid: str) -> str:
    P = PARTS.get(bid)
    if not P:
        return ""
    e = _h.escape
    prog = "".join(f"<tr><td>{e(a)}</td><td><code>{e(b)}</code></td><td>{e(c)}</td><td class='small'>{e(d)}</td></tr>" for a, b, c, d in P["programs"])
    st = "".join(f"<tr><td><code>{e(a)}</code></td><td>{e(b)}</td><td class='small'>{e(c)}</td><td class='small'>{e(d)}</td></tr>" for a, b, c, d in P["stores"])
    ex = "".join(f"<tr><td>{e(a)}</td><td>{e(b)}</td><td class='small'>{e(c)}</td></tr>" for a, b, c in P["external"])
    co = "".join(f"<tr><td>{e(a)}</td><td>{e(b)}</td></tr>" for a, b in P["consumers"])
    rn = "".join(f"<tr><td><code>{e(a)}</code></td><td>{e(b)}</td></tr>" for a, b in P["runs"])
    return (f"<h3>🧩 구성 프로그램</h3><table><tr><th>구분</th><th>파일</th><th>하는 일</th><th>실행</th></tr>{prog}</table>"
            f"<h3>🔀 데이터 흐름</h3><pre class='mermaid'>{e(P['dataflow'])}</pre>"
            f"<h3>🗄️ DB·파일</h3><table><tr><th>이름</th><th>내용</th><th>쓰는 쪽</th><th>읽는 쪽</th></tr>{st}</table>"
            f"<h3>🌐 외부 연결</h3><table><tr><th>어디</th><th>무엇</th><th>쓰는 곳</th></tr>{ex}</table>"
            f"<h3>👀 이 봇을 보는 곳</h3><table>{co}</table>"
            f"<h3>⚙️ 실행·감시</h3><table>{rn}</table>")


def page() -> str:
    cards = []
    for m in MAPS:
        tt = "".join(f"<tr><td>{_h.escape(t)}</td><td>{_h.escape(d)}</td></tr>" for t, d in m["timetable"])
        sf = "".join(f"<li>{_h.escape(x)}</li>" for x in m["safety"])
        st = "".join(f"<tr><td>{_h.escape(a)}</td><td>{_h.escape(b)}</td><td class='small'>{_h.escape(c)}</td></tr>"
                     for a, b, c in m["settings"])
        cards.append(f"""<div class="card" id="{m['id']}"><h2>{_h.escape(m['name'])}</h2>
<div class="small">검수 {_h.escape(m['checked'])}</div><p>{_h.escape(m['summary'])}</p>
{_parts_html(m["id"])}
<h3>🕘 하루 시간표</h3><table>{tt}</table>
<h3>🛒 매수 흐름</h3><pre class="mermaid">{_h.escape(m['buy'])}</pre>
<h3>💰 매도 흐름</h3><pre class="mermaid">{_h.escape(m['sell'])}</pre>
<h3>🛡️ 안전장치</h3><ul>{sf}</ul>
<h3>⚙️ 설정값</h3><table><tr><th>항목</th><th>값</th><th>코드</th></tr>{st}</table>
<div class="small" style="margin-top:6px">📝 {_h.escape(m['notes'])}</div></div>""")
    return HTML.replace("__CARDS__", "".join(cards))


HTML = """<!DOCTYPE html><html lang="ko"><head><meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0"><meta name="theme-color" content="#0f1117"><title>봇 지도</title>
<style>
 :root{--bg:#0f1117;--card:#1a1d27;--bd:#2a2d3a;--tx:#e2e8f0;--sub:#94a3b8}
 *{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--tx);font-family:-apple-system,'Noto Sans KR',sans-serif;padding:4px 16px 40px}
 h1{font-size:18px;margin:6px 0 8px}h2{font-size:16px;margin:0 0 4px}h3{font-size:14px;margin:14px 0 6px}
 .card{background:var(--card);border:1px solid var(--bd);border-radius:12px;padding:14px;margin:10px 0}
 table{width:100%;border-collapse:collapse;font-size:13px}td,th{padding:5px 4px;border-bottom:1px solid var(--bd);text-align:left;vertical-align:top}
 th{color:var(--sub);font-weight:500;font-size:11px}.small{font-size:11px;color:var(--sub)}p{font-size:13px;line-height:1.5}
 ul{font-size:13px;padding-left:18px}code{font-size:12px;color:#93c5fd}pre.mermaid{background:#fff;border-radius:8px;padding:8px;overflow-x:auto}
</style></head><body>
<h1>🧭 봇 지도</h1><div class="small">아라 작성 → 누리 코드 대조 검수 → 게시 · 완료 daybot·sbot → 다음 키키 → 리나·산야 → 기타</div>
__CARDS__
<script src="https://cdn.jsdelivr.net/npm/mermaid@10.9.1/dist/mermaid.min.js"></script>
<script>mermaid.initialize({startOnLoad:true, theme:'default', flowchart:{useMaxWidth:true}});</script>
</body></html>"""
