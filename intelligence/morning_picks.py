"""
morning_picks.py — 아침 09:10 '오늘의 후보' 한 장: 고무공 · 반도체(김태성) · 반작용 · 방패 (2026-11-26, 대장)
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
대장: "!고무공, !반도체, !방패에서 오늘 나오는 종목들을 대시보드에 한 세션으로 만들어 아침 9시 10분쯤 보여주면 좋겠다 —
바쁘면 잊어먹고 지나갈 수 있거든." → 리나가 장 시작 10분 뒤(특별일은 그만큼 밀림) 세 가지를 한 번에 계산해 파일에 저장,
대시보드 🎯 후보 탭이 그 파일을 보여줌. 리나 DM에도 짧게 한 번(상위 몇 개만).
  · 🏀 고무공: intelligence/rubber_ball.py (3개월 주도 유지 & 1개월 고점 -15%↓, 되돌림 성격 순)
  · 🔬 반도체: intelligence/semi_pick.py (소부장 6개월 고점 -50%↓ & 올해 영업이익 증가, 교체 후보, 내 보유 판정)
  · ⚖️ 반작용: intelligence/counter_pick.py (AI 안 묻은 분야에 반도체와 같은 기준 — 12-01 대장 "연속 상승 때 방어용")
  · 🛡️ 방패: 대장 관심그룹 '방패_' 분야 — 오늘 분야 등락·종목별 등락, AI 분야 평균과 비교(AI 빠지는데 방패 버티면 헤지 작동 중)
매매 신호 아님 — 대장 판단 재료. 저장: intelligence/morning_picks.json(덮어씀)
실행(수동): venv/bin/python intelligence/morning_picks.py
"""
import datetime
import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_BASE = os.path.dirname(_HERE)
for _d in ("core", "intelligence"):
    if os.path.join(_BASE, _d) not in sys.path:
        sys.path.insert(0, os.path.join(_BASE, _d))

OUT = os.path.join(_HERE, "morning_picks.json")
RUN_HHMM = "0910"


def shield(data: dict = None) -> dict:
    """섹터맵 데이터에서 '방패_' 분야 → {"groups":[{group, chg_w, members:[{name,code,chg}]}], "avg", "ai"}."""
    import kr_heatmap
    data = data or kr_heatmap.build(force=True)
    gs = [x for x in data.get("sectors", []) if x["group"].startswith("방패_")]
    out = [{"group": x["group"].replace("방패_", ""), "chg_w": x.get("chg_w"),
            "members": sorted([{"name": m["name"], "code": m["code"], "chg": m["chg"]} for m in x["members"]],
                              key=lambda m: -(m["chg"] if m["chg"] is not None else -99))} for x in gs]
    out.sort(key=lambda g: -(g["chg_w"] if g["chg_w"] is not None else -99))
    sh = data.get("shield") or {}
    return {"groups": out, "avg": sh.get("avg"), "ai": sh.get("ai")}


def format_shield(s: dict) -> str:
    if not s.get("groups"):
        return "🛡️ 방패 분야 없음 — 한투 관심그룹 이름을 '방패_…'로 만들면 잡힘"
    now = datetime.datetime.now().strftime("%H:%M")
    state = ""
    if s.get("avg") is not None and s.get("ai") is not None:
        gap = s["avg"] - s["ai"]
        state = ("  → AI 빠지고 방패 버팀 = 헤지 작동 중 🛡️" if s["ai"] < 0 and gap > 1 else
                 "  → AI 반등일 — 방패는 쉬는 날" if s["ai"] > 0 and gap < 0 else "")
    L = [f"🛡️ **방패** {now} · 방패 평균 {s['avg']:+.2f}% vs 🤖 AI 분야 {s['ai']:+.2f}%{state}"]
    for g in s["groups"]:
        top = " · ".join(f"{m['name']} {m['chg']:+.1f}%" for m in g["members"][:4] if m["chg"] is not None)
        L.append(f"   {g['group']} {g['chg_w']:+.2f}% — {top}")
    L.append("   (방패 = 대장 관심그룹 '방패_' · 11-26 검증: AI만 빠지는 날 진짜 헤지, 시장 전체 투매 땐 덜 빠지는 쿠션)")
    return "\n".join(L)


def value_block(rows: list) -> dict:
    """!반도체·!반작용 공통 — 💎(고점 -50%↓ & 이익 증가)·교체 후보·내 보유 + 👀 지켜보기."""
    import semi_pick
    good = sorted([r for r in rows if r["dd"] <= semi_pick.BUY_DD and semi_pick.grow_ok(r)], key=lambda r: -(r.get("op_diff") or 0))
    watch = sorted([r for r in rows if semi_pick.BUY_DD < r["dd"] <= semi_pick.WATCH_DD and semi_pick.grow_ok(r)],
                   key=lambda r: -(r.get("op_diff") or 0))
    # ★ 12-02 대장 "그 섹터 대장이면 섹터가 무너질 거란 분석도" — 분야(관심그룹) 안 시가총액 1등 표시
    top = {}
    for r in rows:
        for g in r.get("groups") or []:
            if (r.get("cap") or 0) > (top.get(g) or (None, 0))[1]:
                top[g] = (r.get("code"), r.get("cap") or 0)
    pick = lambda r: {**{k: r.get(k) for k in ("name", "code", "groups", "dd", "op_this", "op_yoy", "op_diff", "y_this", "chg")},
                      "leader": [g for g in r.get("groups") or [] if top.get(g, (None,))[0] == r.get("code")]}
    return {"good": [pick(r) for r in good[:8]], "all_good": [r.get("code") for r in good],
            "swap": [pick(r) for r in rows if r["dd"] <= semi_pick.BUY_DD and not semi_pick.grow_ok(r)][:6],
            "watch": [pick(r) for r in watch[:6]],
            "hold": [list(h) for h in semi_pick.holdings_view(rows)]}


def counter_block() -> dict:
    """★ 12-01 대장 — ⚖️ 반작용(AI 안 묻은 분야, intelligence/counter_pick.py): '오늘처럼 연속 상승 때 방어용'."""
    import counter_pick
    return value_block(counter_pick.candidates())


PRE_HHMM = "0600"           # ★ 12-02 대장 — 고무공·반도체·반작용은 전일 종가 기준이라 새벽(06:00)에 미리
PRE_PARTS = ("rubber", "semi", "counter", "anchor", "prop", "lowpbr2")   # ★ 12-06 ⚓ 미국 닻(어젯밤 미국장 → 아침 한 번 판정, 대시보드 전용) · ★ 12-25 🏔️ 버팀목(대시보드 전용, 대장 키움 실 테스트)
ALL_PARTS = PRE_PARTS + ("shield",)


def run(api=None, parts=ALL_PARTS) -> dict:
    """parts 계산 → 파일 저장(같은 날 기록이면 합침) → 결과 dict. 하나가 실패해도 나머지는 저장.
    ★ 12-02 대장 "전일 종가 기준이면 프리장 전에(06시 한가할 때)": 06:00에 고무공·반도체·반작용(일봉·재무 기준),
      09:10엔 방패만(오늘 분야 등락이 필요 — 장 열려야 의미) 더해 DM 한 줄."""
    import kr_heatmap
    today = datetime.date.today().isoformat()
    now = datetime.datetime.now().strftime("%H:%M")
    prev = load()
    out = prev if prev.get("date") == today else {"date": today}
    out["at"] = now
    if set(parts) >= set(PRE_PARTS):
        out["pre_at"] = now
    for k in parts:
        out.pop(f"{k}_err", None)
    if "rubber" in parts:
        try:
            import rubber_ball
            rows = rubber_ball.candidates(api=api)
            out["rubber"] = [{k: r.get(k) for k in ("name", "code", "groups", "dd1m", "r3m", "rb_avg", "rb_hit", "mat", "chg")}
                             for r in rows[:10]]
        except Exception as e:
            out["rubber_err"] = str(e)
    if "semi" in parts:
        try:
            import semi_pick
            out["semi"] = value_block(semi_pick.candidates())
        except Exception as e:
            out["semi_err"] = str(e)
    if "counter" in parts:
        try:
            out["counter"] = counter_block()
        except Exception as e:
            out["counter_err"] = str(e)
    if "prop" in parts:                      # ★ 12-25 2차 평가(아라 #33): 김태성표 반대편 — 고점 -10% 이내 + 수급 + 이익↑, 나란히 쌓기
        try:
            import prop_pick
            out["prop"] = prop_pick.block()
            kim = [(r.get("code"), r.get("name"), r.get("dd"), k) for k in ("semi", "counter")
                   for r in ((out.get(k) or {}).get("good") or [])]
            prop_pick.record(today, out["prop"]["good"], kim)
        except Exception as e:
            out["prop_err"] = str(e)
    if "lowpbr2" in parts:                   # ★ 12-25 💰 저PBR2(중소형 저PBR × 영업이익 70%↑ 점프, 매주 월 16:40 다시 고름 — 여기선 읽기만)
        try:
            import lowpbr2
            out["lowpbr2"] = lowpbr2.current()
        except Exception as e:
            out["lowpbr2_err"] = str(e)
    if "anchor" in parts:
        try:
            import us_pairs
            out["anchor"] = us_pairs.anchor_board()
        except Exception as e:
            out["anchor_err"] = str(e)
    if "shield" in parts:
        try:
            out["shield"] = shield(kr_heatmap.build(force=True))
            out["shield_at"] = now
        except Exception as e:
            out["shield_err"] = str(e)
    mark_new(out)
    tmp = OUT + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False)
    os.replace(tmp, OUT)
    save_history(out)
    return out


NEW_LOOKBACK = 5     # ★ 12-03 대장 OK — 최근 5거래일(기록 5개) 안에 💎였던 종목은 🆕 아님(-50% 경계선 출렁임: 한선엔지니어링 -49↔-52%)


def prev_day_data(today: str, db: str = None, n: int = NEW_LOOKBACK) -> dict:
    """오늘 전 최근 n개 기록을 합친 것 — 블록별 all_good은 n일 합집합(🆕 판정용). 없으면 {}."""
    import sqlite3
    try:
        c = sqlite3.connect(db or HIST_DB, timeout=10)
        rs = [json.loads(r[0]) for r in c.execute("SELECT data FROM picks WHERE date < ? ORDER BY date DESC LIMIT ?", (today, n))]
        c.close()
    except Exception:
        return {}
    if not rs:
        return {}
    out = {}
    for k in ("semi", "counter"):
        blks = [d.get(k) for d in rs if isinstance(d.get(k), dict)]
        if blks:
            codes = set()
            for b in blks:
                codes |= set(b.get("all_good") or [r.get("code") for r in b.get("good") or []])
            out[k] = {"good": [], "all_good": sorted(codes)}
    return out


def mark_new(d: dict, prev: dict = None) -> dict:
    """★ 12-02 대장 "새 종목이 들어오면 = 실적 좋은데 갑자기 하락했다는 신호 → 그놈을 분석하면 반등의 실마리"
    반도체·반작용 💎(고점 -50%↓ & 이익 증가)에 최근 5개 기록엔 없던 종목 → r['new']=True + 블록 'new' 목록. 첫 기록 날은 표시 안 함."""
    prev = prev_day_data(d.get("date", "")) if prev is None else prev
    for k in ("semi", "counter"):
        blk = d.get(k)
        if not isinstance(blk, dict) or not isinstance(prev.get(k), dict):
            continue
        # 화면엔 8개만이라 '전체 💎 코드'(all_good)로 비교 — 순위 밖으로 밀렸다 돌아온 걸 새 진입으로 오해 안 하게
        before = set(prev[k].get("all_good") or [r.get("code") for r in prev[k].get("good") or []])
        blk["new"] = []
        newg = {}
        for r in blk.get("good") or []:
            r["new"] = r.get("code") not in before
            if r["new"]:
                for g in r.get("groups") or []:
                    newg[g] = newg.get(g, 0) + 1
        # 해석 재료(대장): 대장주 진입 = 섹터 붕괴 경고 쪽 / 같은 분야 여러 개 동시 = 섹터 문제 / 2~3등주 혼자 = 반등 실마리 쪽
        for r in blk.get("good") or []:
            if r.get("new"):
                tags = [f"⚠️ {g} 대장" for g in r.get("leader") or []]
                tags += [f"{g} {newg[g]}개 동시" for g in r.get("groups") or [] if newg.get(g, 0) >= 2]
                r["new_tags"] = tags
                blk["new"].append(r.get("name") + (f"({' · '.join(tags)})" if tags else ""))
    return d


HIST_DB = os.path.join(_HERE, "morning_picks_history.db")


def save_history(d: dict, db: str = None) -> None:
    """★ 12-02 대장 "데이터로 증명돼 가는 거니 신뢰성" — 후보 파일은 매일 덮어써 지난 기록이 없었음 → 날짜별로 통째 + 개수 저장.
    개수 = '회복 온도계'(💎가 줄면 업종 회복 진행). 실패해도 조용히."""
    import sqlite3
    try:
        c = sqlite3.connect(db or HIST_DB, timeout=10)
        c.execute("CREATE TABLE IF NOT EXISTS picks (date TEXT PRIMARY KEY, rubber_n INTEGER, semi_good INTEGER, semi_watch INTEGER, "
                  "counter_good INTEGER, counter_watch INTEGER, shield_avg REAL, ai_avg REAL, data TEXT, updated_at TEXT)")
        # 💎 개수는 화면 8개 제한 말고 전체(all_good) — 온도계가 8에서 멈춰 안 보이면 안 되니까
        n = lambda k, sub: (len((d.get(k) or {}).get("all_good") or []) if sub == "good" and "all_good" in (d.get(k) or {})
                            else len(((d.get(k) or {}).get(sub)) or [])) if d.get(k) is not None else None
        sh = d.get("shield") or {}
        c.execute("INSERT OR REPLACE INTO picks VALUES (?,?,?,?,?,?,?,?,?,?)",
                  (d.get("date"), len(d["rubber"]) if d.get("rubber") is not None else None, n("semi", "good"), n("semi", "watch"),
                   n("counter", "good"), n("counter", "watch"), sh.get("avg"), sh.get("ai"),
                   json.dumps(d, ensure_ascii=False), datetime.datetime.now().isoformat(timespec="seconds")))
        c.commit()
        c.close()
    except Exception as e:
        print(f"⚠️ [오늘의 후보] 기록 저장 실패: {e}")


def load() -> dict:
    try:
        with open(OUT, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def brief(d: dict) -> str:
    """리나 DM — ★ 11-26 대장 "DM 너무 많이 와, 있음/없음만": 한 줄. 자세한 건 대시보드 🎯 후보 탭.
    방패 '있음' = 방패 분야 중 AI 분야 평균보다 강한 곳이 있음(헤지가 일하는 중)."""
    yn = lambda n: f"있음({n})" if n else "없음"
    s = d.get("shield") or {}
    ai = s.get("ai")
    strong = sum(1 for g in s.get("groups") or [] if ai is not None and g.get("chg_w") is not None and g["chg_w"] > ai)
    return (f"🎯 오늘의 후보 {d.get('at', '')} — 고무공: {yn(len(d.get('rubber') or []))} · "
            f"반도체: {yn(len((d.get('semi') or {}).get('good') or []))} · 반작용: {yn(len((d.get('counter') or {}).get('good') or []))} · "
            f"방패: {yn(strong)} (대시보드 🎯 후보)" + new_line(d))


def new_line(d: dict) -> str:
    """🆕 새로 💎 들어온 종목 — 있을 때만 한 줄 더(대장: 분석해 볼 놈)."""
    n = [f"{lab} {', '.join((d.get(k) or {}).get('new') or [])}" for k, lab in (("semi", "반도체"), ("counter", "반작용"))
         if (d.get(k) or {}).get("new")]
    return ("\n🆕 새로 💎 진입(실적 좋은데 갑자기 -50%↓ — 파 볼 놈): " + " · ".join(n)) if n else ""


if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv(os.path.join(_BASE, ".env"))
    d = run()
    print(brief(d))
    print(format_shield(d.get("shield") or {}))
