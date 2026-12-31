#!/bin/bash
# heartbeat.sh — 서버 생존 신고(Healthchecks.io) (2026-12-08, 아라 제안·대장)
# 5분마다 crontab이 부름 → 바깥 서비스에 "살아 있어" 한 번. 신호가 끊기면 Healthchecks가 대장 메일·디스코드(산야)로 알림.
# 서버 문은 안 엶(우리가 밖으로 보내기만). 핑 주소는 .env의 HC_PING_URL(비밀값 — 로그에 안 찍음).
# 서버가 살아 있어도 봇이 죽었을 수 있으니, 핵심 서비스가 하나라도 꺼져 있으면 /fail로 보내 바로 알림.
# ★ 2026-12-31 듀얼 서버 안전장치: STANDBY(예비 서버)는 주 서버 생존 신고를 방해하지 않게 즉시 종료
[ -f "$(dirname "$0")/../.standby_lock" ] && exit 0
ENV="$(dirname "$0")/../.env"
URL=$(grep -m1 '^HC_PING_URL=' "$ENV" | cut -d= -f2- | tr -d '"'"'"' \r')
[ -z "$URL" ] && exit 0
DOWN=""
for s in sbot daybot kiki lina; do
  systemctl is-active --quiet "yeongam9-$s" || DOWN="$DOWN $s"
done
if [ -n "$DOWN" ]; then
  curl -fsS -m 10 --retry 3 --data-raw "서비스 꺼짐:$DOWN" "$URL/fail" > /dev/null
else
  curl -fsS -m 10 --retry 3 "$URL" > /dev/null
fi
