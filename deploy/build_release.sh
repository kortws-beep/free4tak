#!/bin/bash
# ============================================================
# deploy/build_release.sh — 영암9 배포판(비밀키 0%) 빌드 스크립트 (2026-12-31)
# ============================================================
# 목적:
#   운영 시스템(--from-live) 또는 전체 백업본(--from-backup)에서
#   .env · 토큰 · 세션 · 개인 DB · 실전 상태파일을 100% 도려낸
#   깨끗한 배포판(yeongam9_release_<버전>_<날짜>.tar.gz)을 만듭니다.
#   → 듀얼(예비) 서버 구축, 클린 재설치, 타 서버 이관에 안전하게 사용!
#
# 사용법:
#   1) 현재 운영 시스템에서 코드 배포판 만들기:
#        deploy/build_release.sh --from-live --include-vbt
#   2) 시장 공용 DB 씨앗(종목·일봉·날씨·수급)까지 포함한 배포판:
#        deploy/build_release.sh --from-live --include-vbt --with-market-data
#   3) 기존 전체 백업본에서 배포판 뽑아내기 (오프라인/장애 후에도 가능):
#        deploy/build_release.sh --from-backup /경로/yeongam9_full_XXXX.tar.gz \
#          [--data-backup /경로/yeongam9_data_XXXX.tar.gz] --include-vbt
#
# 옵션:
#   --from-live              운영 폴더에서 빌드 (기본)
#   --from-backup <tar.gz>   전체 백업 아카이브에서 빌드
#   --data-backup <tar.gz>   자료 백업 아카이브 (VBT 코드 추출용, --from-backup 과 함께)
#   --stock-bot <dir>        운영 stock_bot 경로 (기본: $HOME/k-bot/stock_bot)
#   --vbt-dir <dir>          운영 virtual_bt 경로 (기본: $HOME/virtual_bt)
#   --out-dir <dir>          결과 저장 폴더 (기본: $HOME/releases)
#   --version <ver>          버전 태그 (기본: git short hash 또는 manual)
#   --include-vbt            VBT 연구소(virtual_bt) 코드·설정도 포함
#   --with-market-data       계좌·개인정보 제외 '시장 공용 DB'만 sqlite backup API로 포함
# ============================================================
set -euo pipefail

SOURCE_MODE="live"
BACKUP_ARCHIVE=""
DATA_BACKUP=""
STOCK_BOT_DIR="$HOME/k-bot/stock_bot"
VBT_DIR="$HOME/virtual_bt"
OUT_DIR="$HOME/releases"
VERSION=""
INCLUDE_VBT=0
WITH_MARKET_DATA=0

usage() {
  sed -n '2,29p' "$0" | sed 's/^# \{0,1\}//'
}

while [ $# -gt 0 ]; do
  case "$1" in
    --from-live)         SOURCE_MODE="live"; shift ;;
    --from-backup)       SOURCE_MODE="backup"; BACKUP_ARCHIVE="${2:?--from-backup 값 필요}"; shift 2 ;;
    --data-backup)       DATA_BACKUP="${2:?--data-backup 값 필요}"; shift 2 ;;
    --stock-bot)         STOCK_BOT_DIR="${2:?--stock-bot 값 필요}"; shift 2 ;;
    --vbt-dir)           VBT_DIR="${2:?--vbt-dir 값 필요}"; shift 2 ;;
    --out-dir)           OUT_DIR="${2:?--out-dir 값 필요}"; shift 2 ;;
    --version)           VERSION="${2:?--version 값 필요}"; shift 2 ;;
    --include-vbt)       INCLUDE_VBT=1; shift ;;
    --with-market-data)  WITH_MARKET_DATA=1; shift ;;
    -h|--help)           usage; exit 0 ;;
    *)                   echo "❌ 알 수 없는 옵션: $1"; usage; exit 1 ;;
  esac
done

WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

SRC_BOT=""
SRC_VBT=""
GIT_COMMIT="unknown"
GIT_BRANCH="unknown"

if [ "$SOURCE_MODE" = "backup" ]; then
  [ -f "$BACKUP_ARCHIVE" ] || { echo "❌ 백업 파일 없음: $BACKUP_ARCHIVE"; exit 1; }
  echo "📂 백업본에서 소스 추출 중: $BACKUP_ARCHIVE"
  mkdir -p "$WORK/unpacked_full"
  tar -xzf "$BACKUP_ARCHIVE" -C "$WORK/unpacked_full"
  SRC_BOT="$WORK/unpacked_full/k-bot/stock_bot"
  [ -d "$SRC_BOT" ] || { echo "❌ 백업본 안에 k-bot/stock_bot 이 없습니다"; exit 1; }
  if [ "$INCLUDE_VBT" = "1" ] && [ -n "$DATA_BACKUP" ]; then
    [ -f "$DATA_BACKUP" ] || { echo "❌ 자료 백업 파일 없음: $DATA_BACKUP"; exit 1; }
    mkdir -p "$WORK/unpacked_data"
    tar -xzf "$DATA_BACKUP" -C "$WORK/unpacked_data"
    SRC_VBT="$WORK/unpacked_data/virtual_bt"
  fi
else
  SRC_BOT="$STOCK_BOT_DIR"
  [ -d "$SRC_BOT" ] || { echo "❌ stock_bot 폴더 없음: $SRC_BOT"; exit 1; }
  if [ "$INCLUDE_VBT" = "1" ] && [ -d "$VBT_DIR" ]; then
    SRC_VBT="$VBT_DIR"
  fi
fi

if [ -d "$SRC_BOT/.git" ] || [ -f "$SRC_BOT/.git" ]; then
  GIT_COMMIT="$(git -C "$SRC_BOT" rev-parse --short HEAD 2>/dev/null || echo 'unknown')"
  GIT_BRANCH="$(git -C "$SRC_BOT" rev-parse --abbrev-ref HEAD 2>/dev/null || echo 'unknown')"
fi
[ -z "$VERSION" ] && VERSION="${GIT_COMMIT}"
STAMP="$(date +%Y-%m-%d_%H%M)"
REL_NAME="yeongam9_release_${VERSION}_${STAMP}"
STAGE="$WORK/$REL_NAME"
mkdir -p "$STAGE/stock_bot" "$OUT_DIR"

echo "🏗️  배포판 빌드 시작: $REL_NAME (소스: $SOURCE_MODE)"

# ── 1) stock_bot 코드·설정만 안전 복사 (민감파일 철저 제외) ──
# rsync가 없을 환경도 고려해 python으로 정밀 필터 복사 (이식성 + 일관성)
python3 - "$SRC_BOT" "$STAGE/stock_bot" <<'PY'
import fnmatch, os, shutil, sys

src_root, dst_root = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])

EXCLUDE_DIRS = {
    ".git", ".claude", "venv", ".venv", "myenv", "__pycache__", ".pytest_cache",
    "logs", "backups", "last_restore_system", "mawari_data_backup", "node_modules",
    "tmp", "worktrees",
}

# 파일명/경로 블랙리스트 (비밀키·토큰·세션·개인정보·실전상태·DB 전부 제외)
EXCLUDE_FILE_GLOBS = [
    ".env", ".env.*", "*.env",
    "*.session", "*.session-*", "*.dat", "*.pem", "*.key", "*.p12", "*.pfx",
    "*token*.json", "*token*.txt", "*token*.dat", "*secret*", "*credential*",
    "*_state.json", "*_state.json.lock", "*.lock",
    "guest_ips.txt", "kiki_history.json", "latest_ai_summary.txt",
    "*.db", "*.db-wal", "*.db-shm", "*.db-journal", "*.sqlite", "*.sqlite3",
    "*.log", "*.pyc", "*.pyo", "*.tar.gz", "*.tgz", "*.zip", "*.bak",
    ".~lock.*", "*.odt", "*.xlsx", "*.csv",
    "*.mp3", "*.wav", "*.mp4", "*.mkv", "*.png", "*.jpg", "*.jpeg",
]

# 예외: 코드/문서/템플릿으로 꼭 포함할 파일
ALLOW_EXACT = {
    "deploy/env.example",
    "requirements.txt",
}

copied = 0
for cur, dirs, files in os.walk(src_root):
    rel_dir = os.path.relpath(cur, src_root)
    if rel_dir == ".":
        rel_dir = ""
    # 제외 디렉터리 가지치기
    dirs[:] = [d for d in dirs if d not in EXCLUDE_DIRS and not d.startswith(".before_restore")]
    for fname in files:
        rel_path = os.path.join(rel_dir, fname) if rel_dir else fname
        rel_norm = rel_path.replace(os.sep, "/")
        if rel_norm in ALLOW_EXACT:
            pass
        else:
            low = fname.lower()
            if any(fnmatch.fnmatch(low, pat.lower()) for pat in EXCLUDE_FILE_GLOBS):
                continue
            # 경로에 숨김 백업/비밀 폴더명이 있으면 차단
            if any(part.startswith(".env") for part in rel_norm.split("/")):
                continue
        src_f = os.path.join(cur, fname)
        if os.path.islink(src_f):
            continue
        dst_f = os.path.join(dst_root, rel_path)
        os.makedirs(os.path.dirname(dst_f), exist_ok=True)
        shutil.copy2(src_f, dst_f)
        copied += 1

print(f"  ✅ stock_bot 클린 파일 {copied}개 복사")
PY

# ── 2) 선택: VBT 연구소 코드 포함 ──────────────────────────
if [ "$INCLUDE_VBT" = "1" ] && [ -n "$SRC_VBT" ] && [ -d "$SRC_VBT" ]; then
  mkdir -p "$STAGE/virtual_bt"
  python3 - "$SRC_VBT" "$STAGE/virtual_bt" <<'PY'
import fnmatch, os, shutil, sys

src_root, dst_root = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
EXCLUDE_DIRS = {".git", "venv", ".venv", "__pycache__", ".pytest_cache", "data", "logs", "reports"}
EXCLUDE_GLOBS = [".env", ".env.*", "*.db", "*.db-wal", "*.db-shm", "*.pyc", "*.log", "*token*", "*secret*", "*credential*"]

copied = 0
for cur, dirs, files in os.walk(src_root):
    rel_dir = os.path.relpath(cur, src_root)
    if rel_dir == ".":
        rel_dir = ""
    dirs[:] = [d for d in dirs if d not in EXCLUDE_DIRS]
    for fname in files:
        low = fname.lower()
        if any(fnmatch.fnmatch(low, pat) for pat in EXCLUDE_GLOBS):
            continue
        src_f = os.path.join(cur, fname)
        if os.path.islink(src_f):
            continue
        rel_path = os.path.join(rel_dir, fname) if rel_dir else fname
        dst_f = os.path.join(dst_root, rel_path)
        os.makedirs(os.path.dirname(dst_f), exist_ok=True)
        shutil.copy2(src_f, dst_f)
        copied += 1
print(f"  ✅ virtual_bt 클린 파일 {copied}개 복사")
PY
fi

# ── 3) 선택: 순수 '시장 공용 DB' 씨앗만 포함 (계좌·개인 DB 절대 제외!) ──
MARKET_DB_COUNT=0
if [ "$WITH_MARKET_DATA" = "1" ]; then
  mkdir -p "$STAGE/market_seed"
  MARKET_DB_COUNT="$(python3 - "$SRC_BOT" "$SRC_VBT" "$STAGE/market_seed" <<'PY'
import os, sqlite3, sys

src_bot, src_vbt, out = sys.argv[1], sys.argv[2], sys.argv[3]
# 오직 순수 시장/시세/테마/날씨 DB만 화이트리스트 (계좌·거래·매매일지·개인생활 DB 절대 금지!)
WHITELIST = [
    (src_bot, "stock_bot", "kr_theme_finance.db"),
    (src_bot, "stock_bot", "intelligence/money_weather.db"),
    (src_bot, "stock_bot", "intelligence/kiwoom_flow.db"),
    (src_bot, "stock_bot", "intelligence/sector_monitor.db"),
    (src_bot, "stock_bot", "intelligence/theme_ledger.db"),
]
if src_vbt and os.path.isdir(src_vbt):
    WHITELIST.append((src_vbt, "virtual_bt", "data/vbt_clean.db"))

n = 0
for base, prefix, rel in WHITELIST:
    src = os.path.join(base, rel)
    if not os.path.isfile(src) or os.path.getsize(src) == 0:
        continue
    dst = os.path.join(out, prefix, rel)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    s = sqlite3.connect(f"file:{src}?mode=ro", uri=True, timeout=60)
    t = sqlite3.connect(dst)
    s.backup(t)
    t.close(); s.close()
    n += 1
print(n)
PY
)"
  echo "  ✅ 시장 공용 DB 씨앗 ${MARKET_DB_COUNT}개 스냅샷 (계좌·개인 DB 0개)"
fi

# ── 4) 배포판 원클릭 설치 스크립트(INSTALL_RELEASE.sh) 동봉 ──
cat > "$STAGE/INSTALL_RELEASE.sh" <<'EOF'
#!/bin/bash
# ============================================================
# INSTALL_RELEASE.sh — 영암9 배포판 설치기 (기본: 안전한 STANDBY 모드)
# ============================================================
# 사용법:
#   bash INSTALL_RELEASE.sh [--mode standby|active] [--target-home <dir>] [--skip-apt] [--skip-venv]
# ============================================================
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
MODE="standby"
TARGET_HOME="$HOME"
SKIP_APT=0
SKIP_VENV=0

while [ $# -gt 0 ]; do
  case "$1" in
    --mode)        MODE="${2:?--mode 값 필요}"; shift 2 ;;
    --target-home) TARGET_HOME="${2:?--target-home 값 필요}"; shift 2 ;;
    --skip-apt)    SKIP_APT=1; shift ;;
    --skip-venv)   SKIP_VENV=1; shift ;;
    *)             echo "❌ 알 수 없는 옵션: $1"; exit 1 ;;
  esac
done

KBOT="$TARGET_HOME/k-bot"
BOT="$KBOT/stock_bot"
mkdir -p "$KBOT"

if [ -d "$BOT" ]; then
  mv "$BOT" "${BOT}.before_release_$(date +%s)"
  echo "📁 기존 stock_bot 을 옆으로 치워둠"
fi
cp -a "$HERE/stock_bot" "$BOT"
mkdir -p "$BOT/logs"

if [ -d "$HERE/virtual_bt" ]; then
  VBT="$TARGET_HOME/virtual_bt"
  [ -d "$VBT" ] && mv "$VBT" "${VBT}.before_release_$(date +%s)"
  cp -a "$HERE/virtual_bt" "$VBT"
  mkdir -p "$VBT/data" "$VBT/logs" "$VBT/reports"
fi

if [ -d "$HERE/market_seed/stock_bot" ]; then
  cp -rn "$HERE/market_seed/stock_bot/." "$BOT/"
fi
if [ -d "$HERE/market_seed/virtual_bt" ] && [ -d "$TARGET_HOME/virtual_bt" ]; then
  cp -rn "$HERE/market_seed/virtual_bt/." "$TARGET_HOME/virtual_bt/"
fi

# .env 템플릿 안내 (기존 .env가 없을 때만)
if [ ! -f "$BOT/.env" ] && [ -f "$BOT/deploy/env.example" ]; then
  echo "📝 비밀키 설정이 필요합니다:"
  echo "   cp $BOT/deploy/env.example $BOT/.env && chmod 600 $BOT/.env && nano $BOT/.env"
fi

ARGS=(--mode "$MODE" --home "$TARGET_HOME")
[ "$SKIP_APT" = "1" ] && ARGS+=(--skip-apt)
[ "$SKIP_VENV" = "1" ] && ARGS+=(--skip-venv)

echo "🚀 restore.sh 환경 구성 실행 (${MODE^^})..."
bash "$BOT/deploy/restore.sh" "${ARGS[@]}"
EOF
chmod +x "$STAGE/INSTALL_RELEASE.sh"

# ── 5) RELEASE_MANIFEST.json 생성 ──────────────────────────
python3 - "$STAGE" "$REL_NAME" "$VERSION" "$SOURCE_MODE" "$GIT_COMMIT" "$GIT_BRANCH" "$INCLUDE_VBT" "$WITH_MARKET_DATA" "$MARKET_DB_COUNT" <<'PY'
import datetime, json, os, sys

stage, rel_name, ver, src_mode, commit, branch, inc_vbt, with_mkt, mkt_cnt = sys.argv[1:]
file_count = sum(len(files) for _, _, files in os.walk(stage))
manifest = {
    "release_name": rel_name,
    "version": ver,
    "built_at_kst": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S KST"),
    "source_mode": src_mode,
    "git_commit": commit,
    "git_branch": branch,
    "include_vbt": inc_vbt == "1",
    "with_market_data": with_mkt == "1",
    "market_seed_dbs": int(mkt_cnt),
    "file_count": file_count,
    "secrets_included": False,
    "install_hint": f"tar -xzf {rel_name}.tar.gz && bash {rel_name}/INSTALL_RELEASE.sh --mode standby",
}
with open(os.path.join(stage, "RELEASE_MANIFEST.json"), "w", encoding="utf-8") as f:
    json.dump(manifest, f, ensure_ascii=False, indent=2)
PY

# ── 6) 🔒 민감정보 누출 검증 게이트 (Leak Guard) ───────────
echo "🔍 민감정보 누출 검증 게이트 실행 중..."
python3 - "$STAGE" <<'PY'
import os, re, sys

stage = os.path.abspath(sys.argv[1])
violations = []

FORBIDDEN_BASENAMES = {
    ".env", "guest_ips.txt", "kiki_history.json", "latest_ai_summary.txt",
    "daejang_life.db", "manual_daily.db", "master_trades.db",
    "sbot_trade_history.db", "daybot_trade_history.db", "cbot_trade_history.db",
}
FORBIDDEN_SUFFIXES = (".session", ".dat", ".pem", ".key", "_state.json", "_state.json.lock")

SECRET_PATTERNS = [
    ("Anthropic API Key", re.compile(r"sk-ant-api[0-9A-Za-z\-_]{20,}")),
    ("GitHub Token",      re.compile(r"\b(?:ghp|gho|ghu|ghs)_[0-9A-Za-z]{30,}\b")),
    ("GitHub PAT",        re.compile(r"\bgithub_pat_[0-9A-Za-z_]{30,}\b")),
    ("Google API Key",    re.compile(r"\bAIzaSy[0-9A-Za-z\-_]{30,}\b")),
    ("Private Key PEM",   re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
    ("AWS Access Key",    re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
]

TEXT_EXTS = {".py", ".sh", ".md", ".txt", ".json", ".yaml", ".yml", ".ini", ".cfg", ".service", ".timer", ".example", ".html", ".js", ".css"}

for cur, _dirs, files in os.walk(stage):
    for fname in files:
        full = os.path.join(cur, fname)
        rel = os.path.relpath(full, stage).replace(os.sep, "/")
        low = fname.lower()
        if low in FORBIDDEN_BASENAMES or low.startswith(".env.") or any(low.endswith(s) for s in FORBIDDEN_SUFFIXES):
            violations.append(f"금지 파일 포함: {rel}")
            continue
        # market_seed/ 밖의 .db 차단
        if low.endswith(".db") and not rel.startswith("market_seed/"):
            violations.append(f"비허용 DB 포함: {rel}")
            continue
        ext = os.path.splitext(low)[1]
        if ext in TEXT_EXTS or fname == "INSTALL_RELEASE.sh":
            try:
                with open(full, "r", encoding="utf-8", errors="ignore") as f:
                    text = f.read(512 * 1024)
                for label, pat in SECRET_PATTERNS:
                    if pat.search(text):
                        violations.append(f"{label} 패턴 감지: {rel}")
            except OSError:
                pass

if violations:
    print("❌ 민감정보 누출 검증 실패! 배포판 빌드를 중단합니다:")
    for v in violations[:20]:
        print("  -", v)
    sys.exit(1)
print("  ✅ 민감정보·개인 DB·실전 상태 누출 0건 통과!")
PY

# ── 7) 패키징 + SHA256 ────────────────────────────────────
OUT_TAR="$OUT_DIR/$REL_NAME.tar.gz"
tar -czf "$OUT_TAR" -C "$WORK" "$REL_NAME"
(cd "$OUT_DIR" && sha256sum "$REL_NAME.tar.gz" > "$REL_NAME.tar.gz.sha256")
chmod 644 "$OUT_TAR" "$OUT_TAR.sha256"

SIZE="$(du -sh "$OUT_TAR" | cut -f1)"
echo
echo "🎉 배포판 빌드 완료!"
echo "   📦 파일: $OUT_TAR ($SIZE)"
echo "   🔐 체크섬: $OUT_TAR.sha256"
echo "   🚀 새 서버/예비 서버 설치:"
echo "      tar -xzf $REL_NAME.tar.gz && bash $REL_NAME/INSTALL_RELEASE.sh --mode standby"
