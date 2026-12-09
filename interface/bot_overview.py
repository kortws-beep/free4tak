"""
bot_overview.py — 🧭 봇 지도 + 변경 이력 (대시보드 /bots, 2026-10-22 대장 요청 · 12-09 지도와 합침)
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
대장: "봇들에 어떤 기능이 붙어 있는지 정리 — 그래야 활용도 하고 추가할 것도 안다. 이후 변동 이력도.
       기존 두 화면(/lina, /feed)과 왔다 갔다 할 수 있게."
→ 기능 지도(INVENTORY)는 이 파일에 직접 적음 — 기능이 바뀌면 같이 고침(★ 날짜가 최근 7일이면 🆕).
   변경 이력은 docs/CHANGELOG_KO.md(odt 변경이력과 같은 한글 문장)를 읽고, 개발 기록(git)은 접어서 같이 보여줌.
★ 12-09 대장: "봇 기능과 지도를 합치고, 기능 자리에 지도 · 옆에 변경 이력 · 대항전은 따로 있으니 빼자"
   → 첫 탭 = 🧭 지도(interface/bot_maps.py, 아라 작성·누리 검수 docs/botmaps/<봇>.md). 지도가 아직 없는 봇은
   아래 INVENTORY(예전 기능 목록)를 '지도 준비 중'으로 접어서 보여 줌 — 지도가 생기면 그 봇 INVENTORY는 지워도 됨.
   봇이 바뀌면 지도(docs/botmaps)도 같이 고침. 대항전은 /engines 따로.
접속: http://100.81.218.118:5000/bots
"""
import os
import re
import datetime
import subprocess

_BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHANGELOG = os.path.join(_BASE, "docs", "CHANGELOG_KO.md")
NEW_DAYS = 7
# 대상 → (색, 아이콘)
TARGETS = {"sbot": ("#3b82f6", "🤖"), "daybot": ("#f59e0b", "⚡"), "cbot": ("#a855f7", "🪙"), "리나": ("#ec4899", "🌸"),
           "키키": ("#14b8a6", "🦊"), "대시보드": ("#64748b", "📱"), "서버": ("#475569", "🔐"), "분석": ("#22c55e", "🔬")}

# (텍스트, 들어간 날짜 또는 "") — 날짜가 최근 7일이면 🆕
INVENTORY = [
    {"id": "sbot", "name": "sbot — 스윙봇", "emoji": "🤖", "sub": "한투 스윙 계좌 · 시드 ~650만(계단 120만~200만, 1,200만 넘으면 출금) · 6슬롯 · 자세한 흐름은 🧭 지도", "groups": [
        ("🎯 종목 고르기", [
            ("5개 소스 한 줄 경쟁: 관심그룹(NEW·SUB)·모멘텀·완화·유튜브(MTN·매경)·S7 — 동점이면 모멘텀>S7>완화>관심그룹>유튜브", "2026-12-05"),
            ("S7: 대형주 8종목이 10일 고점 -10%면 급락 매수", ""),
            ("AI 점수(하이쿠) + NEW 가산점 → 85점 이상 · 09:20부터 · 60일 변동폭 3% 미만은 뺌(하락장·S7 예외)", "2026-12-06"),
            ("종목당 금액 같게(켈리 끔) · 마지막 슬롯도 20만~종목당 최대 · 고가주는 반올림(목표 +30%까지)", "2026-12-08"),
            ("리나가 스윙 계좌로 관리하는 종목(@s)은 안 삼 · 정규장 덜 체결분은 저녁 보충 매수", "2026-12-07"),
        ]),
        ("🛡️ 매수 막는 장치 (매도·손절은 항상 돔)", [
            ("날씨 쉼 → 정지 · 방어/하락장(국면 35% 미만)/전날 투매 → 1슬롯만", "2026-11-17"),
            ("장중 하락 감지: 10:00~14:30 코스피200·코스닥150 시가 대비 -1.5%면 그날 쉬기", "2026-10-19"),
            ("약한 장(국면 50% 미만) 매수금 절반 · 일 손실 -50만 · 4봇 합산 -70만이면 전봇 중단(키키 감시)", ""),
            ("재매수 금지: 손실·본전으로 판 종목만(익절 종목은 허용)", ""),
        ]),
        ("💰 매도", [
            ("손절 -10% 고정(ATR 끔) · 물타기 안 함", "2026-12-05"),
            ("+5%에 30% 익절(손절선 올림) → 나머지 고점 -3% 트레일링", "2026-12-05"),
            ("프리장·정규장·애프터장 모두 매도(동시호가·20시~08시만 쉼) — 체결 확인 뒤 기록(정규장 5분·장외 2분 기다림)", "2026-12-08"),
            ("!h 홀드 / !r 해제 · 대장이 직접 산 종목도 받아서 sbot 규칙으로(평단 바뀌면 손절·목표 다시 계산)", ""),
        ]),
    ]},
    {"id": "daybot", "name": "daybot — 단기 스윙 + 자사주", "emoji": "⚡", "sub": "한투 · 시드 ~414만(계단 115만~150만, 500만 넘으면 출금) · 스윙 3슬롯 + 자사주 1 · 자세한 흐름은 🧭 지도", "groups": [
        ("🎯 종목 고르기", [
            ("🔁 단기 스윙: 리나 06:00 후보(고무공·반도체·반작용) → 3슬롯(반작용 1 고정) · 09:01~10:00, 날씨 해제 뒤 60분", "2026-12-08"),
            ("하락장(국면 35% 미만): 고무공·반도체 1 + 반작용 1 · 금액은 날씨로(방어 절반, 보통 전액 — 국면 무관)", "2026-12-08"),
            ("🏦 자사주 엔진: 주주가치 목적·상장주식 1%↑ 자사주 공시 → 50만 전용 1슬롯(하락장은 시총 1천억↑)", "2026-11-27"),
            ("옛 엔진(조건검색·음봉·이벤트) 신규 매수 끔 — 남은 보유분 매도만", "2026-12-03"),
        ]),
        ("🛡️ 매수 막는 장치", [
            ("날씨 쉼 → 정지 · 방어면 금액 절반(하락장 아니면 반작용만)", "2026-12-08"),
            ("일 손실 = 시드 5%(계단 따라) · 재매수 금지 · 리나 등록·다른 봇 보유 안 삼", "2026-12-08"),
        ]),
        ("💰 매도", [
            ("스윙: +3% 추적 → +5% 30% 익절(2~3주면 1주) → 고점 -4%/-3% · 손절 -15% · 최대 7거래일", "2026-12-08"),
            ("자사주: 손절 -10% · 5거래일 · +5% 30% → 고점 -2%(최소 +1%)", ""),
            ("프리장·애프터장도 매도·익절 추적(대장 '줄 때 먹자') · 90초 뒤 실제 잔고로 체결 확인", "2026-12-08"),
        ]),
    ]},
    {"id": "cbot", "name": "cbot — 코인봇 (12-06 접음)", "emoji": "🪙", "sub": "⛔ 12-06 대장 결정으로 접음(7개월 -27만·하락장 구조적 손실) — 코드·기록 보관 · 아래는 마지막 설정", "groups": [
        ("🎯 종목 고르기", [
            ("필터 통과 전체 풀 + 고정 4개(BTC·ETH·XRP·SOL) · AI 점수 55+(최근 승률 따라 조정)", ""),
            ("위험 기준 금액: 손절 1번에 약 5만 · 최저 50만(마지막 빈 슬롯은 남은 돈 전부)", "2026-10-19"),
        ]),
        ("🛡️ 매수 막는 장치", [
            ("비트 24시간 -1% 미만이면 쉬기", "2026-10-16"),
            ("바이낸스 BTC 펀딩비 0.003%/8h 미만이면 쉬기", "2026-10-18"),
            ("일 손실 -15만 → 멈춤, 4시간마다 시장 점검(업비트 경보·원화마켓·뉴스·AI)", ""),
            ("손실·본전 매도 코인 5시간 재매수 금지", ""),
        ]),
        ("💰 매도", [
            ("손절 ATR×2 · 급락감지(10분 창 고점 대비 ATR×1, 야간 ×1.4)", ""),
            ("보호선: +2.5% 찍은 뒤 +0.3%로 내려오면 전량 매도(10-18 +3% → 10-24 +2.5%)", "2026-10-24"),
            ("+10% 조기 30% 익절 → 목표·트레일링", ""),
        ]),
        ("🪤 눌림목 주머니 (BTC·ETH·XRP·SOL 각 25만)", [
            ("7일 고가 -10% & 200일선 위면 매수 → +8% 익절 · 손절 없음 · 최대 20일", ""),
            ("매수선 3% 안에 들어온 슬롯만 cbot 현금에서 떼어둠", "2026-10-18"),
        ]),
    ]},
    {"id": "lina", "name": "리나 — 대장 수동매매 도우미", "emoji": "🌸", "sub": "키움 · 한투(데이봇 계좌) · 산야 채널", "groups": [
        ("📝 등록하고 자동 익절 (실제 매도)", [
            ("등록 종목 평단 N주 K|D → +3% 추적·고점 -4% 매도 / +5% 30% → 나머지 고점 -3%", ""),
            ("단타 종목 N주|N만 → 데이봇 시드로 매수(현재가+1호가) → +2% 30% → 트레일링(최소 +1%)", "2026-10-21"),
            ("국면 35% 넘으면 단타 종목 정리 알림(시드 반납)", "2026-10-21"),
            ("해제 종목 [매도가] K|D · 등록현황", ""),
        ]),
        ("🔔 장중 알림", [
            ("단타000(1분) · 주도주검색식3(3분) · 090930타점(1분, 키움과 맞출 때까지 기록만·알림 꺼짐)", "2026-10-22"),
            ("한투 관심그룹 섹터 감시 🚩(3분) · 09:35 시장 쏠림 브리핑", ""),
            ("🎢 널뛰기장(국면<35%) 코스피 -3%↓ 날 '최저점 통과'·'종가가 최저점(애프터장)' 매수 후보 알림 · `!널뛰기` · `… 널` 등록은 다음 날 15:10 정리", "2026-11-20"),
            ("⚠️ 리나 손절선 알림 — 등록 종목이 손절선(새 등록은 평단 -15%) 닿으면 하루 한 번 DM, 자동 매도 아님 · `손절 종목 가격|-N%|끔`", "2026-11-27"),
            ("🎯 09:10 오늘의 후보 — 고무공·반도체·반작용(12-01 추가)·방패를 한 번에 계산해 대시보드 🎯 후보 탭 + DM 짧게, `!방패`로 지금 방패 분야", "2026-11-26"),
            ("🗂️ 섹터 엔진 장부 — 종목 → 섹터·위치(공정·밸류체인·브랜드/ODM/유통)·고객사·인포스탁 꼬리표, 미분류 대기열+추천 · `!분류 종목` `!미분류` `!분류 종목 = 섹터 / 위치` · `!정리표`(엑셀 받기, 고쳐서 올리면 일괄 반영)", "2026-11-30"),
            ("📅 이벤트 수집(30분마다, 조용히) — 세이브티커 PDF [경제지표]·MTN 아침 받아쓰기(AI가 방송 문장만, 원문 출처)·규칙 달력 → 이벤트 표(주기: 매년·분기·월·주·돌발)", "2026-11-28"),
            ("🔬 `!반도체` 반도체 소부장 선별(김태성 전략) — 6개월 고점 -50%↓ & 올해 영업이익 증가 = 추가매수 검토, 이익 감소는 교체 후보, 내 보유 판정", "2026-11-26"),
            ("🔁 daybot 단기 스윙 엔진(12-03 전환) — 06:00 후보(고무공·반도체·반작용)로 09:01~10:00 빈 슬롯 채움: 반작용 전용 1 + 나머지(국면 50%↑ 고무공 먼저), 매도는 리나 일반 규칙(+3% 추적·+5% 30%·고점 -4/-3%)+손절 -15%+7거래일, 옛 조건검색·음봉·이벤트 엔진 신규매수 끔(자사주 엔진 유지)", "2026-12-03"),
            ("📺 매경 '일발장전' 추천 카드 매일 — 07:50에 띄워 07:58~08:52 녹화 → 화면 카드(매수·목표·손절·출연자)만 하이쿠로 읽음(지난 성과 카드는 뺌) → mk_cards.db·산야·🎯 후보 📺 카드, 하루 약 $0.11 · sbot 연결은 12-19 평가 뒤", "2026-12-09"),
            ("📉 `!저PBR` 주가 누르기 방지법 대상 중 질 좋은 저PBR 추적(PBR<0.8·3년 연속 영업흑자·시총 3천억↑, 월요일 다시 고름) — 매일 16:40 기록·주주환원 공시, 검증되면 방패 한 자리(대장)", "2026-12-03"),
            ("⚓ `!닻` 미국 닻 → 한국 관련주 — 미국 대표주 어젯밤 등락 + 대장 분류 관련주 묶음(블룸에너지: 비나텍·LS ELECTRIC·LS머트리얼즈·코세스·서진시스템), `!분류`에도 ⚓ 표시", "2026-12-02"),
            ("⚖️ `!반작용` !반도체 반대편 — AI 안 묻은 분야(조선·방산·2차전지·바이오·화장품·방패 등)에 같은 기준(고점 -50%↓ & 이익 증가), 고점은 네이버 수정주가", "2026-12-01"),
        ]),
        ("📊 장 마감 뒤", [
            ("15:40 투매 계산(신저가 40%+ → sbot 다음 날 쉬기용 상태만 저장 · 매수 알림·바닥 재시험·08:50 아침 규칙은 고무공·널뛰기장으로 진화해 폐기)", "2026-11-20"),
            ("16:00 봇 성적표 · AI 모멘텀 체크인 · 18:30 지수·투자자·선물·금투협(반대매매) 수집", ""),
        ]),
        ("☀️ 아침", [
            ("07:50쯤 MTN 아침 방송(06:00~07:40 미장·국장·섹터) + 08:20쯤 오늘 전문가 전략(07:40~08:10) 라이브 받아쓰기 요약 → 산야(평일)", "2026-11-03"),
            ("07:00 뉴스 · 07:20 스윙 마스터 리포트 · 07:30 융합 브리핑 · 08:50 MBN 요약 · 08:55 AI 모멘텀", ""),
            ("'isee5' 관심그룹(5종목) 급등 알림: A 5분 +3%↑·대금 급증 / B 계단식 → 고가 돌파 (09:00~15:20, 1분)", "2026-11-07"),
            ("명령: !국면 !투매 !쏠림 !섹터 !주도주 !단타 !추세 !성적표 !성과 !전체성과", ""),
        ]),
    ]},
    {"id": "kiki", "name": "키키 — 봇 관리", "emoji": "🦊", "sub": "키키 채널", "groups": [
        ("🛠️ 관리", [
            ("봇마다 !s / !daybot / !c + 상태·시작·정지·재시작·매도 · !전체상태", ""),
            ("!리스크중단/재개 · !점수기준 · !h/!r · !분석오늘 · !브리핑 · !git", ""),
            ("업비트 점검 공지 감시(사전·1시간 전·시작/종료)", "2026-10-19"),
        ]),
    ]},
    {"id": "infra", "name": "대시보드 · 데이터", "emoji": "📱", "sub": "Tailscale 전용", "groups": [
        ("📱 화면", [
            ("/ 봇 합산 손익·포지션·긴급 전봇 중단", ""),
            ("/lina 리나 등록종목 + 매도선 + 전량 매도·해제(PIN)", "2026-10-20"),
            ("/feed 키키·리나·산야 메시지 모아보기", "2026-10-20"),
            ("/bots 이 화면 — 🧭 봇 지도(아라 작성·누리 검수) + 변경 이력 · 대항전은 /engines 따로", "2026-12-09"),
            ("/engines 🏁 엔진 대항전 — 봇별 '산 곳·판 이유'마다 손익 줄 세우기(오늘·이번 주·이번 달)", "2026-10-24"),
            ("/picks 📺 유튜브 카드(매경·MTN) — 최근 5방송일 화면 추천 카드 + 지금 시세(매수가 대비·목표까지·🎯 목표 도달·🛑 손절선 아래)", "2026-12-09"),
            ("🤝 손님 화면 :5100 — 큰형님 공유용 오늘의 후보(대장 보유 뺌·설명 자세히), 허용 IP만(키키 `!손님ip`, ufw는 대장)", "2026-12-09"),
            ("/map 🗺️ 우리 섹터맵 — 한투 관심그룹(대장 분야) 히트맵, 칸=거래대금·시총·균등, 색=등락, new·SUB·isee5 따로", "2026-11-24"),
            ("/map 🇺🇸 미국 짝꿍 — 분야별 미국 대표 2~3개 밤사이 등락 ⭐(+2%↑)/🔻(-2%↓), 2년 검증상 잘 맞는 8개 분야만 진하게", "2026-11-25"),
            ("/calendar 📅 이벤트 달력 — 1년치 이벤트(색=주기) + 🎯 미리 사기 창(✅ CES 반도체·IT·지스타 게임 · ❌ 블프 화장품·배당락 통신 등, 섹터 ETF 10년 검증) · 앞으로 30일", "2026-11-28"),
        ]),
        ("🗄️ 쌓는 데이터", [
            ("일봉 20:10 · 투자자 20:30 · FDR 시세/지수 20:40 · 섹터 DB 16:30 · 쏠림 지수 30분", ""),
            ("09:15/30/45 주도 테마 기록(daybot 재검증용)", "2026-10-19"),
            ("08:50 아침 알림에 프리장 섹터 테마 1~3위·종목 1~3위(08:45 NXT 기준)", "2026-10-26"),
            ("[특징주] 뉴스 30분마다(시각·종목·등락, 국장만) · 유튜브 추천 25일 지난 건 보관", "2026-11-05"),
            ("거래원(외국계 창구) 장중 6번 스냅샷 — 잠정 수급과 비교", "2026-11-06"),
            ("15:45 종목별 외국인·기관 장중 잠정 수급(하루 5회 집계, 약 290종목) — 외국인 귀환 엔진 검증용", "2026-11-05"),
            ("08:30/45/55 프리장(NXT) 주도 테마 + 테마별 1~3위 기록 — '프리장은 섹터, 본장은 그 섹터 1~3위' 검증용", "2026-10-26"),
            ("코인: 업비트 봉 09:05 · 펀딩비·미결제·김프 09:10 · 30초 시세", "2026-10-18"),
            ("유튜브 06:00 · MBN 추천주 14:30 · 뉴스 07:50", ""),
        ]),
        ("💤 꺼둔 것", [
            ("09:19 시장 쏠림 안전장치(서비스 정지 방식)", "2026-10-20"),
            ("단타 리서치 스카우트", ""),
        ]),
    ]},
]


def _is_new(d: str, today: datetime.date) -> bool:
    try:
        return bool(d) and (today - datetime.date.fromisoformat(d)).days < NEW_DAYS
    except ValueError:
        return False


def inventory(today: datetime.date = None) -> list:
    today = today or datetime.date.today()
    out = []
    for b in INVENTORY:
        groups = [{"title": t, "items": [{"text": x, "since": d, "new": _is_new(d, today)} for x, d in items]}
                  for t, items in b["groups"]]
        out.append(dict(b, groups=groups, new=sum(i["new"] for g in groups for i in g["items"])))
    return out


_LINE = re.compile(r"^-\s*(\d{4}-\d{2}-\d{2})\s*\|\s*([^|]+?)\s*\|\s*(.+)$")


def changelog(path: str = CHANGELOG) -> list:
    """[{"date","target","text","color","icon"}] 최신 위."""
    out = []
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                m = _LINE.match(line.strip())
                if m:
                    color, icon = TARGETS.get(m.group(2), ("#64748b", "•"))
                    out.append({"date": m.group(1), "target": m.group(2), "text": m.group(3), "color": color, "icon": icon})
    except OSError:
        pass
    return sorted(out, key=lambda x: x["date"], reverse=True)


def git_log(days: int = 14, limit: int = 80) -> list:
    """개발 기록(git) [{"when","msg"}] — 실패하면 []."""
    try:
        r = subprocess.run(["git", "-C", _BASE, "log", f"--since={days}.days", f"-n{limit}", "--date=format:%m-%d %H:%M",
                            "--pretty=%ad\t%s"], capture_output=True, text=True, timeout=5)
        return [{"when": w, "msg": m} for w, m in (ln.split("\t", 1) for ln in r.stdout.splitlines() if "\t" in ln)]
    except Exception:
        return []


def build() -> dict:
    return {"bots": inventory(), "changes": changelog(), "git": git_log(), "targets": list(TARGETS)}


MAP_SKIP = {"cbot"}     # 접은 봇은 지도 탭에 안 띄움


def _fallback_cards(have: set) -> str:
    """지도(MAPS)가 아직 없는 봇 → 예전 기능 목록을 접어서(지도 준비 중)."""
    import html as _h
    out = []
    for b in inventory():
        if b["id"] in have or b["id"] in MAP_SKIP:
            continue
        body = "".join(f"<div class='gt'>{_h.escape(g['title'])}</div>" + "".join(
            f"<div class='it {'new' if i['new'] else ''}'>{_h.escape(i['text'])}</div>" for i in g["items"]) for g in b["groups"])
        out.append(f"<div class='card' id='{b['id']}'><details><summary>{b['emoji']} <b>{_h.escape(b['name'])}</b>"
                   f" <span class='small'>· 지도 준비 중 — 예전 기능 목록</span></summary>{body}</details></div>")
    return "".join(out)


def page() -> str:
    """★ 12-09 /bots — 🧭 지도(첫 탭) + 📜 변경 이력."""
    import bot_maps
    have = {m["id"] for m in bot_maps.MAPS}
    names = [(m["id"], m["name"].split(" — ")[0]) for m in bot_maps.MAPS] + \
            [(b["id"], b["emoji"] + " " + b["name"].split(" ")[0]) for b in INVENTORY if b["id"] not in have and b["id"] not in MAP_SKIP]
    jump = "".join(f"<a class='chip' href='#{i}'>{n}</a>" for i, n in names)
    p1 = f"<div class='chips'>{jump}</div>" + bot_maps.cards_html() + _fallback_cards(have)
    return (HTML.replace("__MAPCSS__", bot_maps.CSS).replace("__MAP__", p1).replace("__MAPJS__", bot_maps.SCRIPTS))


def engines_html() -> str:
    """★ 10-24 /engines — 엔진 대항전만 바로 여는 화면(12-09부터 /bots에선 대항전 탭을 뺌 → 여기서만)."""
    return (HTML.replace("<title>봇 지도</title>", "<title>엔진 대항전</title>")
            .replace("<h1>🧭 봇 지도</h1>", "<h1>🏁 엔진 대항전</h1>")
            .replace('<div class="tabs">', '<div class="tabs" style="display:none">')
            .replace("__MAPCSS__", "").replace("__MAP__", "").replace("__MAPJS__", "")
            .replace("let __t=1;try{__t=localStorage.getItem('bots_tab')=='2'?2:1}catch(e){};tab(__t);", "tab(3);"))


NAV = """<nav class="nav"><a href="lina" data-p="lina">📋 리나</a><a href="feed" data-p="feed">🗂️ 메시지</a><a href="bots" data-p="bots">🧭 봇 지도</a><a href="engines" data-p="engines">🏁 대항전</a><a href="weather" data-p="weather">🌦️ 날씨</a><a href="map" data-p="map">🗺️ 맵</a><a href="picks" data-p="picks">🎯 후보</a><a href="calendar" data-p="calendar">📅 달력</a></nav>
<style>.nav{display:flex;gap:6px;margin:0 0 10px;position:sticky;top:0;background:var(--bg);padding:8px 0;z-index:5;overflow-x:auto;scrollbar-width:none}.nav::-webkit-scrollbar{display:none}
.nav a{flex:1 0 auto;text-align:center;padding:8px 2px;white-space:nowrap;border-radius:10px;border:1px solid var(--bd,#2a2d3a);color:var(--sub,#94a3b8);
text-decoration:none;font-size:13px;background:var(--card,#1a1d27)}.nav a.on{color:var(--tx,#e2e8f0);border-color:var(--tx,#e2e8f0);font-weight:700}</style>
<script>document.querySelectorAll('.nav a').forEach(a=>{if(location.pathname.endsWith('/'+a.dataset.p))a.classList.add('on')});
// ★ 11-26 대장 "맵에서 n 누르면 다음 화면으로" — n 다음 · p 이전 · 1~8 바로 가기(11-28 📅 달력 추가). 한글 입력 상태여도 되게 키 자리(e.code)로 봄,
//   입력칸(리나 PIN 등)에서 칠 땐 꺼짐. 큰 화면 모드(?tv=1)는 넘어가도 유지
// ★ 11-28 대장 "노트북 덮어 두고 마우스로" — 오른쪽 아래 ◀ ▶ 버튼(평소 흐리게, 마우스 올리면 진하게, 큰 화면 모드에서도 보임)
if(!window.__navKeys){window.__navKeys=1;
 const go=d=>{const L=[...document.querySelectorAll('.nav a')];if(!L.length)return;let i=L.findIndex(a=>a.classList.contains('on'));if(i<0)i=0;
  const j=typeof d==='string'?+d:(i+d+L.length)%L.length;if(j===i||j<0||j>=L.length)return;
  const tv=new URLSearchParams(location.search).has('tv')||document.body.classList.contains('tv');location.href=L[j].getAttribute('href')+(tv?'?tv=1':'')};
 document.addEventListener('keydown',e=>{
 if(e.ctrlKey||e.metaKey||e.altKey)return;const t=e.target;if(t&&(/^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName)||t.isContentEditable))return;
 let j=null;if(e.code==='KeyN')j=1;else if(e.code==='KeyP')j=-1;
 else{const m=/^(Digit|Numpad)([1-9])$/.exec(e.code);if(m)j=String(+m[2]-1)}
 if(j==null)return;e.preventDefault();go(j)});
 const f=document.createElement('div');f.className='navfloat';
 f.innerHTML='<button type="button" title="이전 화면 (p)">◀</button><button type="button" title="다음 화면 (n)">▶</button>';
 const [b1,b2]=f.querySelectorAll('button');b1.onclick=()=>go(-1);b2.onclick=()=>go(1);
 const add=()=>document.body.appendChild(f);document.body?add():document.addEventListener('DOMContentLoaded',add)}</script>
<style>.navfloat{position:fixed;right:14px;bottom:14px;display:flex;gap:8px;z-index:50;opacity:.35;transition:opacity .2s}
.navfloat:hover{opacity:1}.navfloat button{width:52px;height:52px;border-radius:50%;border:1px solid var(--bd,#2a2d3a);
background:var(--card,#1a1d27);color:var(--tx,#e2e8f0);font-size:22px;cursor:pointer}</style>"""

HTML = """<!DOCTYPE html>
<html lang="ko"><head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">
<meta name="apple-mobile-web-app-capable" content="yes"><meta name="mobile-web-app-capable" content="yes">
<meta name="theme-color" content="#0f1117">
<title>봇 지도</title>
<style>
 :root{--bg:#0f1117;--card:#1a1d27;--bd:#2a2d3a;--tx:#e2e8f0;--sub:#94a3b8}
 *{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--tx);font-family:-apple-system,'Noto Sans KR',sans-serif;padding:4px 16px 40px}
 h1{font-size:18px;margin:4px 0 2px}.sub{color:var(--sub);font-size:12px}
 .tabs{display:flex;gap:6px;margin:10px 0}.tabs button{flex:1;padding:8px;border-radius:10px;border:1px solid var(--bd);background:var(--card);color:var(--sub);font-size:14px}
 .tabs button.on{color:var(--tx);border-color:var(--tx);font-weight:700}
 .chips{display:flex;gap:6px;flex-wrap:wrap;margin:6px 0}.chip{padding:5px 10px;border-radius:14px;border:1px solid var(--bd);background:var(--card);color:var(--sub);font-size:12px}
 .chip.on{color:var(--tx);border-color:var(--tx)}
 .bot{background:var(--card);border:1px solid var(--bd);border-radius:12px;margin:8px 0;overflow:hidden}
 .bh{display:flex;justify-content:space-between;align-items:center;padding:12px;cursor:pointer}
 .bn{font-size:16px;font-weight:700}.bs{font-size:12px;color:var(--sub);margin-top:2px}
 .badge{font-size:11px;background:#7c3aed;color:#fff;border-radius:8px;padding:1px 6px;margin-left:6px}
 .bb{padding:0 12px 10px;display:none}.bot.open .bb{display:block}
 .gt{font-size:13px;color:var(--sub);margin:10px 0 4px;font-weight:700}
 .it{font-size:14px;line-height:1.45;padding:3px 0 3px 10px;border-left:2px solid var(--bd);margin:3px 0}
 .it.new{border-left-color:#7c3aed}.nw{font-size:11px;color:#c4b5fd;margin-left:4px}
 .day{color:var(--sub);font-size:12px;margin:14px 0 4px;border-bottom:1px solid var(--bd);padding-bottom:2px}
 .ch{background:var(--card);border:1px solid var(--bd);border-left:5px solid #64748b;border-radius:10px;padding:8px 10px;margin:6px 0;font-size:14px;line-height:1.45}
 .tg{font-size:11px;color:#fff;border-radius:8px;padding:0 6px;margin-right:6px}
 details{margin-top:14px}summary{color:var(--sub);font-size:13px;cursor:pointer}
 .er{background:var(--card);border:1px solid var(--bd);border-radius:10px;padding:8px 10px;margin:6px 0}
 .eh{display:flex;justify-content:space-between;font-size:14px}.eb{height:6px;border-radius:3px;margin-top:5px;background:var(--bd);overflow:hidden}
 .eb i{display:block;height:100%}.es{font-size:12px;color:var(--sub);margin-top:3px}.tot{display:flex;gap:6px;flex-wrap:wrap;margin:6px 0}
 .tot span{font-size:12px;border:1px solid var(--bd);border-radius:8px;padding:3px 8px;background:var(--card)}
 .git{font-size:12px;color:var(--sub);padding:3px 0;border-bottom:1px dashed var(--bd)}.git b{color:var(--tx);font-weight:400}
 a.chip{text-decoration:none}__MAPCSS__
</style></head><body>
""" + NAV + """
<h1>🧭 봇 지도</h1><div class="sub" id="at">불러오는 중…</div>
<div class="tabs"><button id="t1" class="on" onclick="tab(1)">🧭 지도</button><button id="t2" onclick="tab(2)">📜 변경 이력</button><button id="t3" style="display:none" onclick="tab(3)">🏁 대항전</button></div>
<div id="p1">__MAP__</div>
<div id="p2" style="display:none"><div class="chips" id="cf"></div><div id="cl"></div>
 <details><summary>🛠️ 개발 기록(git, 최근 14일)</summary><div id="gl"></div></details></div>
<div id="p3" style="display:none"><div class="chips" id="ep"></div><div class="sub" id="es"></div><div id="el"></div>
 <div class="sub" style="margin-top:10px">sbot·daybot은 '산 곳', cbot은 '판 이유'별 · 금액은 매수·매도가 차이×수량(수수료 전) · 리나는 수량 기록이 없어 수익률만</div></div>
__MAPJS__
<script>
let D=null,fc='전체',openSet=new Set();
try{openSet=new Set(JSON.parse(localStorage.getItem('bots_open')||'[]'));fc=localStorage.getItem('bots_fc')||'전체'}catch(e){}
const esc=s=>s.replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
let ep='week';try{ep=localStorage.getItem('bots_ep')||'week'}catch(e){}
const P={day:'오늘',week:'이번 주',month:'이번 달'};
const won=n=>(n>0?'+':'')+Math.round(n).toLocaleString('ko-KR')+'원';
async function loadE(){
 document.getElementById('ep').innerHTML=Object.entries(P).map(([k,v])=>`<button class="chip ${ep==k?'on':''}" onclick="setE('${k}')">${v}</button>`).join('');
 try{const E=await (await fetch('api/engines?p='+ep)).json();
  const mx=Math.max(1,...E.rows.filter(r=>r.krw!=null).map(r=>Math.abs(r.krw)));
  document.getElementById('es').innerHTML=`<div class="tot">${Object.entries(E.totals).map(([b,v])=>`<span>${({sbot:'🤖 sbot',daybot:'⚡ daybot',cbot:'🪙 cbot'})[b]||b} <b style="color:${v>=0?'#ef4444':'#4dabf7'}">${won(v)}</b></span>`).join('')}</div>${E.since} 이후 매도 기준`;
  document.getElementById('el').innerHTML=E.rows.map((r,i)=>{const c=(r.krw??r.avg??0)>=0?'#ef4444':'#4dabf7';
   const w=r.krw==null?0:Math.abs(r.krw)/mx*100;
   return `<div class="er"><div class="eh"><span>${i+1}. ${r.bot_name} · <b>${esc(r.engine)}</b></span><b style="color:${c}">${r.krw==null?'-':won(r.krw)}</b></div>
    <div class="eb"><i style="width:${w}%;background:${c}"></i></div>
    <div class="es">${r.n}건 · 승 ${r.wins} · 평균 ${r.avg==null?'-':(r.avg>0?'+':'')+r.avg.toFixed(2)+'%'}</div></div>`}).join('')||'<div class="er">이 기간엔 매도 기록이 없어요</div>';
 }catch(e){document.getElementById('el').innerHTML='<div class="er">⚠️ 불러오기 실패</div>'}
}
function setE(k){ep=k;try{localStorage.setItem('bots_ep',k)}catch(e){};loadE()}
function tab(n){if(n==3)loadE();[1,2,3].forEach(i=>{document.getElementById('p'+i).style.display=i==n?'':'none';document.getElementById('t'+i).classList.toggle('on',i==n)});
 if(n==1&&window.renderMaps)renderMaps();   // 지도는 보이는 상태에서 그려야 그림 크기가 맞음
 if(n!=3)try{localStorage.setItem('bots_tab',n)}catch(e){}}
function tog(id){openSet.has(id)?openSet.delete(id):openSet.add(id);try{localStorage.setItem('bots_open',JSON.stringify([...openSet]))}catch(e){};render()}
function setF(t){fc=t;try{localStorage.setItem('bots_fc',t)}catch(e){};render()}
function render(){
 document.getElementById('cf').innerHTML=['전체',...D.targets].map(t=>`<button class="chip ${fc==t?'on':''}" onclick="setF('${t}')">${t}</button>`).join('');
 let day='',h='';
 for(const c of D.changes){if(fc!='전체'&&c.target!=fc)continue;if(c.date!=day){day=c.date;h+=`<div class="day">${day}</div>`}
  h+=`<div class="ch" style="border-left-color:${c.color}"><span class="tg" style="background:${c.color}">${c.icon} ${esc(c.target)}</span>${esc(c.text)}</div>`}
 document.getElementById('cl').innerHTML=h||'<div class="ch">기록 없음</div>';
 document.getElementById('gl').innerHTML=D.git.map(g=>`<div class="git">${g.when} <b>${esc(g.msg)}</b></div>`).join('');
}
async function load(){try{D=await (await fetch('api/bots')).json();
 document.getElementById('at').textContent=`봇이 바뀌면 지도도 같이 고침 · 변경 이력 ${D.changes.length}건`;render()}
 catch(e){document.getElementById('at').textContent='⚠️ 불러오기 실패'}}
let __t=1;try{__t=localStorage.getItem('bots_tab')=='2'?2:1}catch(e){};tab(__t);
load();
</script></body></html>"""
