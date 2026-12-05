"""
kis_health.py — 한투 서버 연결 감시: 5분 넘게 안 되면 DM, 돌아오면 DM (2026-12-06, 대장 12-04 숙제)
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
12-04 14:27~19:53 한투 서버 접속이 계속 '시간 초과'로 끊겨 모든 봇의 조회·주문이 막혔는데, 아무도 몰랐음.
  · 1분마다 한투 서버(openapi.koreainvestment.com:9443)에 '접속만' 해 봄(조회 한도 안 씀)
  · 같이 우리 인터넷도 확인(1.1.1.1:443) → 둘 다 안 되면 '우리 서버 인터넷 문제', 한투만 안 되면 '한투 쪽 문제'
  · 연속 실패가 ALERT_MIN분 넘으면 DM 한 번, 다시 되면 '복구(몇 분 끊김)' DM 한 번 · 기록은 logs/kis_health.log
리나(lina_bot.kis_health_loop)가 거래일 07:50~20:10에 부름.
"""
import datetime
import os
import socket

HOST, PORT = "openapi.koreainvestment.com", 9443
CONTROL = ("1.1.1.1", 443)
TIMEOUT = 8
ALERT_MIN = 5
LOG = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs", "kis_health.log")


def can_connect(host: str, port: int, timeout: float = TIMEOUT) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


class Watch:
    """1분마다 check() → 보낼 DM 문구(없으면 '')."""

    def __init__(self, probe=None, control=None, alert_min: int = ALERT_MIN):
        self.probe = probe or (lambda: can_connect(HOST, PORT))
        self.control = control or (lambda: can_connect(*CONTROL))
        self.alert_min = alert_min
        self.down_since = None
        self.alerted = False

    def check(self, now: datetime.datetime = None) -> str:
        now = now or datetime.datetime.now()
        ok = self.probe()
        if ok:
            if self.down_since is None:
                return ""
            mins = int((now - self.down_since).total_seconds() // 60)
            was = self.alerted
            _log(f"{now:%m-%d %H:%M} 복구 — {self.down_since:%H:%M}부터 {mins}분 끊김" + ("" if was else "(알림 전 복구)"))
            self.down_since, self.alerted = None, False
            return f"✅ 한투 서버 연결 복구 — {mins}분 끊겼다가 {now:%H:%M}에 돌아옴" if was else ""
        if self.down_since is None:
            self.down_since = now
            _log(f"{now:%m-%d %H:%M} 연결 실패 시작")
        mins = (now - self.down_since).total_seconds() / 60
        if mins >= self.alert_min and not self.alerted:
            self.alerted = True
            ours = not self.control()
            why = "우리 서버 인터넷도 안 됨 — 집 공유기·통신사 쪽" if ours else "우리 인터넷은 정상 — 한투 서버 쪽 문제"
            _log(f"{now:%m-%d %H:%M} 알림 — {int(mins)}분째 · {why}")
            return (f"🔌 한투 서버 연결 안 됨 — {self.down_since:%H:%M}부터 {int(mins)}분째({why}).\n"
                    f"   봇 조회·주문·리나 시세가 막혔을 수 있어요(보유 종목 손절도 못 나감). 돌아오면 다시 알려줄게요.")
        return ""


def _log(msg: str):
    try:
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(msg + "\n")
    except OSError:
        pass
