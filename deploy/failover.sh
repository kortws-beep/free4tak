#!/bin/bash
# ============================================================
# deploy/failover.sh — 영암9 듀얼 서버(Active / Standby) 역할 관리 & 장애 전환 (2026-12-31)
# ============================================================
# 철칙:
#   주 서버(ACTIVE)와 예비 서버(STANDBY)에서 매매 봇(sbot·daybot·lina)이
#   동시에 돌아가면 이중 주문 + 키움 8005 토큰 무효화 + 디스코드 중복 응답 사고가 납니다.
#   → 예비 서버는 항상 .standby_lock 잠금 상태를 유지하고,
#     주 서버 장애가 확인된 뒤에만 promote-active 로 전환합니다.
#
# 사용법:
#   deploy/failover.sh status [--bot-dir <dir>]
#   deploy/failover.sh set-standby [--primary <tailscale-ip>] [--bot-dir <dir>] [--dry-run]
#   deploy/failover.sh demote-standby [--primary <tailscale-ip>] [--bot-dir <dir>] [--dry-run]
#   deploy/failover.sh promote-active [--primary <tailscale-ip>] [--bot-dir <dir>] [--start-bots] [--yes-i-verified-primary-down] [--dry-run]
#   deploy/failover.sh sync-from <user@primary-tailscale-ip> [--remote-bk-dir <dir>] [--local-stage-dir <dir>] [--include-data] [--apply-standby] [--dry-run]
# ============================================================
set -euo pipefail

CMD="${1:-}"
[ -z "$CMD" ] && { sed -n '2,20p' "$0" | sed 's/^# \{0,1\}//'; exit 1; }
shift

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
BOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
PRIMARY_HOST=""
START_BOTS=0
VERIFIED_DOWN=0
DRY_RUN=0
REMOTE_SPEC=""
REMOTE_BK_DIR="/mnt/old/home/free4tak/bk_bot"
LOCAL_STAGE_DIR="$HOME/standby_sync"
INCLUDE_DATA=0
APPLY_STANDBY=0

if [ "$CMD" = "sync-from" ]; then
  REMOTE_SPEC="${1:-}"
  [ -z "$REMOTE_SPEC" ] && { echo "❌ 사용법: $0 sync-from <user@primary-tailscale-ip> [옵션]"; exit 1; }
  shift
fi

while [ $# -gt 0 ]; do
  case "$1" in
    --bot-dir)                      BOT_DIR="${2:?--bot-dir 값 필요}"; shift 2 ;;
    --primary)                      PRIMARY_HOST="${2:?--primary 값 필요}"; shift 2 ;;
    --start-bots)                   START_BOTS=1; shift ;;
    --yes-i-verified-primary-down)  VERIFIED_DOWN=1; shift ;;
    --remote-bk-dir)                REMOTE_BK_DIR="${2:?--remote-bk-dir 값 필요}"; shift 2 ;;
    --local-stage-dir)              LOCAL_STAGE_DIR="${2:?--local-stage-dir 값 필요}"; shift 2 ;;
    --include-data)                 INCLUDE_DATA=1; shift ;;
    --apply-standby)                APPLY_STANDBY=1; shift ;;
    --dry-run)                      DRY_RUN=1; shift ;;
    --yes)                          ASSUME_YES=1; shift ;;
    -h|--help)                      sed -n '2,20p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *)                              echo "❌ 알 수 없는 옵션: $1"; exit 1 ;;
  esac
done

LOCK_FILE="$BOT_DIR/.standby_lock"
TRADING_BOTS="sbot daybot kiki sector lina youtube-live"

read_lock_primary() {
  if [ -f "$LOCK_FILE" ]; then
    grep -m1 '^PRIMARY=' "$LOCK_FILE" 2>/dev/null | cut -d= -f2- || true
  fi
}

check_primary_alive() {
  local host="$1"
  [ -z "$host" ] && return 1
  if ping -c 1 -W 2 "$host" >/dev/null 2>&1; then
    return 0
  fi
  if command -v curl >/dev/null 2>&1 && curl -fsS --max-time 2 "http://${host}:5000/" >/dev/null 2>&1; then
    return 0
  fi
  return 1
}

cmd_status() {
  echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
  echo "🧭 영암9 듀얼 서버 상태 ($(hostname) · $(date '+%Y-%m-%d %H:%M:%S %Z'))"
  echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
  if [ -f "$LOCK_FILE" ]; then
    echo "🛡️  현재 역할 : STANDBY (예비 서버 — 매매 봇·워치독·생존신고 잠금)"
    sed 's/^/   /' "$LOCK_FILE"
  else
    echo "🟢 현재 역할 : ACTIVE (운영 주 서버)"
  fi
  echo "📂 봇 경로   : $BOT_DIR"
  echo "🔐 .env 유무 : $([ -f "$BOT_DIR/.env" ] && echo '있음' || echo '없음 (설정 필요)')"
  echo "🌐 Tailscale : $(tailscale ip -4 2>/dev/null | head -1 || echo '미설치/미연결')"
  if command -v systemctl >/dev/null 2>&1; then
    echo "📊 서비스 현황:"
    for s in sbot daybot kiki sector dashboard lina youtube-live; do
      st="$(systemctl is-active "yeongam9-$s" 2>/dev/null || echo 'inactive')"
      en="$(systemctl is-enabled "yeongam9-$s" 2>/dev/null || echo 'disabled')"
      printf "   %-14s active=%-10s enabled=%s\n" "yeongam9-$s" "$st" "$en"
    done
    st_vbt="$(systemctl is-active vbt-web 2>/dev/null || echo 'inactive')"
    printf "   %-14s active=%-10s\n" "vbt-web" "$st_vbt"
  fi
  echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
}

cmd_set_standby() {
  echo "🛡️  STANDBY(예비 서버) 모드로 전환합니다..."
  # ★ 12-31 누리 검토: 운영(주) 서버에서 잘못 치면 매매 봇이 꺼지고 crontab이 비워짐 → 직접 입력 확인(--yes면 건너뜀)
  if [ "$DRY_RUN" != "1" ] && [ "${ASSUME_YES:-0}" != "1" ]; then
    echo "   ⚠️ 이 서버($(hostname))의 매매·알림 봇을 끄고 비활성화하며 crontab을 비웁니다(백업 파일은 남김)."
    read -r -p "   정말 이 서버를 예비(STANDBY)로 바꾸려면 정확히 SET-STANDBY 를 입력하세요: " confirm
    if [ "$confirm" != "SET-STANDBY" ]; then
      echo "❌ 취소했습니다. (아무것도 안 바뀜)"
      exit 1
    fi
  fi
  if [ "$DRY_RUN" = "1" ]; then
    echo "  [DRY-RUN] 매매·알림 서비스 정지/비활성화: $TRADING_BOTS + watchdog 2종"
    echo "  [DRY-RUN] 잠금 파일 생성: $LOCK_FILE (PRIMARY=${PRIMARY_HOST})"
    echo "  [DRY-RUN] crontab 백업 후 비활성화 안내"
    return 0
  fi

  if command -v systemctl >/dev/null 2>&1 && [ "$(id -u)" = "0" -o -n "$(command -v sudo || true)" ]; then
    for s in $TRADING_BOTS; do
      sudo systemctl stop "yeongam9-$s" 2>/dev/null || true
      sudo systemctl disable "yeongam9-$s" 2>/dev/null || true
    done
    sudo systemctl stop yeongam9-watchdog-sbot.timer yeongam9-watchdog-daybot.timer 2>/dev/null || true
    sudo systemctl disable yeongam9-watchdog-sbot.timer yeongam9-watchdog-daybot.timer 2>/dev/null || true
  fi

  cat > "$LOCK_FILE" <<EOF
MODE=standby
SET_AT=$(date '+%Y-%m-%d %H:%M:%S %Z')
HOST=$(hostname)
PRIMARY=${PRIMARY_HOST}
NOTE=failover.sh set-standby 로 잠금 (이중 매매·키움 8005 토큰 충돌 방지)
EOF

  # 기존 crontab이 있으면 백업 파일로 보관하고 제거(주 서버 중복 수집·생존신고 방지)
  if command -v crontab >/dev/null 2>&1 && crontab -l >/dev/null 2>&1; then
    mkdir -p "$BOT_DIR/deploy"
    crontab -l > "$BOT_DIR/deploy/standby_saved_crontab.txt"
    crontab -r 2>/dev/null || true
    echo "  📋 운영 crontab을 deploy/standby_saved_crontab.txt 에 백업하고 예비 서버 크론을 비웠습니다."
  fi

  echo "✅ STANDBY 전환 완료: $LOCK_FILE"
  echo "   - dashboard(:5000)·vbt-web(:5200)는 읽기/연구용으로 계속 쓸 수 있습니다."
}

cmd_promote_active() {
  echo "🚨 ACTIVE(주 서버) 승격 절차를 시작합니다..."
  [ -f "$BOT_DIR/.env" ] || { echo "❌ $BOT_DIR/.env 가 없습니다! 비밀키를 먼저 설정하세요."; exit 1; }

  local target_primary="${PRIMARY_HOST:-$(read_lock_primary)}"

  # 1) Split-Brain(양쪽 동시 운영) 원천 차단
  if [ -n "$target_primary" ]; then
    echo "🔍 주 서버 생존 확인 중: $target_primary"
    if check_primary_alive "$target_primary"; then
      echo "⛔ 주 서버($target_primary)가 아직 응답하고 있습니다!"
      echo "   두 서버가 동시에 ACTIVE가 되면 이중 주문 + 키움 8005 토큰 충돌이 발생합니다."
      echo "   먼저 주 서버의 전원을 끄거나 주 서버에서 'deploy/failover.sh demote-standby'를 실행하세요."
      exit 2
    fi
    echo "  ✅ 주 서버($target_primary) 응답 없음 확인"
  fi

  # 2) 수동 이중 확인
  if [ "$DRY_RUN" = "1" ]; then
    echo "  [DRY-RUN] .env 권한 600 확인 · $LOCK_FILE 제거 · systemd enable + watchdog 등록"
    echo "  [DRY-RUN] crontab 복원 (deploy/standby_saved_crontab.txt 또는 deploy/last_restore_system/crontab.txt)"
    [ "$START_BOTS" = "1" ] && echo "  [DRY-RUN] ./bot.sh start 실행"
    return 0
  fi

  if [ "$VERIFIED_DOWN" != "1" ]; then
    echo
    echo "⚠️  마지막 안전 확인:"
    echo "   1) 기존 주 서버가 완전히 꺼졌거나 STANDBY 상태임을 확인했나요?"
    echo "   2) 이 서버의 공인 IP가 키움 REST API 허용 IP에 등록돼 있나요?"
    read -r -p "   정말 ACTIVE 주 서버로 승격하려면 정확히 PROMOTE-ACTIVE 를 입력하세요: " confirm
    if [ "$confirm" != "PROMOTE-ACTIVE" ]; then
      echo "❌ 승격을 취소했습니다. (STANDBY 유지)"
      exit 1
    fi
  fi

  chmod 600 "$BOT_DIR/.env"
  if [ -f "$LOCK_FILE" ]; then
    mv "$LOCK_FILE" "$BOT_DIR/.standby_lock.promoted_$(date +%Y%m%d_%H%M%S)"
    echo "  🔓 .standby_lock 해제 완료"
  fi

  if [ -x "$BOT_DIR/bot.sh" ] && command -v systemctl >/dev/null 2>&1; then
    "$BOT_DIR/bot.sh" enable
    "$BOT_DIR/bot.sh" watchdog start
  fi

  # crontab 복원
  local cron_src=""
  for cand in "$BOT_DIR/deploy/standby_saved_crontab.txt" "$BOT_DIR/deploy/last_restore_system/crontab.txt" "$BOT_DIR/deploy/crontab.txt"; do
    if [ -s "$cand" ]; then
      cron_src="$cand"
      break
    fi
  done
  if [ -n "$cron_src" ] && command -v crontab >/dev/null 2>&1; then
    crontab "$cron_src"
    echo "  ✅ crontab 복원 완료: $cron_src"
  fi

  local pub_ip
  pub_ip="$(curl -s --max-time 5 https://api.ipify.org 2>/dev/null || echo '확인불가')"
  echo
  echo "🎉 ACTIVE 주 서버 승격 완료!"
  echo "   🌐 이 서버 공인 IP: $pub_ip  (키움 REST API 허용 IP 확인 필수!)"
  if [ "$START_BOTS" = "1" ] && [ -x "$BOT_DIR/bot.sh" ]; then
    echo "   🚀 (--start-bots) 봇 시작 중..."
    "$BOT_DIR/bot.sh" start
  else
    echo "   👉 권장 시작 순서 (잔고·포지션 먼저 눈으로 확인):"
    echo "      1) ./bot.sh start dashboard && ./bot.sh start kiki && ./bot.sh start lina"
    echo "      2) 대시보드(:5000)에서 보유 종목·상태 파일 확인"
    echo "      3) 문제 없으면 ./bot.sh start sbot && ./bot.sh start daybot && ./bot.sh start sector && ./bot.sh start youtube-live"
  fi
}

cmd_sync_from() {
  # ACTIVE 서버에서 실수로 sync-from 돌려 현재 운영 DB 덮어쓰는 사고 차단!
  if [ ! -f "$LOCK_FILE" ]; then
    echo "⛔ sync-from 은 STANDBY(예비 서버)에서만 실행할 수 있습니다! (.standby_lock 없음)"
    exit 2
  fi
  echo "🔄 주 서버($REMOTE_SPEC)에서 최신 백업본 동기화..."
  if [ "$DRY_RUN" = "1" ]; then
    echo "  [DRY-RUN] ssh $REMOTE_SPEC 에서 최신 yeongam9_full_*.tar.gz 조회 → $LOCAL_STAGE_DIR 복사 + sha256 검증"
    [ "$INCLUDE_DATA" = "1" ] && echo "  [DRY-RUN] 최신 data/yeongam9_data_*.tar.gz 도 함께 복사"
    [ "$APPLY_STANDBY" = "1" ] && echo "  [DRY-RUN] restore.sh --mode standby --extract-only 로 예비 서버 스테이징 반영"
    return 0
  fi

  mkdir -p "$LOCAL_STAGE_DIR"
  LATEST_FULL="$(ssh "$REMOTE_SPEC" "ls -1t '$REMOTE_BK_DIR'/yeongam9_full_*.tar.gz 2>/dev/null | head -1")"
  [ -n "$LATEST_FULL" ] || { echo "❌ 주 서버에 전체 백업 파일이 없습니다: $REMOTE_BK_DIR"; exit 1; }
  BASE_FULL="$(basename "$LATEST_FULL")"
  echo "  📥 전체 백업: $BASE_FULL"
  rsync -avP "${REMOTE_SPEC}:${LATEST_FULL}" "${REMOTE_SPEC}:${LATEST_FULL}.sha256" "$LOCAL_STAGE_DIR/"
  (cd "$LOCAL_STAGE_DIR" && sha256sum -c "$BASE_FULL.sha256")

  LOCAL_DATA=""
  if [ "$INCLUDE_DATA" = "1" ]; then
    LATEST_DATA="$(ssh "$REMOTE_SPEC" "ls -1t '$REMOTE_BK_DIR'/data/yeongam9_data_*.tar.gz 2>/dev/null | head -1 || true")"
    if [ -n "$LATEST_DATA" ]; then
      BASE_DATA="$(basename "$LATEST_DATA")"
      echo "  📥 자료 백업: $BASE_DATA"
      rsync -avP "${REMOTE_SPEC}:${LATEST_DATA}" "${REMOTE_SPEC}:${LATEST_DATA}.sha256" "$LOCAL_STAGE_DIR/"
      (cd "$LOCAL_STAGE_DIR" && sha256sum -c "$BASE_DATA.sha256")
      LOCAL_DATA="$LOCAL_STAGE_DIR/$BASE_DATA"
    fi
  fi

  if [ "$APPLY_STANDBY" = "1" ]; then
    echo "  🛡️  예비 서버 스테이징 반영 (매매 봇 잠금 유지)..."
    local args=(--archive "$LOCAL_STAGE_DIR/$BASE_FULL" --mode standby --extract-only)
    [ -n "$LOCAL_DATA" ] && args+=(--data-archive "$LOCAL_DATA")
    local p_host
    p_host="$(read_lock_primary)"
    [ -n "$p_host" ] && args+=(--primary "$p_host")
    bash "$BOT_DIR/deploy/restore.sh" "${args[@]}"
  fi

  echo "✅ 예비 서버 백업 동기화 완료 ($LOCAL_STAGE_DIR/$BASE_FULL)"
}

case "$CMD" in
  status)          cmd_status ;;
  set-standby|demote-standby) cmd_set_standby ;;
  promote-active)  cmd_promote_active ;;
  sync-from)       cmd_sync_from ;;
  *)               echo "❌ 모르는 명령: $CMD (status | set-standby | demote-standby | promote-active | sync-from)"; exit 1 ;;
esac
