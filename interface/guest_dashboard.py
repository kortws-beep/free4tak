"""
guest_dashboard.py — 손님(큰형님)용 '오늘의 후보' 공유 화면 (2026-12-09 대장 요청)
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
대장: "오늘의 후보를 다른 대시보드로 만들어 큰형님께 공유 — 사고파는 건 그분이 알아서, 우리는 정보만.
       내 보유 종목 표시는 빼고, 나보다 10살 많으시니 설명은 조금 자세히, 접속은 IP 등록해서."
  · 우리 대시보드(5000번, Tailscale 전용)와 완전히 따로 — 이 파일의 작은 서버(5100번)는 아래 4가지만 보여 줌:
      / (화면) · api/picks(아침 후보, ★ 대장 보유 'hold' 칸은 서버에서 지우고 보냄) · api/anchor_live · api/lowpbr_live · api/mk_cards
      · ★ 12-13 api/picks_live(고무공·반도체·반작용 카드 종목 지금 등락 — 후보 종목 시세만, 보유 없음)
    계좌·리나·봇 제어 같은 다른 주소는 아예 없음(404).
  · 들어올 수 있는 IP = guest_ips.txt(저장소 밖으로 안 나감, .gitignore) + Tailscale(대장 미리보기) + 서버 자신.
    목록에 없는 IP는 403. 키키 `!손님ip 추가 1.2.3.4 큰형님` / `!손님ip 빼기 1.2.3.4` / `!손님ip`.
  · 인터넷 쪽 문(ufw)은 IP마다 대장이 직접: sudo ufw allow from 1.2.3.4 to any port 5100 proto tcp
    (서버에 계좌 키가 다 있어서 5100번을 세상 전체에 열지 않음 — 이중 잠금).
  · 대시보드 서비스(yeongam9-dashboard)가 켜질 때 같이 뜸(start()).
"""
import datetime
import ipaddress
import os
import threading

from flask import Flask, abort, jsonify, request

_BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IPS_FILE = os.path.join(_BASE, "guest_ips.txt")
PORT = int(os.getenv("GUEST_PORT", "5100"))
ALWAYS = [ipaddress.ip_network("127.0.0.0/8"), ipaddress.ip_network("100.64.0.0/10")]   # 서버 자신·Tailscale(대장 미리보기)

app = Flask(__name__)


def load_ips(path: str = IPS_FILE) -> dict:
    """guest_ips.txt — 한 줄에 'IP 메모'(# 주석). → {ip: 메모}"""
    out = {}
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.split("#", 1)[0].strip()
                if not line:
                    continue
                ip, _, memo = line.partition(" ")
                try:
                    out[str(ipaddress.ip_address(ip))] = memo.strip()
                except ValueError:
                    continue
    except OSError:
        pass
    return out


def save_ips(ips: dict, path: str = IPS_FILE) -> None:
    with open(path, "w", encoding="utf-8") as f:
        f.write("# 손님 화면(5100번) 들어올 수 있는 IP — 한 줄에 'IP 메모'. 키키 !손님ip로 고침. git에 안 올라감\n")
        for ip, memo in ips.items():
            f.write(f"{ip} {memo}\n".rstrip() + "\n")


def add_ip(ip: str, memo: str = "", path: str = IPS_FILE) -> str:
    ip = str(ipaddress.ip_address(ip.strip()))          # 틀린 모양이면 ValueError
    if ipaddress.ip_address(ip).is_private or ipaddress.ip_address(ip).is_loopback:
        raise ValueError("공인 IP가 아님(집 공유기 안쪽 주소 192.168.x.x 등은 안 됨)")
    ips = load_ips(path)
    ips[ip] = memo.strip()
    save_ips(ips, path)
    return ip


def remove_ip(ip: str, path: str = IPS_FILE) -> bool:
    ips = load_ips(path)
    ok = ips.pop(str(ipaddress.ip_address(ip.strip())), None) is not None
    save_ips(ips, path)
    return ok


def allowed(ip: str, path: str = IPS_FILE) -> bool:
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return any(a in n for n in ALWAYS) or str(a) in load_ips(path)


def strip_private(d: dict) -> dict:
    """아침 후보 데이터에서 대장 보유('hold')와 내부 메모(anchor.theme)를 지움 — 화면에서 숨기는 게 아니라 아예 안 보냄."""
    d = dict(d or {})
    for k in ("semi", "counter"):
        if isinstance(d.get(k), dict):
            d[k] = {kk: vv for kk, vv in d[k].items() if kk != "hold"}
    if isinstance(d.get("anchor"), list):
        d["anchor"] = [{kk: vv for kk, vv in row.items() if kk != "theme"} if isinstance(row, dict) else row
                       for row in d["anchor"]]
    return d


@app.before_request
def _gate():
    if not allowed(request.remote_addr or ""):
        print(f"🚪 [손님 화면] 막음 {request.remote_addr} {request.path}", flush=True)
        abort(403)


def _no_store(r):
    r.headers["Cache-Control"] = "no-store"
    return r


@app.route("/")
def page():
    import guest_view
    import fv_card
    return _no_store(app.make_response(fv_card.inject(guest_view.HTML)))      # ★ 12-15 대장 "내가 보는 거와 같이" 💎·📒


@app.route("/api/picks")
def api_picks():
    import morning_picks
    return _no_store(jsonify(strip_private(morning_picks.load())))


@app.route("/api/quiet_accum")
def api_quiet_accum():
    """★ 12-29 🧲 조용한 매집 — 시장 수급으로 고른 후보뿐(보유·등록 없음)."""
    import quiet_accum
    return _no_store(jsonify(quiet_accum.load()))


@app.route("/api/hot_picks")
def api_hot_picks():
    """★ 12-29 ⚡ 당일 부각 — 시장 순위로 고른 후보뿐(보유·등록 없음)."""
    import hot_pick
    d = hot_pick.load_cards(datetime.date.today().isoformat())
    if not d.get("cards"):
        d = hot_pick.load_cards()
    return _no_store(jsonify(d))


# 시세 붙는 세 가지는 대시보드(5000번)의 같은 함수를 그대로 빌려 씀(캐시도 같이 — 한투 시세 조회가 두 배로 안 늘게).
#   대시보드가 start(handlers=...)로 넘겨 줌(대시보드는 __main__으로 돌아서 import하면 두 벌이 생김).
_H = {}


@app.route("/api/anchor_live")
def api_anchor_live():
    return _H["anchor"]() if "anchor" in _H else abort(404)


@app.route("/api/lowpbr_live")
def api_lowpbr_live():
    return _H["lowpbr"]() if "lowpbr" in _H else abort(404)


@app.route("/api/mk_cards")
def api_mk_cards():
    return _H["mk"]() if "mk" in _H else abort(404)


@app.route("/api/picks_live")
def api_picks_live():
    return _H["picks"]() if "picks" in _H else abort(404)


@app.route("/api/picks_extra")
def api_picks_extra():
    return _H["extra"]() if "extra" in _H else abort(404)


# ★ 12-22 대장 "오늘의 테마도 손님 화면에 — 민감 정보가 없으니 괜찮을 듯": 테마 등락·이유·특징주 수(시장 정보만)
_GUEST_BACK = ('<div style="margin:6px 0 10px"><a href="./" style="color:#94a3b8;text-decoration:none;font-size:14px">'
               '← 오늘의 관심 종목으로</a></div>')


@app.route("/theme")
def theme_page():
    import theme_view
    return _no_store(app.make_response(theme_view.HTML.replace("<body>", "<body>" + _GUEST_BACK, 1)))


@app.route("/api/theme_today")
def api_theme_today():
    import theme_view
    day = (request.args.get("day") or "").strip()[:10] or None
    try:
        d = theme_view.get_theme_today(day=day, limit=20)
    except Exception as e:
        d = {"ok": False, "msg": str(e)[:200], "rows": []}
    return _no_store(jsonify(d))


_STARTED = {"srv": None}


def start(host: str = "0.0.0.0", port: int = PORT, handlers: dict = None):
    """대시보드가 켜질 때 따로 도는 스레드로 손님 서버를 띄움. 실패해도 대시보드는 그대로."""
    _H.update(handlers or {})
    if _STARTED["srv"]:
        return _STARTED["srv"]
    try:
        from werkzeug.serving import make_server
        srv = make_server(host, port, app, threaded=True)
        threading.Thread(target=srv.serve_forever, daemon=True, name="guest-dashboard").start()
        _STARTED["srv"] = srv
        print(f"🤝 손님 화면 시작 :{port} (허용 IP {len(load_ips())}개 + Tailscale) {datetime.datetime.now():%H:%M}", flush=True)
        return srv
    except Exception as e:
        print(f"⚠️ 손님 화면 시작 실패: {e}", flush=True)
        return None
