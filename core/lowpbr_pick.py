"""
lowpbr_pick.py — sbot 저PBR 전용 칸 후보 '김태성표' (2026-12-25, 대장 매수 터널 · 아라 기준 숫자)
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
대장 12-23: "sbot 6칸 중 1칸은 저PBR — 후보에 매일 뽑으니 거기에 연동. 그렇다고 저PBR 순이 아니라 저PBR 중 이익률 증가 등
김태성표를 적용해서 종목 선정." → 아라 12-23 검토: 대시보드 '저PBR 카드'(12-08 김태성 강화 기준)를 그대로 재사용.
  · 후보 바구니: 질 좋은 저PBR 목록(intelligence/low_pbr_watch.db picks, 주 1회 약 180종목)
  · 거름(셋 다 통과해야)
      ① 이익 증가 — 증권사 추정치 있으면 올해 영업이익 > 작년(흑자전환 포함), 없으면 최근 4분기 합 > 작년 확정 AND
         최근 분기 > 작년 같은 분기(일회성 거름) — intelligence/semi_pick.grow_ok / grow_alt
      ② 수급 연속성 — 키움 통합 최근 5일 외국인 누적 > 0 또는 기관 누적 > 0(쌍끌이까진 v0엔 너무 좁음, 아라)
      ③ 위치 — 마지막 종가 > 20일선(과열 +5%는 매수 터널이 봄)
  · 순서: 6개월 고점 대비 많이 빠진 순(김태성 -50%·-30% 버킷 — 거름 말고 순서로, 하락장에도 0개로 안 마르게)
  · 재료(6개월 고점·네이버 재무)는 대시보드가 쓰는 semi_pick 하루 캐시 — 7일 안 것이면 씀, 빠진 종목은 뒤에서 채움
  · 통과 0개인 날은 sbot이 그 칸을 일반 후보에 양보(매수 터널 active_reserved, 아라)
읽기 전용(주문 X) · AI 0. 확인: venv/bin/python3 core/lowpbr_pick.py
"""
import datetime
import json
import os
import sqlite3
import sys
import threading
import time

_BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _d in ("intelligence", "core"):
    if os.path.join(_BASE, _d) not in sys.path:
        sys.path.insert(0, os.path.join(_BASE, _d))
LOWPBR_DB = os.path.join(_BASE, "intelligence", "low_pbr_watch.db")
FLOW_DB = os.path.join(_BASE, "intelligence", "kiwoom_flow.db")
DAILY_DB = os.path.join(_BASE, "lina_bot", "kr_theme_finance.db")
CACHE_MAX_DAYS = 7
LIMIT = 5
_FILL = {"busy": False, "tried": 0}


def _ro(p):
    return sqlite3.connect(f"file:{p}?mode=ro", uri=True, timeout=5)


def universe(db: str = None) -> list:
    """최근 주의 저PBR 바구니 [(code, name, pbr, mcap_eok)]."""
    try:
        c = _ro(db or LOWPBR_DB)
        wk = c.execute("SELECT MAX(week) FROM picks").fetchone()[0]
        rows = c.execute("SELECT code, name, pbr, mcap_eok FROM picks WHERE week=?", (wk,)).fetchall()
        c.close()
        return rows
    except Exception:
        return []


def _cache(path: str, today: str, max_days: int = CACHE_MAX_DAYS, ver=None) -> dict:
    """semi_pick 캐시 파일 — max_days 안 날짜면 그 data. 재무는 버전(FIN_VER)도 맞아야."""
    try:
        d = json.load(open(path, encoding="utf-8"))
        if ver is not None and d.get("v") != ver:
            return {}
        age = (datetime.date.fromisoformat(today) - datetime.date.fromisoformat(d.get("date") or "2000-01-01")).days
        return d.get("data", {}) if 0 <= age <= max_days else {}
    except Exception:
        return {}


def filling() -> bool:
    """재료를 뒤에서 채우는 중인가(★ 아라 #31②: 채우기 전에 뽑은 빈 목록을 하루 종일 쓰지 않게)."""
    return bool(_FILL["busy"])


def prepare(codes: list, today: str = None) -> None:
    """빠진 종목의 6개월 고점·재무를 뒤에서 채움(네이버 — 175종목 첫 계산 2~3분, 5분 간격으로만 다시)."""
    import semi_pick
    today = today or datetime.date.today().isoformat()
    hi = _cache(semi_pick.HIGH_CACHE, today, 0)
    fin = _cache(semi_pick.FIN_CACHE, today, 0, semi_pick.FIN_VER)
    missing = [c for c in codes if c not in hi or c not in fin]
    if not missing or _FILL["busy"] or time.time() - _FILL["tried"] < 300:
        return
    _FILL.update(busy=True, tried=time.time())

    def fill():
        try:
            semi_pick.highs_adj(missing)
            semi_pick.financials(missing)
        except Exception as e:
            print(f"⚠️ [저PBR 칸] 김태성 재료 채우기 실패: {e}")
        finally:
            _FILL["busy"] = False
    threading.Thread(target=fill, daemon=True).start()


def _flow5(code: str, c) -> tuple:
    rows = c.execute("SELECT frgn, inst FROM flow WHERE code=? ORDER BY date DESC LIMIT 5", (code,)).fetchall()
    return (sum(r[0] or 0 for r in rows), sum(r[1] or 0 for r in rows)) if rows else (None, None)


def _ma20(name: str, c, latest: str = None) -> tuple:
    """→ (마지막 종가, 20일선) — ★ 아라 #31⑤ 거래정지(마지막 거래일이 시장 최신 날짜가 아니거나 거래량 0)면 (None, None)."""
    rows = c.execute("SELECT date, close_price, volume FROM kr_stock_daily_data WHERE stock_name=? AND close_price>0 "
                     "ORDER BY date DESC LIMIT 20", (name,)).fetchall()
    if not rows or (latest and rows[0][0] < latest) or not (rows[0][2] or 0):
        return None, None
    closes = [r[1] for r in rows]
    if len(closes) < 20:
        return closes[0], None
    return closes[0], sum(closes) / 20


def candidates(today: str = None, limit: int = LIMIT, paths: dict = None, hi: dict = None, fin: dict = None) -> list:
    """→ [{"code","name","grade":"lowpbr","score":0,"curr":마지막 종가,"ai_reason","dd","pbr"}] — 6개월 고점 대비 많이 빠진 순."""
    import semi_pick
    today = today or datetime.date.today().isoformat()
    paths = paths or {}
    uni = universe(paths.get("lowpbr"))
    if not uni:
        return []
    hi = hi if hi is not None else _cache(semi_pick.HIGH_CACHE, today)
    fin = fin if fin is not None else _cache(semi_pick.FIN_CACHE, today, ver=semi_pick.FIN_VER)
    try:
        fc, dc = _ro(paths.get("flow") or FLOW_DB), _ro(paths.get("daily") or DAILY_DB)
    except Exception:
        return []
    out = []
    try:
        latest = dc.execute("SELECT MAX(date) FROM kr_stock_daily_data").fetchone()[0]
        for code, name, pbr, mcap in uni:
            f = fin.get(code) or {}
            has_cons = f.get("op_diff") is not None
            grow = semi_pick.grow_ok(f) if has_cons else semi_pick.grow_alt(f)
            if not grow:
                continue
            fr, ins = _flow5(code, fc)
            if fr is None or not (fr > 0 or ins > 0):
                continue
            close, ma = _ma20(name, dc, latest)
            if not close or not ma or close <= ma:
                continue
            h = hi.get(code)
            dd = ((close / max(h, close) - 1) * 100) if h else None
            out.append({"code": code, "name": name, "grade": "lowpbr", "score": 0, "curr": close, "pbr": pbr, "dd": dd,
                        "is_new": False,          # ★ 아라 #31①: sbot 매수 루프가 cand["is_new"]를 읽음(없으면 KeyError로 루프 중단)
                        "ai_reason": (f"저PBR {pbr:.2f} · 이익↑({'추정' if has_cons else '실적'}) · 5일 "
                                      f"{'외인+' if fr > 0 else ''}{'기관+' if ins > 0 else ''} · 20일선 위"
                                      + (f" · 6개월 고점 {dd:+.0f}%" if dd is not None else ""))})
    finally:
        fc.close()
        dc.close()
    out.sort(key=lambda r: (r["dd"] is None, r["dd"] if r["dd"] is not None else 0))
    return out[:limit]


if __name__ == "__main__":
    for r in candidates(limit=10):
        print(r["name"], r["code"], f"{r['curr']:,.0f}", r["ai_reason"])
