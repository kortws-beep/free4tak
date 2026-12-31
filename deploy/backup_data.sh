#!/bin/bash
# ============================================================
# deploy/backup_data.sh — 연구·분봉 '자료' 백업 (2026-12-31, 대장 "구글 드라이브 5테라야")
# ============================================================
# 왜: 토요일 backup.sh는 ~/k-bot 전체만 담음 → VBT(~/virtual_bt)와 M.2 분봉(/mnt/old/data)이 빠져 있었음.
#     LS·한투 1분봉은 약 1년, LS 수급(t1702)은 750일만 남아 '다시 못 받는 자료'가 됨.
# 담기는 것: ~/virtual_bt 코드·문서(venv·data 원본 제외) + virtual_bt/data/**.db 와 /mnt/old/data/**.db 의 sqlite 일관 사본
#           (봇·백필이 쓰는 중이어도 backup API라 안전)
# 보관: 로컬 /mnt/old/home/free4tak/bk_bot/data 최근 2개 · 구글 드라이브(암호화 gcrypt:yeongam9_data) 최근 4개
#       ※ USB SSD(112GB)엔 안 넣음 — 매주 12GB 전체 백업 6개로도 빠듯해서
# 사용법: deploy/backup_data.sh [--no-upload]    (backup.sh 끝에서 자동 호출 — 대장 crontab 그대로)
# 복구:   rclone copy gcrypt:yeongam9_data/<파일명> ~/ → sha256sum -c → tar xzf → db_snapshots/vbt_data → ~/virtual_bt/data, db_snapshots/m2_data → /mnt/old/data
# ============================================================
set -uo pipefail

DEST="/mnt/old/home/free4tak/bk_bot/data"
REMOTE="gcrypt:yeongam9_data"
KEEP_LOCAL=2
KEEP_REMOTE=4
UPLOAD=1
[ "${1:-}" = "--no-upload" ] && UPLOAD=0
VBT="$HOME/virtual_bt"
M2DATA="/mnt/old/data"
RCLONE="$(command -v rclone || echo "$HOME/.local/bin/rclone")"

if ! mountpoint -q /mnt/old; then
  echo "❌ 자료 백업 건너뜀 — M.2(/mnt/old)가 안 붙어 있음"
  exit 0
fi
DATE=$(date +%Y-%m-%d_%H%M)
NAME="yeongam9_data_$DATE"
WORK=$(mktemp -d -p /mnt/old/home/free4tak)          # 큰 사본은 M.2에서(메인 SSD 안 채움)
trap 'rm -rf "$WORK"' EXIT
mkdir -p "$DEST" "$WORK/$NAME/db_snapshots"
echo "📦 자료 백업 시작 → $DEST/$NAME.tar.gz"

python3 - "$WORK/$NAME/db_snapshots" "$VBT/data" "$M2DATA" <<'PY'
import os, sqlite3, sys
out, roots = sys.argv[1], sys.argv[2:]
label = {roots[0]: "vbt_data", roots[1]: "m2_data"}   # ★ 사본 폴더 이름을 원본과 다르게(tar의 virtual_bt/data 제외 규칙에 안 걸리게)
n = 0
for root in roots:
    if not os.path.isdir(root):
        continue
    for d, _dirs, files in os.walk(root):
        for f in files:
            if not f.endswith(".db"):
                continue
            src = os.path.join(d, f)
            dst = os.path.join(out, label[root], os.path.relpath(src, root))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            try:
                s = sqlite3.connect(f"file:{src}?mode=ro", uri=True, timeout=60)
                t = sqlite3.connect(dst)
                s.backup(t)
                t.close(); s.close()
                n += 1
            except sqlite3.Error as e:
                print(f"  ⚠️ {src}: {e}")
print(f"  ✅ 자료 DB {n}개 스냅샷")
PY

tar --warning=no-file-changed -czf "$DEST/$NAME.tar.gz" \
    --exclude="virtual_bt/venv" --exclude="virtual_bt/data" --exclude="__pycache__" --exclude="*.pyc" \
    -C "$HOME" "virtual_bt" -C "$WORK" "$NAME" || { echo "❌ 자료 tar 실패"; exit 1; }
(cd "$DEST" && sha256sum "$NAME.tar.gz" > "$NAME.tar.gz.sha256")
chmod 600 "$DEST/$NAME.tar.gz"
echo "✅ 자료 백업 완료: $NAME.tar.gz ($(du -sh "$DEST/$NAME.tar.gz" | cut -f1))"

ls -1t "$DEST"/yeongam9_data_*.tar.gz 2>/dev/null | tail -n +$((KEEP_LOCAL + 1)) | while read -r old; do
  rm -f "$old" "$old.sha256"; echo "🗑️  오래된 자료 백업 삭제: $(basename "$old")"
done

[ "$UPLOAD" = "0" ] && { echo "☁️  (--no-upload) 업로드 건너뜀"; exit 0; }
if [ ! -x "$RCLONE" ] || ! "$RCLONE" listremotes 2>/dev/null | grep -qx "gcrypt:"; then
  echo "☁️  자료 클라우드 백업 건너뜀 — rclone 또는 gcrypt 원격 없음"
  exit 0
fi
echo "☁️  구글 드라이브(암호화)로 올리는 중: $NAME.tar.gz"
if "$RCLONE" copy "$DEST/$NAME.tar.gz" "$REMOTE" --retries 3 --low-level-retries 10 \
   && "$RCLONE" copy "$DEST/$NAME.tar.gz.sha256" "$REMOTE" --retries 3; then
  echo "✅ 자료 클라우드 백업 완료"
else
  echo "❌ 자료 클라우드 업로드 실패(로컬 사본은 있음)"
fi
"$RCLONE" lsf "$REMOTE" --include "yeongam9_data_*.tar.gz" 2>/dev/null | sort -r | tail -n +$((KEEP_REMOTE + 1)) | while read -r old; do
  "$RCLONE" deletefile "$REMOTE/$old" && "$RCLONE" deletefile "$REMOTE/$old.sha256" 2>/dev/null
  echo "🗑️  클라우드 오래된 자료 백업 삭제: $old"
done
