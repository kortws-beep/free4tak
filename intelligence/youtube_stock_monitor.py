"""
youtube_stock_monitor.py — 유튜브 경제방송 추천종목 모니터링
================================================================
[하는 일]
MTN(머니투데이방송)/매일경제TV 유튜브 채널을 모니터링해서 새 영상이
올라오면 자막(자동생성 한글 캡션)을 가져와 AI(2026-11-10부터 Claude Haiku 5.5, 예전엔 로컬 Ollama)로
"추천/주목 종목"을 추출, (날짜, 종목명)만 DB에 저장한다.

[동작 방식]
1. 채널의 /videos 탭 HTML에 박혀있는 ytInitialData JSON을 파싱해 최신
   영상 목록을 가져온다 (유튜브 공식 RSS(feeds/videos.xml)는 2026-09
   기준 완전히 404 — 이 프로젝트에서 새로 확인된 사실, API 키 없이
   쓰려면 페이지 스크래핑이 유일한 방법).
2. 채널별로 마지막으로 처리한 video_id를 상태파일에 저장해두고, 그
   이후에 올라온 영상만 신규 처리 (최초 실행 시엔 과거 전체를 백필하지
   않도록 최근 N개로 캡).
3. youtube-transcript-api로 한국어 자동자막 텍스트를 가져온다.
4. 로컬 ollama(llama3.1:8b, ~5GB — 카드가 8GB라 여유있게 안전권 모델
   선택, 하루 1회/영상당 잠깐만 뜨므로 GPU 상시 점유 문제는 없음)로
   "실제로 추천/주목한 개별 종목명"만 뽑아 JSON 배열로 받는다.
5. AI가 뽑은 이름은 kr_theme_finance.db 실제 상장 종목명과 대조해서
   존재하지 않는(할루시네이션) 이름은 걸러낸다.
6. (날짜, 종목명, 채널, 영상제목, video_id) 로 저장 — 요청대로 실사용
   조회 대상은 날짜+종목명 두 가지뿐이고 나머지는 중복방지/추적용.

크론: 하루 1회 (대장 요청 "24시간.. 하하하")
================================================================
"""
import os
import sys
import re
import json
import time
import sqlite3
import datetime
import requests

_here = os.path.dirname(os.path.abspath(__file__))
_base = os.path.dirname(_here)
# ★ 2026-09-25: lina_bot 추가 — 수동매매 참고용 리포트에 촉매
#   교차확인 강조표시를 붙이면서 swing_master의 기존 검증된 소스함수를
#   재사용하기 위함 (아래 build_manual_ref_report_lines 참고).
for _d in ["core", "intelligence", "interface", "bots", "lina_bot", ""]:
    _p = os.path.join(_base, _d)
    if _p not in sys.path:
        sys.path.insert(0, _p)

from dotenv import load_dotenv
for _ep in [os.path.join(_here, ".env"), os.path.join(_base, ".env")]:
    if os.path.exists(_ep):
        load_dotenv(_ep)
        break

try:
    import anthropic as _anthropic
except ImportError:
    _anthropic = None

from youtube_transcript_api import YouTubeTranscriptApi

# ── 경로 ──────────────────────────────────────────────────────
_BASE       = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH     = os.path.join(_BASE, "intelligence", "youtube_picks.db")
STATE_PATH  = os.path.join(_BASE, "intelligence", "youtube_monitor_state.json")
THEME_DB    = os.path.join(_BASE, "lina_bot", "kr_theme_finance.db")

# ── 모니터링 대상 채널 (핸들 기준) ─────────────────────────────
# ★ 2026-09-25: 토마토TV(토마토증권통) 추가(대장 — "매일경제는 네임밸류
#   있고 MTN은 중간, 토마토증권통은 상대적으로 낮지만 다양한 전문가
#   추천을 통합해볼려고"). 핸들은 영상 페이지 원본(ytInitialData)에서
#   channelId/canonicalBaseUrl 직접 확인해 검증함(TomatoTV_Official,
#   channelId=UCgJ5pT6S2NuTVP-6-AlLZew).
# ★ 2026-12-05: 토마토TV 증권통 수집 중단(대장 "갸는 믿음이 안 가" — 10일 시장 대비 -1.1%p,
#   backtest/youtube_pick_review.py). MTN·매경 투톱, 12-19 재평가.
CHANNELS = {
    "mtn":               "MTN 머니투데이방송",
    "MKeconomy_TV":      "매일경제TV",
}

# 채널당 한 번에 처리할 최대 영상 수 (전체 백필 방지).
# ★ 2026-09-15: 체크 주기 24시간→하루 3회(06/10/14시)로 단축돼서 한 번에
#   따라잡아야 할 분량이 줄었지만, 최초 실행/장기 다운타임 복구용으로
#   여유는 남겨둠.
MAX_BACKLOG_PER_CHANNEL = 20

# ── 종목 추출 AI ──────────────────────────────────────────────
# ★ 2026-11-10: 로컬 Ollama(llama3.1:8b) → Claude Haiku 5.5 (대장 결정).
#   새 PC 이전 때 Ollama가 빠져 하루 종일 추출 실패한 일 + 그래픽카드 메모리를
#   Whisper와 나눠 쓰지 않아도 됨. Haiku 5.5는 입력 100만 토큰당 $0.10이라 하루 몇 센트.
YT_LLM_MODEL = os.getenv("YT_CLAUDE_MODEL", "claude-haiku-5-5")

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/120.0.0.0 Safari/537.36",
    "Accept-Language": "ko-KR,ko;q=0.9",
}


# ============================================================
# DB
# ============================================================
def init_db():
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS youtube_picks (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            pick_date   TEXT NOT NULL,
            stock_name  TEXT NOT NULL,
            channel     TEXT DEFAULT '',
            video_id    TEXT DEFAULT '',
            video_title TEXT DEFAULT '',
            evaluation  TEXT DEFAULT '',
            created_at  TEXT DEFAULT (datetime('now','localtime')),
            UNIQUE(pick_date, video_id, stock_name)
        )
    """)
    # ★ 2026-09-15: 기존 DB에는 evaluation 컬럼이 없어서 마이그레이션 필요
    cols = [r[1] for r in conn.execute("PRAGMA table_info(youtube_picks)").fetchall()]
    if "evaluation" not in cols:
        conn.execute("ALTER TABLE youtube_picks ADD COLUMN evaluation TEXT DEFAULT ''")
    # ★ 2026-12-05: 추천한 전문가 이름(같은 사람 교차 출연 중복 세기 방지 — core/youtube_count.py)
    if "expert" not in cols:
        conn.execute("ALTER TABLE youtube_picks ADD COLUMN expert TEXT DEFAULT ''")
    acols = [r[1] for r in conn.execute("PRAGMA table_info(youtube_picks_archive)").fetchall()]
    if acols and "expert" not in acols:   # 보관표도 같은 칸 수여야 SELECT * 옮기기가 안 깨짐
        conn.execute("ALTER TABLE youtube_picks_archive ADD COLUMN expert TEXT DEFAULT ''")
    _migrate_unique_by_date(conn)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_yp_date ON youtube_picks(pick_date)")
    conn.commit()
    conn.close()


def _migrate_unique_by_date(conn) -> bool:
    """★ 12-09 아라 기타 지도 메모 2: 같은 종목은 '영상당 한 번'(UNIQUE video_id·종목)이라, 24시간 라이브(MTN·매경 영상 ID가
    11-16부터 그대로)에선 다른 날 다시 추천해도 INSERT OR IGNORE로 버려졌음 → '날짜·영상·종목'당 한 번으로 표를 다시 만듦.
    칸 순서는 그대로(보관표로 SELECT * 옮기기가 안 깨지게). 이미 바뀌었으면 아무것도 안 함."""
    sql = (conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='youtube_picks'").fetchone() or [""])[0] or ""
    if "UNIQUE(pick_date, video_id, stock_name)" in sql or "UNIQUE(video_id, stock_name)" not in sql:
        return False
    cols = [r[1] for r in conn.execute("PRAGMA table_info(youtube_picks)").fetchall()]
    defs = {"id": "id INTEGER PRIMARY KEY AUTOINCREMENT", "pick_date": "pick_date TEXT NOT NULL",
            "stock_name": "stock_name TEXT NOT NULL", "channel": "channel TEXT DEFAULT ''", "video_id": "video_id TEXT DEFAULT ''",
            "video_title": "video_title TEXT DEFAULT ''", "evaluation": "evaluation TEXT DEFAULT ''",
            "created_at": "created_at TEXT DEFAULT (datetime('now','localtime'))", "expert": "expert TEXT DEFAULT ''"}
    body = ", ".join(defs.get(c, f"{c} TEXT") for c in cols)
    cl = ", ".join(cols)
    conn.execute("BEGIN IMMEDIATE")
    try:
        conn.execute(f"CREATE TABLE youtube_picks_new ({body}, UNIQUE(pick_date, video_id, stock_name))")
        conn.execute(f"INSERT INTO youtube_picks_new ({cl}) SELECT {cl} FROM youtube_picks")
        conn.execute("DROP TABLE youtube_picks")
        conn.execute("ALTER TABLE youtube_picks_new RENAME TO youtube_picks")
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    print("🔧 [유튜브] youtube_picks 중복 기준을 '날짜·영상·종목'으로 바꿈(24시간 라이브 재추천 저장)", flush=True)
    return True


def save_pick(pick_date: str, stock_name: str, channel: str,
              video_id: str, video_title: str, evaluation: str = "", expert: str = "") -> bool:
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.execute("PRAGMA journal_mode=WAL")
    cur = conn.execute("""
        INSERT OR IGNORE INTO youtube_picks
            (pick_date, stock_name, channel, video_id, video_title, evaluation, expert)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (pick_date, stock_name, channel, video_id, video_title, evaluation, expert))
    conn.commit()
    saved = cur.rowcount > 0
    conn.close()
    return saved


EXPIRE_DAYS = 25  # ★ 2026-09-19: 대장 — "픽된 후 매수안되고 20일지나면
# 제외시키자. 안그럼 계속 쌓이기만 할거야." 순수 DB 하우스키핑(무한증식
# 방지) 목적. ★ 2026-09-25: 20→25로 상향 — sbo2 YT_MENTION_DAYS/리포트
# REPORT_MENTION_DAYS가 21일로 늘어났는데 20일에 먼저 삭제되면 21일째
# 언급을 리포트/매매판단이 보기 전에 데이터가 사라지는 모순이 있었음.
# 참조 창(21일)보다 넉넉히 긴 값을 유지할 것.


def cleanup_old_picks(days: int = EXPIRE_DAYS, db: str = None) -> int:
    """days일보다 오래된 픽을 youtube_picks에서 뺌. 반환: 뺀 행 수.
    ★ 2026-11-05 대장 — 지우지 말고 youtube_picks_archive로 옮김(횡보장 '개별 특징주' 엔진 검증용 기록 —
      9월치가 지워져 있어서 검증 못 했음). 알림·매매가 보는 youtube_picks는 예전처럼 25일치만."""
    conn = sqlite3.connect(db or DB_PATH, timeout=10)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("CREATE TABLE IF NOT EXISTS youtube_picks_archive AS SELECT * FROM youtube_picks WHERE 0")
    conn.execute("""
        INSERT INTO youtube_picks_archive SELECT * FROM youtube_picks
        WHERE pick_date < date('now', 'localtime', ? || ' days')
    """, (f"-{days}",))
    cur = conn.execute("""
        DELETE FROM youtube_picks
        WHERE pick_date < date('now', 'localtime', ? || ' days')
    """, (f"-{days}",))
    conn.commit()
    deleted = cur.rowcount
    conn.close()
    return deleted


def get_recent_picks(days: int = 1) -> list:
    conn = sqlite3.connect(DB_PATH, timeout=5)
    conn.execute("PRAGMA query_only = ON")
    rows = conn.execute("""
        SELECT pick_date, stock_name, channel, video_title, evaluation
        FROM youtube_picks
        WHERE pick_date >= date('now', 'localtime', ? || ' days')
        ORDER BY pick_date DESC
    """, (f"-{days-1}",)).fetchall()
    conn.close()
    return [{"date": r[0], "name": r[1], "channel": r[2], "title": r[3], "evaluation": r[4]} for r in rows]


def get_mention_dates(stock_name: str, days: int = 14) -> list:
    """최근 N일(오늘 포함) 동안 해당 종목이 언급된 날짜 목록(중복 포함, 발생순).
    ★ 2026-12-05: 2일 안에 같은 전문가가 다른 방송에서 같은 종목 → 한 번만(core/youtube_count.py)."""
    from youtube_count import counted
    conn = sqlite3.connect(DB_PATH, timeout=5)
    conn.execute("PRAGMA query_only = ON")
    rows = conn.execute("""
        SELECT pick_date, channel, COALESCE(expert, '') FROM youtube_picks
        WHERE stock_name = ? AND pick_date >= date('now', 'localtime', ? || ' days')
        ORDER BY pick_date
    """, (stock_name, f"-{days-1}")).fetchall()
    conn.close()
    return [r[0] for r in counted(rows)]


# ============================================================
# 상태 (채널별 마지막 처리 video_id)
# ============================================================
def _load_state() -> dict:
    if os.path.exists(STATE_PATH):
        try:
            with open(STATE_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {}


def _save_state(state: dict):
    # ★ 11-13 (제미나이 유튜브 리뷰 3번) 임시파일에 쓰고 바꿔치기 — 쓰다 죽어도 파일이 안 깨짐
    #   (깨지면 _load_state가 {}를 돌려 본 영상을 다시 처리·중복 알림)
    tmp = STATE_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)
    os.replace(tmp, STATE_PATH)


# ============================================================
# 채널 영상 목록 스크래핑
# ============================================================
def fetch_channel_videos(handle: str) -> list:
    """
    채널 /videos 탭에서 최신 영상 목록을 최신순으로 반환.
    반환: [{"video_id":..., "title":..., "time_text":...}, ...]
    """
    try:
        resp = requests.get(f"https://www.youtube.com/@{handle}/videos",
                             headers=HEADERS, timeout=15)
        m = re.search(r'var ytInitialData = (\{.*?\});</script>', resp.text, re.S)
        if not m:
            print(f"⚠️ [유튜브] {handle} ytInitialData 파싱 실패")
            return []
        data = json.loads(m.group(1))
    except Exception as e:
        print(f"⚠️ [유튜브] {handle} 채널 조회 오류: {e}")
        return []

    results = []

    def walk(node):
        if isinstance(node, dict):
            lvm = node.get("lockupViewModel")
            if isinstance(lvm, dict) and lvm.get("contentType") == "LOCKUP_CONTENT_TYPE_VIDEO":
                vid = lvm.get("contentId")
                meta = lvm.get("metadata", {}).get("lockupMetadataViewModel", {})
                title = meta.get("title", {}).get("content", "")
                rows = meta.get("metadata", {}).get("contentMetadataViewModel", {}).get("metadataRows", [])
                time_text = ""
                if rows:
                    parts = rows[0].get("metadataParts", [])
                    if len(parts) > 1:
                        time_text = parts[1].get("text", {}).get("content", "")
                if vid:
                    results.append({"video_id": vid, "title": title, "time_text": time_text})
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(data)
    return results


def parse_relative_time(text: str) -> str:
    """"N분 전"/"N시간 전"/"N일 전" 등 → YYYY-MM-DD (KST 기준, 현재 시각 근사)."""
    now = datetime.datetime.now()
    m = re.match(r"(\d+)\s*(분|시간|일|주|개월|년)\s*전", text or "")
    if not m:
        return now.strftime("%Y-%m-%d")
    n, unit = int(m.group(1)), m.group(2)
    delta = {
        "분": datetime.timedelta(minutes=n),
        "시간": datetime.timedelta(hours=n),
        "일": datetime.timedelta(days=n),
        "주": datetime.timedelta(weeks=n),
        "개월": datetime.timedelta(days=n * 30),
        "년": datetime.timedelta(days=n * 365),
    }.get(unit, datetime.timedelta(0))
    return (now - delta).strftime("%Y-%m-%d")


def get_new_videos(handle: str, state: dict) -> tuple:
    """
    신규 영상만 오래된순으로 반환 + 갱신할 last_video_id.
    반환: ([{video_id,title,time_text}, ...], new_last_video_id)
    """
    videos = fetch_channel_videos(handle)
    if not videos:
        return [], state.get(handle, {}).get("last_video_id")

    last_id = state.get(handle, {}).get("last_video_id")
    if last_id:
        idx = next((i for i, v in enumerate(videos) if v["video_id"] == last_id), None)
        if idx is not None:
            new_videos = videos[:idx]
        else:
            # 너무 오래 안 돌아서 목록에 없음 — 백로그 캡
            new_videos = videos[:MAX_BACKLOG_PER_CHANNEL]
    else:
        # 최초 실행 — 과거 전체 백필 방지, 최근 것만
        new_videos = videos[:MAX_BACKLOG_PER_CHANNEL]

    new_videos.reverse()  # 오래된 것부터 처리
    new_last_id = videos[0]["video_id"]
    return new_videos, new_last_id


# ============================================================
# 자막 추출
# ============================================================
def fetch_transcript(video_id: str, max_chars: int = 6000) -> str:
    try:
        api = YouTubeTranscriptApi()
        result = api.fetch(video_id, languages=["ko"])
        text = " ".join(s.text for s in result.snippets)
        return text[:max_chars]
    except Exception as e:
        print(f"   ⚠️ 자막 조회 실패 ({video_id}): {e}")
        return ""


# ============================================================
# AI 추출 + 실종목 검증
# ============================================================
def _get_llm_client():
    if not _anthropic or not os.getenv("ANTHROPIC_API_KEY"):
        return None
    return _anthropic.Anthropic()


def _ask(llm, prompt: str, max_tokens: int, effort: str = "low") -> str:
    """Claude 한 번 호출 → 답 텍스트("" = 거절·빈 답). 추출은 단순 작업이라 effort low.
    Haiku 5.5는 생각(thinking)이 기본으로 켜져 있어 max_tokens에 생각 몫까지 여유를 둠."""
    res = llm.messages.create(
        model=YT_LLM_MODEL,
        max_tokens=max_tokens,
        output_config={"effort": effort},
        messages=[{"role": "user", "content": prompt}],
    )
    try:
        import ai_usage
        ai_usage.record(res, "youtube_stock_monitor:유튜브 추출")
    except Exception:
        pass
    if res.stop_reason == "refusal":
        return ""
    return "".join(b.text for b in res.content if b.type == "text").strip()


def extract_stock_picks(title: str, transcript: str, llm) -> list:
    """추천 종목명만 뽑는다 (JSON 문자열 배열). 근거요약(comment)은 별도
    함수(generate_comment)로 분리 — name+comment를 한 번에 JSON 객체로
    요청하면 llama3.1:8b가 형식을 자주 못 지켜서(JSON 자체를 안 씀)
    실제 저장돼야 할 종목명까지 통째로 날아가는 걸 실측으로 확인.
    종목명만 뽑는 단순한 형태가 검증된 형태라 그대로 유지."""
    if not transcript or llm is None:
        return []

    prompt = f"""아래는 경제 유튜브 영상의 자막 텍스트입니다.
제목: {title}

자막:
{transcript}

"오늘의 추천종목", "탑픽", "일발장전" 같은 공식 추천/픽 코너에서
출연자가 명시적으로 지목한 종목명만 뽑아줘. 아주 엄격하게 판단할 것:
- 그냥 테마/섹터를 설명하다가 예시로 여러 종목을 나열한 경우(예: "이
  테마 관련 종목들은 A, B, C, D..." 식의 단순 소개)는 절대 포함하지
  마 — 이런 나열은 추천이 아니라 정보전달일 뿐임.
- "추천합니다", "탑픽입니다", "오늘의 픽" 처럼 명시적으로 추천/픽으로
  못박은 경우만 포함.
- 한 세그먼트에서 진짜 추천되는 종목은 보통 1~3개 이내임. 4개 넘게
  나온다면 그건 십중팔구 테마 나열이지 진짜 추천이 아니니 의심하고
  더 엄격히 재검토.
- 지수(코스피/코스닥), 업종/섹터 이름, 해외지수는 제외.
- 확실하지 않으면 포함하지 마.
- 결과는 다른 설명 없이 JSON 배열로만 응답. 예: ["삼성전자"]
- 추천 종목이 없으면 빈 배열 []."""

    # ★ 2026-09-16: 소형 로컬모델이 가끔 JSON을 깨뜨려서 파싱 실패 —
    #   진짜 추천을 놓치는 게 더 아까워서 실패시 1회 재시도.
    for attempt in range(2):
        try:
            text = _ask(llm, prompt, 2000)
            m = re.search(r"\[.*\]", text, re.S)
            if not m:
                continue
            names = json.loads(m.group(0))
            names = [n.strip() for n in names if isinstance(n, str) and n.strip()]
            # ★ 2026-09-16 도입, 2026-09-17 제거: "3개 초과면 테마나열로
            #   간주해 통째로 버림" 규칙이, 여러 전문가가 연달아 각자
            #   종목을 추천하는 구간(4000자 안에 여러 실명이 들어감)까지
            #   같이 날려버리는 걸 실측으로 확인(대장이 매일경제TV를 직접
            #   보면서 "9개 정도 나오는데 우리는 놓친다"고 지적, 로그에서
            #   실제 종목명(한전기술/RF-HIC/한선엔지니어링 등)이 4개
            #   추출됐다는 이유만으로 통째 폐기된 사례 확인). 이제
            #   generate_comment()의 목표가/손절가 게이트가 훨씬 강한
            #   2차 필터라 진짜 테마나열(가격 없음)은 거기서 걸러지므로
            #   이 cap은 불필요 + 유해 판정, 제거.
            return names
        except Exception as e:
            print(f"   ⚠️ AI 추출 오류(시도 {attempt+1}/2): {e}")
    return []


def generate_comment(stock_name: str, transcript: str, llm) -> str:
    """검증 통과한 종목에 한해서만 호출 — 자막에서 이 종목의 목표가/손절가가
    구체적 숫자로 언급됐는지만 찾는다. ★ 2026-09-16: 대장 요청 —
    "언급내용중 목표가/손절가만 있는 종목으로 한정하자". 일반적인
    "추천합니다" 수준 언급은 더 이상 충분하지 않고, 구체적 가격이 나온
    경우만 진짜 픽으로 취급. 호출부(process_chunk/main)에서 이 반환값이
    비어있으면 아예 저장하지 않는 게이트로 씀 — 독자적 투자판단이 아니라
    "말한 내용에 숫자가 있었는지"만 보는 거라 할루시네이션 리스크도 낮음."""
    if llm is None:
        return ""
    prompt = f"""아래 자막에서 "{stock_name}"에 대해 언급된 목표가(target
price) 또는 손절가(stop-loss price)를 찾아줘. 규칙:
- 목표가나 손절가가 구체적인 숫자(원/만원 단위)로 명확히 언급된 경우만
  "목표가:X원" 또는 "손절가:X원" 형식으로 답해(둘 다 있으면 둘 다).
- 그냥 "추천합니다", "주목할 만합니다" 같은 가격 없는 일반 발언은
  해당 안 됨.
- 목표가/손절가 둘 다 숫자로 안 나왔으면 다른 말 없이 정확히
  "가격정보없음"이라고만 답해.
- 다른 설명 없이 위 형식만 답해.

자막:
{transcript}"""
    try:
        comment = _ask(llm, prompt, 1000).strip('"').strip()
        comment = re.sub(r"\s*\n\s*", " / ", comment)   # Claude는 두 줄로 답하기도 함 → 예전처럼 한 줄
        # ★ "가격정보없음" in comment로 부정매칭했더니, 목표가만 있고
        #   손절가는 없는 경우("목표가:150,000원 / 손절가:가격정보없음")
        #   처럼 일부만 없어도 전체가 무효 처리되던 버그 발견 — 목표가/
        #   손절가 뒤에 실제 숫자가 있는지 긍정매칭으로 변경.
        if len(comment) > 100 or not re.search(r"(목표가|손절가)\s*[:：]?\s*[\d,]+", comment):
            return ""
        return comment
    except Exception as e:
        print(f"   ⚠️ 코멘트 생성 오류 ({stock_name}): {e}")
        return ""


def find_expert(stock_name: str, transcript: str, llm) -> str:
    """★ 2026-12-05(대장): 이 종목을 추천한 출연자(전문가) 이름 — 같은 사람이 여러 방송에 나와
    같은 종목을 말하면 한 번만 세려고(core/youtube_count.py). 모르면 ''."""
    if llm is None or not transcript:
        return ""
    from youtube_count import norm_expert
    prompt = f"""아래는 경제방송 자막(음성 받아쓰기라 오타 있음)입니다. "{stock_name}"을(를) 추천한 출연자(전문가·대표·위원 등)의
사람 이름만 답해. 소속·직함 빼고 이름만(예: 이권희). 진행자(앵커)는 아님. 자막에서 확실히 알 수 없으면 정확히 "모름"이라고만 답해.

자막:
{transcript}"""
    try:
        return norm_expert(_ask(llm, prompt, 1000).strip().strip('"'))
    except Exception as e:
        print(f"   ⚠️ 전문가 이름 오류 ({stock_name}): {e}")
        return ""


_ALL_STOCK_NAMES_CACHE = None


def _get_all_stock_names() -> list:
    """kr_theme_finance.db의 전체 종목명(마켓/코드 제거된 순수명) 캐시.
    프로세스 생애주기 동안 DB가 안 바뀌니 한 번만 로드."""
    global _ALL_STOCK_NAMES_CACHE
    if _ALL_STOCK_NAMES_CACHE is not None:
        return _ALL_STOCK_NAMES_CACHE
    names = []
    try:
        conn = sqlite3.connect(THEME_DB, timeout=5)
        conn.execute("PRAGMA query_only = ON")
        rows = conn.execute("SELECT DISTINCT stock_name FROM kr_theme_stocks").fetchall()
        try:      # ★ 11-12 테마에 없는 종목(씨메스로보틱스 등)도 — 전체 종목 마스터
            master = [r[0] for r in conn.execute("SELECT name FROM kr_stock_master")]
        except Exception:
            master = []
        conn.close()
        for (raw,) in rows:
            m = re.match(r"^(.*?)(KOSPI|KOSDAQ)\s", raw)
            if m:
                names.append(m.group(1))
        names += [n for n in master if n and n not in set(names)]
    except Exception as e:
        print(f"   ⚠️ 종목명 캐시 로드 오류: {e}")
    _ALL_STOCK_NAMES_CACHE = names
    return names


def _edit_distance_1(a: str, b: str) -> bool:
    """편집거리(삽입/삭제/치환) 1 이하인지 — 길이 차 2 이상이면 즉시 False."""
    if abs(len(a) - len(b)) > 1:
        return False
    if a == b:
        return True
    if len(a) == len(b):
        return sum(x != y for x, y in zip(a, b)) <= 1
    # 길이가 1 다르면 짧은 쪽을 긴 쪽에 한 글자 삽입/삭제로 맞출 수 있는지
    short, long_ = (a, b) if len(a) < len(b) else (b, a)
    for i in range(len(long_)):
        if short == long_[:i] + long_[i + 1:]:
            return True
    return False


# ★ 2026-09-17: 로컬 LLM이 국문 종목명을 영문 약칭/브랜드명으로 바꿔
# 뽑는 경우 — DB엔 "에스피지"/"케이엠더블유"로만 있는데 "SPG"/"KMW"로
# 나와서 편집거리 보정으로도 못 잡음(스크립트 자체가 다름). 실측으로
# 발견된 것부터 수동 등록, 발견되는 대로 추가.
NAME_ALIASES = {
    "SPG": "에스피지",
    "KMW": "케이엠더블유",
    "한국PIM": "한국피아이엠",   # 11-12 매경 텔레그램 코너
    "TFE": "티에프이",
    "HVM": "에이치브이엠",       # 11-23 매경 텔레그램 코너 — 편집거리로 HMM(해운)으로 잘못 바뀜
}


_AUTO_ALIAS_CACHE = None


def _auto_aliases() -> dict:
    """전체 종목 마스터로 만든 {영문 약칭: 한글 종목명} — 한 번만 만듦. 실패하면 {}."""
    global _AUTO_ALIAS_CACHE
    if _AUTO_ALIAS_CACHE is None:
        try:
            import stock_name_alias
            conn = sqlite3.connect(THEME_DB, timeout=5)
            names = [r[0] for r in conn.execute("SELECT name FROM kr_stock_master")]
            conn.close()
            _AUTO_ALIAS_CACHE = stock_name_alias.build(names)
        except Exception as e:
            print(f"   ⚠️ 자동 약칭표 생성 오류: {e}")
            _AUTO_ALIAS_CACHE = {}
    return _AUTO_ALIAS_CACHE


def validate_stock_name(name: str) -> str:
    """kr_theme_finance.db 대조 — 실제 상장종목명이면 정규화된 이름, 아니면 빈문자열.
    로컬 AI(소형모델)가 합성어 중간에 공백을 끼워넣는 경우가 잦아서
    (예: "삼성 전기" → "삼성전기") 공백 제거본으로도 한 번 더 대조한다.
    ★ 2026-09-17: "비나텍"이 매번 "비나택"으로, "포스코퓨처엠"이 "포스코
    퓨처앰"으로 — Whisper가 같은 종목명을 반복적으로 한 글자씩 다르게
    잘못 알아듣는 패턴을 실측(5회 연속 동일오류)으로 확인. 정확매칭
    실패시 편집거리 1(한 글자 치환/삽입/삭제) 이내 종목명이 있으면
    그걸로 보정 — 짧은 이름(2글자 이하)은 편집거리 1도 위험해서 제외."""
    name = re.sub(r"^\(?주\)?\s*", "", name).strip()
    if not name:
        return ""
    if name in NAME_ALIASES:
        print(f"   🔧 영문약칭 보정: {name} → {NAME_ALIASES[name]}")
        name = NAME_ALIASES[name]
    elif re.search(r"[A-Za-z]", name):   # ★ 11-23 자동 약칭표(에이치브이엠=HVM 등, stock_name_alias.py)
        auto = _auto_aliases().get(name.replace(" ", "").upper()) or _auto_aliases().get(name.replace(" ", ""))
        if auto:
            print(f"   🔧 자동약칭 보정: {name} → {auto}")
            name = auto
    candidates = [name]
    stripped = name.replace(" ", "")
    if stripped != name:
        candidates.append(stripped)

    try:
        conn = sqlite3.connect(THEME_DB, timeout=5)
        conn.execute("PRAGMA query_only = ON")
        for cand in candidates:
            row = conn.execute("""
                SELECT DISTINCT stock_name FROM kr_theme_stocks
                WHERE stock_name LIKE ? OR stock_name LIKE ?
                LIMIT 1
            """, (f"{cand}KOSPI %", f"{cand}KOSDAQ %")).fetchone()
            if row:
                conn.close()
                return cand
        conn.close()
    except Exception as e:
        print(f"   ⚠️ 종목명 검증 오류: {e}")
        return ""

    # ★ 2026-11-12: 테마 DB에 없는 종목(씨메스로보틱스)은 편집거리로 엉뚱한 종목(씨어스)으로 바뀌었음 →
    #   전체 종목 마스터(kr_stock_master)에서 정확히 같은 이름, 또는 그 이름으로 시작하는 종목이 하나뿐이면 그걸로.
    try:
        conn = sqlite3.connect(THEME_DB, timeout=5)
        conn.execute("PRAGMA query_only = ON")
        exact = conn.execute("SELECT name FROM kr_stock_master WHERE name = ? LIMIT 1", (stripped,)).fetchone()
        pref = [] if exact else [r[0] for r in conn.execute(
            "SELECT name FROM kr_stock_master WHERE replace(name,' ','') LIKE ? LIMIT 3", (stripped + "%",))]
        conn.close()
        if exact:
            return exact[0]
        if len(pref) == 1 and len(stripped) >= 2:
            print(f"   🔧 전체종목 앞부분 일치: {name} → {pref[0]}")
            return pref[0]
    except Exception as e:
        print(f"   ⚠️ 종목 마스터 대조 오류: {e}")

    # ★ 11-23: 영문 약칭(HVM)은 한 글자 차이로 전혀 다른 종목(HMM)이 돼서 편집거리 보정 안 함 — 약칭은 NAME_ALIASES로
    if len(stripped) > 2 and not re.fullmatch(r"[A-Za-z0-9&\-]+", stripped):
        for real_name in _get_all_stock_names():
            if _edit_distance_1(stripped, real_name):
                print(f"   🔧 오인식 보정: {name} → {real_name}")
                return real_name
    return ""


# ============================================================
# 메인
# ============================================================
def main():
    init_db()
    state = _load_state()
    llm = _get_llm_client()
    if llm is None:
        print("⚠️ [유튜브] anthropic 패키지·ANTHROPIC_API_KEY 없음 — AI 호출 불가, 종료")
        return

    total_saved = []

    for handle, channel_label in CHANNELS.items():
        print(f"\n📺 [유튜브] {channel_label}(@{handle}) 확인 중...")
        new_videos, new_last_id = get_new_videos(handle, state)

        if not new_videos:
            print(f"   신규 영상 없음")
            continue

        print(f"   신규 영상 {len(new_videos)}건 처리")
        for v in new_videos:
            vid, title = v["video_id"], v["title"]
            pick_date = parse_relative_time(v["time_text"])
            transcript = fetch_transcript(vid)
            if not transcript:
                state.setdefault(handle, {})["last_video_id"] = vid
                _save_state(state)
                continue

            picks = extract_stock_picks(title, transcript, llm)
            for raw_name in picks:
                valid_name = validate_stock_name(raw_name)
                if not valid_name:
                    print(f"   ⏭️ 검증 실패(할루시네이션 추정): {raw_name}")
                    continue
                # ★ 2026-09-16: 목표가/손절가 없으면 저장 스킵(generate_comment
                #   변경사항 참고 — youtube_live_monitor.py와 동일 게이트)
                comment = generate_comment(valid_name, transcript, llm)
                if not comment:
                    print(f"   ⏭️ 목표가/손절가 없음 — 저장 스킵: {valid_name}")
                    continue
                expert = find_expert(valid_name, transcript, llm)
                if save_pick(pick_date, valid_name, channel_label, vid, title, comment, expert):
                    total_saved.append((pick_date, valid_name, channel_label))
                    print(f"   💾 {pick_date} | {valid_name} ({channel_label}) — {comment}")

            # 영상 단위로 상태 저장 — 중간에 죽어도 재처리 안 되게
            state.setdefault(handle, {})["last_video_id"] = vid
            _save_state(state)

        state.setdefault(handle, {})["last_video_id"] = new_last_id
        _save_state(state)

    report_count = notify_report(total_saved)
    print(f"\n✅ [유튜브] 완료 — 신규 저장 {len(total_saved)}건, 리포팅 {report_count}건")


# ★ 2026-09-25: 14→21일로 확대(대장 — "둘을 통일시켜야 하지 않을까?").
#   lina_bot/sbo2.py의 YT_MENTION_DAYS(트레이딩 후보선정용, 09-22에
#   21일로 확대됨)와 이 리포트(관찰용)가 서로 다른 창을 쓰고 있어
#   혼란스러웠음 — 두 모듈이 물리적으로 분리돼 있어 상수 자체를
#   공유하진 못하지만, 값은 21로 맞춤. 앞으로 sbo2의 YT_MENTION_DAYS를
#   바꾸면 여기 REPORT_MENTION_DAYS도 같이 바꿀 것.
REPORT_MENTION_DAYS = 21
# ★ 12-16 대장 "산야로 오는 유튜브 2회 이상은 3회로 — 어느 정도 안정되니 많아지네" (06시 일일 39→21건)
REPORT_MIN_COUNT = 3
STAR_COUNT = 5        # 최소가 3회가 되면서 '3회+ 강조'는 전부 붙어 의미 없음 → 강조는 5회+


def build_2plus_report_lines(names) -> list:
    """REPORT_MENTION_DAYS 기준 2번 이상 언급된 종목만 "종목명(최초일자,
    N회)" 형태로 포맷, 언급횟수 내림차순 정렬 — 실시간 알림(notify_report)
    과 일일리포트(youtube_daily_digest)가 공유하는 임계치/포맷 로직.
    ★ 2026-09-25: 시각적으로 파악하기 쉽게(대장 요청) 언급 많은 순으로
    정렬 + 3회 이상은 🔥로 구분."""
    scored = []
    for name in sorted(set(names)):
        dates = get_mention_dates(name, days=REPORT_MENTION_DAYS)
        if len(dates) >= REPORT_MIN_COUNT:
            first_date = dates[0][5:].replace("-", "/")  # 09/15
            scored.append((len(dates), name, first_date))
    scored.sort(key=lambda x: (-x[0], x[1]))

    report_lines = []
    for count, name, first_date in scored:
        mark = "🔥" if count >= STAR_COUNT else "▫️"
        report_lines.append(f"{mark} {name} ({first_date}~, {count}회)")
    return report_lines


# ============================================================
# ★ 2026-09-25 신설 — 수동매매 참고용(실시간 notify_report) 전용 필터
# ============================================================
# 대장: "수동매매 참고용만 범위를 좁혀서 10일이내 2회언급과 언급1회차
# 대비 20%이상 상승종목은 제외하는 걸로 방향을 설정하자. 그리고
# 1.텔레그램/뉴스/컨센서스에 있는종목, 2.3회 이상 언급 -> 리포팅시
# 별표표시등 강조표시하면 어떨까? 즉 단타용2가 되는거지."
# build_2plus_report_lines()(06시 일일리포트, 21일 유지)와는 완전히
# 분리된 별도 기준 — 일일리포트는 관찰용으로 넓게, 이건 실제 수동매매
# 참고용으로 더 좁고 신선한 신호만.
MANUAL_REF_DAYS         = 10
MANUAL_REF_MIN_COUNT    = 3      # ★ 12-16 대장 2→3회 (실시간 산야 알림)
MANUAL_REF_MAX_RISE_PCT = 0.20

_MBN_NEWS_CACHE    = {"ts": 0.0, "names": set()}
MBN_NEWS_CACHE_SEC = 1800  # 30분 — 이 리포트는 채널당 시간 1회 정도
                           # 호출되지만 매번 로그인크롤링하면 mbngold.com
                           # 에 부담이라 캐시 추가(sbo2는 하루 1회라 캐시 없었음).


def _get_mbn_news_names_cached() -> set:
    """MBN골드 뉴스(service_id=10001) 종목명 매칭. lina_bot/sbo2.py의
    _get_mbn_news_names() 포팅(무거운 lina_bot.py 전체 import를 피하는
    기존 컨벤션과 동일 이유) + 30분 캐시."""
    now = time.time()
    if now - _MBN_NEWS_CACHE["ts"] < MBN_NEWS_CACHE_SEC:
        return _MBN_NEWS_CACHE["names"]

    names = set()
    try:
        from bs4 import BeautifulSoup as _BS

        base_url = "https://www.mbngold.com"
        headers  = {"User-Agent": "Mozilla/5.0", "Referer": f"{base_url}/mg/mypage/login.php"}
        sess = requests.Session()
        sess.post(f"{base_url}/mg/mypage/login_action.php", headers=headers, data={
            "mode": "login", "rURL": f"{base_url}/mg/news/",
            "mID": os.getenv("MBNGOLD_ID", ""), "mPWD": os.getenv("MBNGOLD_PW", ""),
        }, timeout=10)

        list_url = f"{base_url}/mg/news/index.php?news_service_id=10001"
        res  = sess.get(list_url, headers=headers, timeout=10)
        soup = _BS(res.content.decode("utf-8", errors="ignore"), "html.parser")

        titles = []
        for a in soup.find_all("a", href=True):
            if "view.php" in a["href"] and "news_no=MM" in a["href"]:
                t = a.get_text(strip=True)
                if t:
                    titles.append(t)
            if len(titles) >= 15:
                break

        if titles:
            conn = sqlite3.connect(THEME_DB, timeout=5)
            stock_names = set()
            for (sname,) in conn.execute("SELECT DISTINCT stock_name FROM kr_stock_daily_data"):
                pure = re.sub(r"\s*(KOSPI|KOSDAQ)\s*\d{6}$", "", sname).strip()
                if len(pure) >= 2:
                    stock_names.add(pure)
            conn.close()

            combined = " ".join(titles)
            for name in stock_names:
                if name in combined:
                    names.add(name)
    except Exception as e:
        print(f"⚠️ [유튜브리포트] MBN뉴스 조회 오류: {e}")

    _MBN_NEWS_CACHE["ts"]    = now
    _MBN_NEWS_CACHE["names"] = names
    return names


def _rose_too_much(name: str, first_date: str, max_rise_pct: float) -> bool:
    """최초 언급일 종가 대비 현재(최신 일봉) 종가가 max_rise_pct 이상
    올랐으면 True — sbo2._get_youtube_watchlist_names()와 동일 로직."""
    try:
        conn = sqlite3.connect(THEME_DB, timeout=5)
        base_row = conn.execute(
            "SELECT close_price FROM kr_stock_daily_data WHERE stock_name=? AND date=?",
            (name, first_date)).fetchone()
        latest_row = conn.execute(
            "SELECT close_price FROM kr_stock_daily_data WHERE stock_name=? ORDER BY date DESC LIMIT 1",
            (name,)).fetchone()
        conn.close()
        if not base_row or not base_row[0] or not latest_row or not latest_row[0]:
            return False  # 가격 데이터 없으면 보수적으로 포함(제외하지 않음)
        base_price, latest_price = base_row[0], latest_row[0]
        return latest_price >= base_price * (1 + max_rise_pct)
    except Exception as e:
        print(f"⚠️ [유튜브리포트] 상승폭 조회 오류 {name}: {e}")
        return False


def build_manual_ref_report_lines(names) -> list:
    """수동매매 참고용(실시간 알림) 전용 리포트 — MANUAL_REF_DAYS(10일)
    내 MANUAL_REF_MIN_COUNT(2)회+ 언급 & 최초언급일 대비
    MANUAL_REF_MAX_RISE_PCT(20%) 미만 상승만 대상. 촉매/MBN뉴스
    중 하나라도 겹치거나 3회+ 언급이면 ⭐ 강조(한경컨센서스는 종목별
    API 호출이 추가로 필요해 이번엔 제외 — 필요하면 나중에 추가)."""
    try:
        from swing_master import _get_catalyst_stocks
        catalyst_names = _get_catalyst_stocks()
    except Exception as e:
        print(f"⚠️ [유튜브리포트] 촉매 조회 오류: {e}")
        catalyst_names = set()
    news_names = _get_mbn_news_names_cached()

    scored = []
    for name in sorted(set(names)):
        dates = get_mention_dates(name, days=MANUAL_REF_DAYS)
        if len(dates) < MANUAL_REF_MIN_COUNT:
            continue
        first_date = dates[0]
        if _rose_too_much(name, first_date, MANUAL_REF_MAX_RISE_PCT):
            continue
        reasons = []
        if name in catalyst_names:
            reasons.append("촉매")
        if name in news_names:
            reasons.append("뉴스")
        is_star = bool(reasons) or len(dates) >= STAR_COUNT
        scored.append((is_star, len(dates), name, first_date[5:].replace("-", "/"), reasons))
    scored.sort(key=lambda x: (not x[0], -x[1], x[2]))  # 별표 먼저, 그다음 횟수 내림차순

    report_lines = []
    for is_star, count, name, fdate, reasons in scored:
        mark  = "⭐" if is_star else "▫️"
        extra = f" [{'/'.join(reasons)}]" if reasons else ""
        report_lines.append(f"{mark} {name} ({fdate}~, {count}회){extra}")
    return report_lines


def notify_report(total_saved: list) -> int:
    """★ 2026-09-15: 개별 신규 저장 건 나열 대신, N일 기준(그 이전 언급은
    카운트에서 자동 제외) 2번 이상 언급된 종목만 "종목명(최초일자, N회)"
    형태로 간단히 리포팅 (대장 요청 — 날짜 나열은 헷갈려서 최초언급일+
    횟수로 축약). VOD 스캔(youtube_stock_monitor)과 라이브 모니터
    (youtube_live_monitor)가 이 함수를 공유해서 알림 포맷을 통일한다.
    ★ 2026-09-25: 이게 실제 "수동매매 참고용" 채널이라는 게 확인돼서
    (대장 — "수동매매 참고용만 범위를 좁혀서..") 06시 일일리포트용
    build_2plus_report_lines()(21일, 관찰용)와 분리, 전용
    build_manual_ref_report_lines()(10일/2회+/20%상승제외/⭐강조)로 교체.
    total_saved: [(pick_date, stock_name, channel_label), ...]
    반환: 리포팅된 종목 수."""
    report_lines = build_manual_ref_report_lines(n for _, n, _ in total_saved)

    if report_lines:
        try:
            from notifier import Notifier
            Notifier(name="유튜브스카우트", route="scan").send(
                f"[유튜브] {MANUAL_REF_DAYS}일내 {MANUAL_REF_MIN_COUNT}회+ 언급 종목 "
                f"({len(report_lines)}건, ⭐=교차확인/5회+)\n"
                + "\n".join(report_lines)
            )
        except Exception as e:
            print(f"⚠️ 알림 전송 오류: {e}")

    return len(report_lines)


if __name__ == "__main__":
    main()
