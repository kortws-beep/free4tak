#!/bin/bash
# ============================================================
# deploy/restore.sh — 새 서버에 영암9 재해 복구 / 예비 서버 구축 (2026-12-31 최신화)
# ============================================================
# 사용법:
#   1) 기본 복구(주 서버 재구축):
#        bash restore.sh /경로/yeongam9_full_XXXX.tar.gz
#   2) VBT·M.2 분봉 자료 백업까지 한 번에 복구:
#        bash restore.sh /경로/yeongam9_full_XXXX.tar.gz \
#          --data-archive /경로/yeongam9_data_XXXX.tar.gz
#   3) 듀얼 운영용 예비(STANDBY) 서버로 안전 복구 (매매 봇·워치독·크론 잠금):
#        bash restore.sh /경로/yeongam9_full_XXXX.tar.gz \
#          --data-archive /경로/yeongam9_data_XXXX.tar.gz \
#          --mode standby --primary 100.81.218.118
#   4) 이미 ~/k-bot 이 복원돼 있는 상태에서 환경만 세팅:
#        ~/k-bot/stock_bot/deploy/restore.sh
#
# 옵션:
#   --archive <tar.gz>       전체 백업본 (위치 인자로 줘도 동일)
#   --data-archive <tar.gz>  자료 백업본 (yeongam9_data_*.tar.gz — VBT + M.2 분봉)
#   --mode active|standby    서버 역할 (기본: active)
#   --primary <ip/host>      standby 모드일 때 주 서버 Tailscale 주소 기록
#   --home <dir>             복구 대상 홈 폴더 (기본: $HOME)
#   --m2-dir <dir>           M.2 분봉 자료 복구 경로 (기본: /mnt/old/data)
#   --extract-only           백업 파일·DB·자료 복원만 수행 (apt/venv/systemd/cron 생략)
#   --skip-apt               apt 설치 건너뜀
#   --skip-venv              venv 재생성 건너뜀
#   --with-mawari            마와리 노드 도커 실행 (기본: active에서만 선택 안내, standby 금지)
#   --yes                    비대화형 확인 (crontab 덮어쓰기 등)
#   --dry-run                실제 변경 없이 실행 계획만 출력
#
# ★ 2026-12-31 수정·추가:
#   - backup.sh(12-22)가 함께 담는 다운로드/아라·다운로드/대장 및
#     db_snapshots/_다운로드_대장/*.db 복원 누락/오복사 버그 수정
#   - backup_data.sh(12-31) VBT(~/virtual_bt) + M.2 분봉(/mnt/old/data) 복원 통합
#   - 백업 시점 실제 crontab(system/crontab.txt) 우선 복원 지원
#   - standby 모드 지원 (.standby_lock 생성, 매매 봇·워치독·크론 원천 차단)
#   - rclone·rsync·jq 설치 포함, 업비트 구식 문구 → 키움/LS/한투 기준으로 갱신
# ============================================================
set -euo pipefail

TARGET_HOME="$HOME"
M2_DATA_DIR="/mnt/old/data"
ARCHIVE=""
DATA_ARCHIVE=""
MODE="active"
PRIMARY_HOST=""
EXTRACT_ONLY=0
SKIP_APT=0
SKIP_VENV=0
WITH_MAWARI=0
ASSUME_YES=0
DRY_RUN=0

usage() {
  sed -n '2,35p' "$0" | sed 's/^# \{0,1\}//'
}

while [ $# -gt 0 ]; do
  case "$1" in
    --archive)       ARCHIVE="${2:?--archive 값 필요}"; shift 2 ;;
    --data-archive)  DATA_ARCHIVE="${2:?--data-archive 값 필요}"; shift 2 ;;
    --mode)          MODE="${2:?--mode 값 필요}"; shift 2 ;;
    --primary)       PRIMARY_HOST="${2:?--primary 값 필요}"; shift 2 ;;
    --home)          TARGET_HOME="${2:?--home 값 필요}"; shift 2 ;;
    --m2-dir)        M2_DATA_DIR="${2:?--m2-dir 값 필요}"; shift 2 ;;
    --extract-only)  EXTRACT_ONLY=1; shift ;;
    --skip-apt)      SKIP_APT=1; shift ;;
    --skip-venv)     SKIP_VENV=1; shift ;;
    --with-mawari)   WITH_MAWARI=1; shift ;;
    --yes|-y)        ASSUME_YES=1; shift ;;
    --dry-run)       DRY_RUN=1; shift ;;
    -h|--help)       usage; exit 0 ;;
    -*)              echo "❌ 알 수 없는 옵션: $1"; usage; exit 1 ;;
    *)
      if [ -z "$ARCHIVE" ]; then
        ARCHIVE="$1"; shift
      else
        echo "❌ 예상치 못한 인자: $1"; exit 1
      fi
      ;;
  esac
done

case "$MODE" in
  active|standby) ;;
  *) echo "❌ --mode 는 active 또는 standby 만 가능합니다 (입력: $MODE)"; exit 1 ;;
esac

KBOT="$TARGET_HOME/k-bot"
BOT="$KBOT/stock_bot"
VBT="$TARGET_HOME/virtual_bt"

step() { echo; echo "━━━ $* ━━━"; }

verify_sha256() {
  local file="$1"
  if [ -f "$file.sha256" ]; then
    echo "  🔐 무결성 확인: $(basename "$file").sha256"
    (cd "$(dirname "$file")" && sha256sum -c "$(basename "$file").sha256")
  else
    echo "  ⚠️  체크섬 파일 없음 ($(basename "$file").sha256) — 건너뜀"
  fi
}

backup_existing_dir() {
  local path="$1"
  local ts="$2"
  if [ -e "$path" ]; then
    local moved="${path}.before_restore_${ts}"
    mv "$path" "$moved"
    echo "  📁 기존 경로를 옆으로 치워둠: $moved"
  fi
}

echo "🧭 영암9 복구 시작 (모드: ${MODE^^} · 홈: $TARGET_HOME · M.2 자료: $M2_DATA_DIR)"
[ -n "$ARCHIVE" ] && echo "   전체 백업: $ARCHIVE"
[ -n "$DATA_ARCHIVE" ] && echo "   자료 백업: $DATA_ARCHIVE"
[ "$DRY_RUN" = "1" ] && echo "   🧪 DRY-RUN 모드 (실제 파일/시스템 변경 없음)"

if [ "$DRY_RUN" = "1" ]; then
  step "[DRY-RUN] 실행 예정 단계"
  [ "$EXTRACT_ONLY" = "0" ] && [ "$SKIP_APT" = "0" ] && echo "  [1] apt 시스템 패키지 설치 (python3, venv, ffmpeg, sqlite3, rclone, rsync, tmux, jq)"
  [ -n "$ARCHIVE" ] && echo "  [2] 전체 백업 검증 및 풀기 → $KBOT, $TARGET_HOME/다운로드/아라, $TARGET_HOME/다운로드/대장 + db_snapshots 정밀 덮어쓰기"
  [ -n "$DATA_ARCHIVE" ] && echo "  [2b] 자료 백업 검증 및 풀기 → $VBT + $VBT/data + $M2_DATA_DIR"
  if [ "$EXTRACT_ONLY" = "0" ]; then
    [ "$SKIP_VENV" = "0" ] && echo "  [3] stock_bot venv (+ VBT venv) 재생성 및 패키지 설치"
    if [ "$MODE" = "standby" ]; then
      echo "  [4] STANDBY 잠금(.standby_lock) 생성 — 매매 봇·워치독·매매 크론 비활성화 유지 (대시보드/VBT 읽기용만)"
    else
      echo "  [4] systemd 유닛 설치 + enable + watchdog + sudoers + (선택) vbt-web"
      echo "  [5] crontab 설치 (백업본 system/crontab.txt 우선, 없으면 deploy/crontab.txt)"
    fi
    echo "  [6] 자동 점검 (tests/run_all.py, 필수 도구, 공인 IP 안내)"
  fi
  exit 0
fi

# ── [1] 시스템 패키지 ──────────────────────────────────────
if [ "$EXTRACT_ONLY" = "0" ] && [ "$SKIP_APT" = "0" ]; then
  step "[1] 시스템 패키지 (sudo 비밀번호 필요)"
  APT_PKGS=(python3 python3-venv python3-pip python3-dev build-essential git curl sqlite3 ffmpeg tmux rsync rclone jq)
  [ "$WITH_MAWARI" = "1" ] && [ "$MODE" = "active" ] && APT_PKGS+=(docker.io)
  sudo apt-get update
  sudo apt-get install -y "${APT_PKGS[@]}"
fi

TS="$(date +%s)"

# ── [2] 전체 백업 풀기 (k-bot + 다운로드/아라·대장 + db_snapshots) ──
if [ -n "$ARCHIVE" ]; then
  [ -f "$ARCHIVE" ] || { echo "❌ 전체 백업 파일이 없습니다: $ARCHIVE"; exit 1; }
  step "[2] 전체 백업 풀기: $ARCHIVE"
  verify_sha256 "$ARCHIVE"

  TMP="$(mktemp -d)"
  trap 'rm -rf "$TMP" "${TMP_DATA:-}"' EXIT
  tar -xzf "$ARCHIVE" -C "$TMP"

  [ -d "$TMP/k-bot" ] || { echo "❌ 백업 안에 k-bot 폴더가 없습니다"; exit 1; }
  backup_existing_dir "$KBOT" "$TS"
  mkdir -p "$TARGET_HOME"
  mv "$TMP/k-bot" "$KBOT"
  echo "  ✅ k-bot 복원 완료"

  # ★ 2026-12-31 버그 수정: backup.sh(12-22)가 함께 담은 다운로드/아라 · 다운로드/대장 복원
  for sub in "다운로드/아라" "다운로드/대장"; do
    if [ -d "$TMP/$sub" ]; then
      mkdir -p "$(dirname "$TARGET_HOME/$sub")"
      backup_existing_dir "$TARGET_HOME/$sub" "$TS"
      mv "$TMP/$sub" "$TARGET_HOME/$sub"
      echo "  ✅ $sub 복원 완료"
    fi
  done

  # DB 일관사본 정밀 덮어쓰기 (_다운로드_대장 / _다운로드_아라 분기!)
  SNAP="$(ls -d "$TMP"/yeongam9_full_* 2>/dev/null | head -1 || true)"
  if [ -n "$SNAP" ] && [ -d "$SNAP/db_snapshots" ]; then
    echo "  🗄️  DB 일관사본으로 덮어쓰기..."
    db_count=0
    while IFS= read -r -d '' raw_rel; do
      rel="${raw_rel#./}"
      case "$rel" in
        _다운로드_대장/*)
          sub_rel="${rel#_다운로드_대장/}"
          dst="$TARGET_HOME/다운로드/대장/$sub_rel"
          ;;
        _다운로드_아라/*)
          sub_rel="${rel#_다운로드_아라/}"
          dst="$TARGET_HOME/다운로드/아라/$sub_rel"
          ;;
        *)
          dst="$KBOT/$rel"
          ;;
      esac
      mkdir -p "$(dirname "$dst")"
      rm -f "${dst}-wal" "${dst}-shm" "${dst}-journal"
      cp -p "$SNAP/db_snapshots/$rel" "$dst"
      db_count=$((db_count + 1))
    done < <(cd "$SNAP/db_snapshots" && find . -type f -name '*.db' -print0)
    echo "  ✅ DB 일관사본 ${db_count}개 복원 완료"

    if [ -d "$SNAP/system" ]; then
      mkdir -p "$BOT/deploy/last_restore_system"
      cp -r "$SNAP/system/." "$BOT/deploy/last_restore_system/"
      echo "  📋 예전 서버 설정(crontab·pip·apt·공인IP) → deploy/last_restore_system/"
    fi
  fi

  # .env 권한 보호
  if [ -f "$BOT/.env" ]; then
    chmod 600 "$BOT/.env"
    echo "  🔒 .env 파일 권한 600 확인"
  fi

  rm -rf "$TMP"
else
  step "[2] 전체 백업 파일 생략 — 기존 $KBOT 그대로 사용"
fi

# ── [2b] 자료 백업 풀기 (VBT + M.2 분봉 — backup_data.sh 호환) ──
if [ -n "$DATA_ARCHIVE" ]; then
  [ -f "$DATA_ARCHIVE" ] || { echo "❌ 자료 백업 파일이 없습니다: $DATA_ARCHIVE"; exit 1; }
  step "[2b] 연구·분봉 자료 백업 풀기: $DATA_ARCHIVE"
  verify_sha256 "$DATA_ARCHIVE"

  TMP_DATA="$(mktemp -d)"
  trap 'rm -rf "${TMP:-}" "$TMP_DATA"' EXIT
  tar -xzf "$DATA_ARCHIVE" -C "$TMP_DATA"

  if [ -d "$TMP_DATA/virtual_bt" ]; then
    backup_existing_dir "$VBT" "$TS"
    mv "$TMP_DATA/virtual_bt" "$VBT"
    mkdir -p "$VBT/data" "$VBT/logs" "$VBT/reports"
    echo "  ✅ virtual_bt 코드·문서 복원 완료"
  fi

  SNAP_DATA="$(ls -d "$TMP_DATA"/yeongam9_data_* 2>/dev/null | head -1 || true)"
  if [ -n "$SNAP_DATA" ] && [ -d "$SNAP_DATA/db_snapshots" ]; then
    if [ -d "$SNAP_DATA/db_snapshots/vbt_data" ]; then
      vbt_db_cnt=0
      while IFS= read -r -d '' raw_rel; do
        rel="${raw_rel#./}"
        dst="$VBT/data/$rel"
        mkdir -p "$(dirname "$dst")"
        rm -f "${dst}-wal" "${dst}-shm" "${dst}-journal"
        cp -p "$SNAP_DATA/db_snapshots/vbt_data/$rel" "$dst"
        vbt_db_cnt=$((vbt_db_cnt + 1))
      done < <(cd "$SNAP_DATA/db_snapshots/vbt_data" && find . -type f -name '*.db' -print0)
      echo "  ✅ VBT 자료 DB ${vbt_db_cnt}개 → $VBT/data/"
    fi

    if [ -d "$SNAP_DATA/db_snapshots/m2_data" ]; then
      if mkdir -p "$M2_DATA_DIR" 2>/dev/null && [ -w "$M2_DATA_DIR" ]; then
        m2_db_cnt=0
        while IFS= read -r -d '' raw_rel; do
          rel="${raw_rel#./}"
          dst="$M2_DATA_DIR/$rel"
          mkdir -p "$(dirname "$dst")"
          rm -f "${dst}-wal" "${dst}-shm" "${dst}-journal"
          cp -p "$SNAP_DATA/db_snapshots/m2_data/$rel" "$dst"
          m2_db_cnt=$((m2_db_cnt + 1))
        done < <(cd "$SNAP_DATA/db_snapshots/m2_data" && find . -type f -name '*.db' -print0)
        echo "  ✅ M.2 분봉 DB ${m2_db_cnt}개 → $M2_DATA_DIR/"
      else
        FALLBACK_M2="$TARGET_HOME/m2_data_restored"
        mkdir -p "$FALLBACK_M2"
        cp -rp "$SNAP_DATA/db_snapshots/m2_data/." "$FALLBACK_M2/"
        echo "  ⚠️  $M2_DATA_DIR 에 쓸 수 없어 임시로 $FALLBACK_M2 에 풀었습니다."
        echo "      M.2 마운트 후 옮기세요: mv $FALLBACK_M2/* /mnt/old/data/"
      fi
    fi
  fi
  rm -rf "$TMP_DATA"
fi

[ -d "$BOT" ] || { echo "❌ $BOT 없음"; exit 1; }
cd "$BOT"
mkdir -p logs

# STANDBY 잠금 파일은 extract-only 여도 즉시 생성 (실수 실행 원천 차단!)
if [ "$MODE" = "standby" ]; then
  cat > "$BOT/.standby_lock" <<EOF
MODE=standby
SET_AT=$(date '+%Y-%m-%d %H:%M:%S %Z')
HOST=$(hostname)
PRIMARY=${PRIMARY_HOST}
NOTE=restore.sh --mode standby 에 의해 생성됨 (매매 봇·워치독·생존신고 잠금)
EOF
  echo "  🛡️  STANDBY 잠금 생성: $BOT/.standby_lock"
fi

if [ "$EXTRACT_ONLY" = "1" ]; then
  echo
  echo "✅ (--extract-only) 파일·DB 복원만 마쳤습니다. (모드: ${MODE^^})"
  exit 0
fi

# ── [3] venv + 파이썬 패키지 ───────────────────────────────
if [ "$SKIP_VENV" = "0" ]; then
  step "[3] stock_bot venv + 파이썬 패키지"
  rm -rf "$BOT/venv"
  python3 -m venv "$BOT/venv"
  "$BOT/venv/bin/pip" install --upgrade pip -q
  "$BOT/venv/bin/pip" install -r "$BOT/requirements.txt"

  if [ -d "$VBT" ]; then
    step "[3b] VBT 연구소 venv + 파이썬 패키지"
    rm -rf "$VBT/venv"
    python3 -m venv "$VBT/venv"
    "$VBT/venv/bin/pip" install --upgrade pip -q
    if [ -f "$VBT/requirements.txt" ]; then
      "$VBT/venv/bin/pip" install -r "$VBT/requirements.txt"
    else
      "$VBT/venv/bin/pip" install flask numpy pandas requests python-dotenv pytest anthropic
    fi
  fi
fi

# ── [4] systemd 유닛 + sudoers + (선택) VBT 서비스 ─────────
step "[4] systemd 유닛 설치 (모드: ${MODE^^})"
sudo cp "$BOT"/deploy/systemd/yeongam9-* /etc/systemd/system/
sudo systemctl daemon-reload

if [ "$MODE" = "standby" ]; then
  echo "  🛡️  STANDBY 모드: 매매 봇·워치독 자동시작 등록을 건너뜁니다."
  for bot in sbot daybot kiki sector lina youtube-live; do
    sudo systemctl disable --now "yeongam9-${bot}" 2>/dev/null || true
  done
  sudo systemctl disable --now yeongam9-watchdog-sbot.timer yeongam9-watchdog-daybot.timer 2>/dev/null || true
  sudo systemctl enable yeongam9-dashboard
  echo "  ✅ dashboard만 자동시작 등록 (읽기·확인용 · 매매 봇은 .standby_lock 으로 잠김)"
else
  ./bot.sh enable
  ./bot.sh watchdog start
fi

# VBT 대시보드 서비스 (:5200) — 현재 서버 Tailscale IP 자동 반영
if [ -f "$VBT/deploy/vbt-web.service" ]; then
  TS_IP="$(tailscale ip -4 2>/dev/null | head -1 || true)"
  [ -z "$TS_IP" ] && TS_IP="127.0.0.1"
  TMP_UNIT="$(mktemp)"
  sed "s/100\.81\.218\.118/$TS_IP/g" "$VBT/deploy/vbt-web.service" > "$TMP_UNIT"
  sudo cp "$TMP_UNIT" /etc/systemd/system/vbt-web.service
  rm -f "$TMP_UNIT"
  sudo systemctl daemon-reload
  sudo systemctl enable vbt-web
  echo "  ✅ vbt-web.service 설치 (바인딩 주소: ${TS_IP}:5200)"
fi

step "[4b] sudoers (봇 재시작 무비번)"
sudo install -m 440 "$BOT/deploy/sudoers-yeongam9" /etc/sudoers.d/yeongam9 && sudo visudo -c >/dev/null && echo "  ✅ yeongam9 sudoers 설치" \
  || { sudo rm -f /etc/sudoers.d/yeongam9; echo "  ⚠️ sudoers 문법 오류 — 설치 안 함"; }

if [ -f "$VBT/deploy/vbt-web.service" ]; then
  echo "$USER ALL=(ALL) NOPASSWD: /usr/bin/systemctl restart vbt-web" | sudo tee /etc/sudoers.d/vbt-web >/dev/null
  sudo chmod 440 /etc/sudoers.d/vbt-web && sudo visudo -c >/dev/null && echo "  ✅ vbt-web sudoers 설치" \
    || sudo rm -f /etc/sudoers.d/vbt-web
fi

# ── [5] crontab ────────────────────────────────────────────
step "[5] crontab (모드: ${MODE^^})"
if [ "$MODE" = "standby" ]; then
  echo "  🛡️  STANDBY 모드: 운영 crontab(수집·생존신고·백업)을 설치하지 않습니다."
  echo "      (주 서버 장애로 전환할 때 deploy/failover.sh promote-active 가 복원을 안내합니다.)"
else
  CRON_SRC="$BOT/deploy/crontab.txt"
  if [ -s "$BOT/deploy/last_restore_system/crontab.txt" ]; then
    CRON_SRC="$BOT/deploy/last_restore_system/crontab.txt"
    echo "  📋 백업 시점의 최신 crontab 을 찾았습니다: $CRON_SRC"
  fi
  if crontab -l >/dev/null 2>&1; then
    if [ "$ASSUME_YES" = "1" ]; then
      crontab "$CRON_SRC" && echo "  ✅ crontab 덮어쓰기 완료"
    else
      read -r -p "  기존 crontab이 있어요. $CRON_SRC 로 덮어쓸까요? [y/N] " yn
      [[ "$yn" =~ ^[Yy]$ ]] && crontab "$CRON_SRC" && echo "  ✅ 설치"
    fi
  else
    crontab "$CRON_SRC" && echo "  ✅ 설치 ($CRON_SRC)"
  fi
fi

step "[5b] 재부팅 시 봇 로그창 자동 오픈 (GNOME autostart)"
if [ "$MODE" = "active" ] && [ -f "$BOT/deploy/open-bot-logs.desktop" ]; then
  mkdir -p "$TARGET_HOME/.config/autostart"
  cp "$BOT/deploy/open-bot-logs.desktop" "$TARGET_HOME/.config/autostart/" && echo "  ✅ 설치 (자동로그인 필요: /etc/gdm3/custom.conf AutomaticLogin=$USER)"
else
  echo "  ⏭️  건너뜀 (STANDBY 모드 또는 파일 없음)"
fi

if [ "$WITH_MAWARI" = "1" ] && [ "$MODE" = "active" ] && [ -x "$BOT/deploy/mawari_up.sh" ]; then
  step "[5c] 마와리 노드 (docker)"
  sudo "$BOT/deploy/mawari_up.sh" || echo "⚠️ 마와리 실패 — 나중에 sudo deploy/mawari_up.sh"
elif [ "$MODE" = "standby" ]; then
  echo "  🛡️  STANDBY 모드: 마와리 노드 중복 실행 방지(건너뜀)"
fi

# ── [6] 최종 점검 ──────────────────────────────────────────
step "[6] 최종 점검"
if [ -x "$BOT/venv/bin/python3" ]; then
  "$BOT/venv/bin/python3" "$BOT/tests/run_all.py" | tail -5 || echo "⚠️ 테스트 실패 — 위 로그 확인"
fi
for b in ffmpeg sqlite3 rclone rsync; do
  command -v "$b" >/dev/null && echo "  ✅ $b" || echo "  ❌ $b 없음"
done
PUB_IP="$(curl -s --max-time 5 https://api.ipify.org || echo '확인불가')"
echo "  🌐 공인 IP: $PUB_IP"
echo "     → 키움 REST API 허용 IP에 등록돼 있어야 합니다. (한투 KIS는 IP 제한 없음 · 업비트 cbot 은퇴)"
echo "     → 시간대 확인: $(timedatectl show -p Timezone --value 2>/dev/null || date +%Z) (Asia/Seoul 권장)"

echo
if [ "$MODE" = "standby" ]; then
  echo "🛡️  예비 서버(STANDBY) 복구 완료!"
  echo "   - 매매 봇은 .standby_lock 으로 안전하게 잠겨 있습니다."
  echo "   - 대시보드(:5000)·VBT(:5200) 확인: ./bot.sh start dashboard && sudo systemctl start vbt-web"
  echo "   - 주 서버 장애 시 전환: deploy/failover.sh promote-active"
else
  echo "🎉 복구 준비 끝! deploy/RESTORE.md 의 '수동 확인'을 본 뒤 시작하세요:  ./bot.sh start"
fi
