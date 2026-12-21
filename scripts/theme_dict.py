"""theme_dict.py — 🧭 테마 이름 사전 초안 생성기 (AI 0 · 읽기 전용)
================================================================================
[이 파일이 하는 일 — 비개발자용 설명]
테마 자료 4곳이 이름이 서로 달라 하나로 못 묶이는 문제를 '소속 종목 겹침'으로 푼다.
  ① 키움 테마 흐름 (`intelligence/sector_monitor.db` → `stock_momentum` 최근 N일)
  ② 인포스탁 테마 (`intelligence/sector_engine.db` → `infostock_theme`, `infostock_member`)
  ③ 우리 관심그룹 (`intelligence/kr_heatmap_groups.json` → `groups`)
  ④ 테마 이유 장부 (`intelligence/news_ledger.db` → `theme_issue`)

기준:
  - 겹침 점수(Overlap) = 교집합 / 작은 쪽 크기  (동점 시 자카드 높은 쪽 우선)
  - overlap ≥ 0.50 : 같은 테마 (strong)
  - 0.30 ≤ overlap < 0.50 : 가까운 테마 (near)
  - overlap < 0.30 : 짝 없음 (none)

사용법:
  python3 scripts/theme_dict.py
  python3 scripts/theme_dict.py --out /home/free4tak/다운로드/아라/2026-12-22_아라_테마이름사전_초안.md
  python3 scripts/theme_dict.py --days 30 --json /tmp/theme_dict.json
"""
import argparse
import collections
import datetime
import json
import os
import re
import sqlite3
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_PARENT = os.path.dirname(_HERE)
_SM_CAND = os.path.join(_PARENT, "intelligence", "sector_monitor.db")
DEFAULT_BASE = (
    _PARENT
    if os.path.isfile(_SM_CAND) and os.path.getsize(_SM_CAND) > 0
    else "/home/free4tak/k-bot/stock_bot"
)

SAME_TH = 0.50
NEAR_TH = 0.30
JACCARD_MIN = 0.10
_PAREN_RE = re.compile(r"\([^)]*\)")
_WS_RE = re.compile(r"\s+")

# 인포스탁 원문과 표기만 살짝 다른 테마 이유 장부 조각 별칭(거짓 매핑 방지 — 확실한 것만)
ISSUE_ALIASES = {
    "반도체관련주": "반도체 대표주(생산)",
    "반도체관련주등": "반도체 대표주(생산)",
    "ai인프라관련주": "데이터센터",
    "ai관련주": "지능형로봇/인공지능(AI)",
    "전쟁및테러등": "방위산업/전쟁 및 테러",
}


def _ro(path: str):
    if not path or not os.path.isfile(path) or os.path.getsize(path) == 0:
        return None
    return sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=10)


def _norm_code(c) -> str:
    s = str(c or "").strip().upper()
    if s.startswith("A") and len(s) == 7:
        s = s[1:]
    return s


def _norm_name(s: str) -> str:
    return _WS_RE.sub("", str(s or "")).lower()


def _strip_paren(s: str) -> str:
    return _PAREN_RE.sub("", str(s or "")).strip()


def _split_outside_parens(text: str) -> list:
    """괄호 밖의 '/'·',' 기준으로만 분할한다."""
    parts, buf, depth = [], [], 0
    for ch in str(text or ""):
        if ch == "(":
            depth += 1
            buf.append(ch)
        elif ch == ")":
            depth = max(0, depth - 1)
            buf.append(ch)
        elif ch == "/" and depth == 0:
            tok = "".join(buf).strip()
            if tok:
                parts.append(tok)
            buf = []
        else:
            buf.append(ch)
    tok = "".join(buf).strip()
    if tok:
        parts.append(tok)
    return parts


def load_kiwoom_themes(base: str, days: int = 30) -> tuple:
    """({theme_nm: set(codes)}, max_ts, cutoff_or_source).
    ★ 12-22 누리 ka90002: sector_engine.db의 kiwoom_theme_member(전체 구성종목)가 있으면 최우선 사용."""
    se = _ro(os.path.join(base, "intelligence", "sector_engine.db"))
    if se:
        try:
            has_ktm = se.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='kiwoom_theme_member'"
            ).fetchone()
            if has_ktm:
                rows = se.execute(
                    "SELECT theme_nm, code, updated_at FROM kiwoom_theme_member "
                    "WHERE theme_nm IS NOT NULL AND theme_nm != '' AND code IS NOT NULL"
                ).fetchall()
                if rows:
                    out = collections.defaultdict(set)
                    max_ts = ""
                    for nm, cd, ts in rows:
                        nc = _norm_code(cd)
                        if nc:
                            out[str(nm).strip()].add(nc)
                        if ts and str(ts) > max_ts:
                            max_ts = str(ts)
                    return dict(out), max_ts, "kiwoom_theme_member(ka90002)"
        except sqlite3.Error:
            pass
        finally:
            se.close()

    c = _ro(os.path.join(base, "intelligence", "sector_monitor.db"))
    if not c:
        return {}, "", ""
    try:
        max_ts = c.execute("SELECT MAX(ts) FROM stock_momentum").fetchone()[0]
        if not max_ts:
            return {}, "", ""
        max_d = datetime.date.fromisoformat(str(max_ts)[:10])
        cutoff = (max_d - datetime.timedelta(days=days)).isoformat()
        rows = c.execute(
            "SELECT DISTINCT theme_nm, code FROM stock_momentum "
            "WHERE ts >= ? AND theme_nm IS NOT NULL AND theme_nm != '' AND code IS NOT NULL",
            (cutoff,),
        ).fetchall()
    except (sqlite3.Error, ValueError):
        return {}, "", ""
    finally:
        c.close()

    out = collections.defaultdict(set)
    for nm, cd in rows:
        nc = _norm_code(cd)
        if nc:
            out[str(nm).strip()].add(nc)
    return dict(out), str(max_ts), f"stock_momentum({cutoff}~)"


def load_infostock_themes(base: str) -> dict:
    """{theme_name: set(codes)}"""
    c = _ro(os.path.join(base, "intelligence", "sector_engine.db"))
    if not c:
        return {}
    try:
        tmap = {
            r[0]: str(r[1]).strip()
            for r in c.execute("SELECT code, name FROM infostock_theme")
            if r[0] and r[1]
        }
        out = collections.defaultdict(set)
        for tc, sc in c.execute("SELECT theme_code, stk_cd FROM infostock_member"):
            nm = tmap.get(tc)
            nc = _norm_code(sc)
            if nm and nc:
                out[nm].add(nc)
        return dict(out)
    except sqlite3.Error:
        return {}
    finally:
        c.close()


def load_heatmap_groups(base: str) -> dict:
    """{group_name: set(codes)}"""
    path = os.path.join(base, "intelligence", "kr_heatmap_groups.json")
    if not os.path.isfile(path):
        return {}
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}
    groups = data.get("groups") or {}
    out = {}
    for gnm, items in groups.items():
        codes = set()
        if isinstance(items, list):
            for it in items:
                cd = it[0] if isinstance(it, (list, tuple)) and it else it
                nc = _norm_code(cd)
                if nc:
                    codes.add(nc)
        if codes:
            out[str(gnm).strip()] = codes
    return out


def load_theme_issues(base: str, month: str = None) -> list:
    """[(date, session, theme, direction, head), ...]"""
    c = _ro(os.path.join(base, "intelligence", "news_ledger.db"))
    if not c:
        return []
    try:
        if month:
            rows = c.execute(
                "SELECT date, session, theme, direction, head FROM theme_issue "
                "WHERE substr(date,1,7)=? ORDER BY date, session",
                (month,),
            ).fetchall()
        else:
            rows = c.execute(
                "SELECT date, session, theme, direction, head FROM theme_issue ORDER BY date, session"
            ).fetchall()
        return rows
    except sqlite3.Error:
        return []
    finally:
        c.close()


def overlap_metrics(a: set, b: set) -> tuple:
    """(overlap_coeff, jaccard, inter_count)"""
    if not a or not b:
        return 0.0, 0.0, 0
    inter = len(a & b)
    if inter == 0:
        return 0.0, 0.0, 0
    ov = inter / min(len(a), len(b))
    jac = inter / len(a | b)
    return ov, jac, inter


def top_matches(src_codes: set, targets: dict, limit: int = 3) -> list:
    """[{"name", "overlap", "jaccard", "inter", "size"}, ...]"""
    cands = []
    for nm, tcodes in targets.items():
        ov, jac, inter = overlap_metrics(src_codes, tcodes)
        if inter > 0:
            cands.append({
                "name": nm,
                "overlap": round(ov, 3),
                "jaccard": round(jac, 3),
                "inter": inter,
                "size": len(tcodes),
            })
    # overlap≥0.50 이면서 jaccard≥0.10 인 진짜 짝을 최우선(거대 테마 우연 매칭 방지)
    cands.sort(key=lambda x: (
        -(1 if (x["overlap"] >= SAME_TH and x["jaccard"] >= JACCARD_MIN) else 0),
        -x["overlap"], -x["jaccard"], -x["inter"], x["name"],
    ))
    return cands[:limit]


def _classify(matches: list, use_jaccard: bool = False) -> str:
    if not matches:
        return "none"
    best = matches[0]
    if best["overlap"] >= SAME_TH and (not use_jaccard or best["jaccard"] >= JACCARD_MIN):
        return "same"
    if best["overlap"] >= NEAR_TH:
        return "near"
    return "none"


def build_dictionary(base: str, days: int = 30) -> dict:
    kw, max_ts, cutoff = load_kiwoom_themes(base, days=days)
    info = load_infostock_themes(base)
    grp = load_heatmap_groups(base)

    entries = []
    info_to_canon = {}
    for knm in sorted(kw.keys()):
        kcodes = kw[knm]
        im = top_matches(kcodes, info, limit=3)
        gm = top_matches(kcodes, grp, limit=3)
        istatus = _classify(im, use_jaccard=True)
        gstatus = _classify(gm, use_jaccard=False)
        canon = im[0]["name"] if istatus == "same" else knm
        if istatus == "same":
            info_to_canon.setdefault(im[0]["name"], canon)
        entries.append({
            "canon": canon,
            "kiwoom": knm,
            "kiwoom_n": len(kcodes),
            "info_status": istatus,
            "info_top": im,
            "group_status": gstatus,
            "group_top": gm,
        })

    # 요약
    same_n = sum(1 for e in entries if e["info_status"] == "same")
    near_n = sum(1 for e in entries if e["info_status"] == "near")
    none_n = sum(1 for e in entries if e["info_status"] == "none")
    grp_same_n = sum(1 for e in entries if e["group_status"] == "same")
    grp_near_n = sum(1 for e in entries if e["group_status"] == "near")

    return {
        "meta": {
            "max_ts": max_ts,
            "cutoff": cutoff,
            "days": days,
            "kiwoom_n": len(kw),
            "infostock_n": len(info),
            "group_n": len(grp),
            "info_same": same_n,
            "info_near": near_n,
            "info_none": none_n,
            "group_same": grp_same_n,
            "group_near": grp_near_n,
        },
        "entries": entries,
        "infostock_names": sorted(info.keys()),
        "info_to_canon": info_to_canon,
    }


def match_issue_fragment(frag: str, info_names: list) -> tuple:
    """조각 1개를 인포스탁 이름에 연결: (matched_name_or_None, how)."""
    fn = _norm_name(frag)
    if not fn:
        return None, ""
    fp = _norm_name(_strip_paren(frag))

    by_exact = {_norm_name(nm): nm for nm in info_names}
    if fn in by_exact:
        return by_exact[fn], "exact"
    if fn in ISSUE_ALIASES and ISSUE_ALIASES[fn] in info_names:
        return ISSUE_ALIASES[fn], "alias"

    by_noparen = {}
    for nm in info_names:
        np = _norm_name(_strip_paren(nm))
        if np:
            by_noparen.setdefault(np, nm)
    if fp and fp in by_noparen:
        return by_noparen[fp], "noparen"

    # 포함 관계 (최장 일치 우선 — 짧은 단어 오매칭 방지)
    cands = []
    for nm in info_names:
        nn = _norm_name(nm)
        np = _norm_name(_strip_paren(nm))
        if len(np) >= 2 and fp and (np in fp or fp in np):
            cands.append((min(len(np), len(fp)), -abs(len(np) - len(fp)), nm))
        elif len(nn) >= 2 and (nn in fn or fn in nn):
            cands.append((min(len(nn), len(fn)), -abs(len(nn) - len(fn)), nm))
    if cands:
        cands.sort(key=lambda x: (-x[0], -x[1], x[2]))
        return cands[0][2], "contains"
    return None, ""


def analyze_theme_issues(base: str, info_names: list, info_to_canon: dict, month: str = None) -> dict:
    rows = load_theme_issues(base, month=month)
    # 괄호 없는 원문 이름 매칭용(조선/ 조선기자재 같은 이름 대응)
    sorted_info = sorted(info_names, key=lambda s: -len(_norm_name(s)))

    matched_frags = 0
    total_frags = 0
    unmatched = collections.Counter()
    how_counts = collections.Counter()
    canon_stats = {}

    for dt, _, theme_raw, direction, head in rows:
        raw = str(theme_raw or "").strip()
        if not raw:
            continue
        # ① 원문에 그대로 들어간 인포스탁 이름 중 슬래시가 포함된 이름은 먼저 분리
        frags = _split_outside_parens(raw)
        # ② 만약 전체 원문이 정확히 인포스탁 이름과 같으면 1개로 취급
        if _norm_name(raw) in {_norm_name(x) for x in sorted_info}:
            frags = [raw]

        seen_in_issue = set()
        for fr in frags:
            total_frags += 1
            m, how = match_issue_fragment(fr, info_names)
            if m:
                matched_frags += 1
                how_counts[how] += 1
                canon = info_to_canon.get(m, m)
                if canon not in seen_in_issue:
                    seen_in_issue.add(canon)
                    st = canon_stats.setdefault(canon, {"count": 0, "up": 0, "down": 0, "sample_head": "", "last_date": ""})
                    st["count"] += 1
                    if direction == "상승":
                        st["up"] += 1
                    elif direction == "하락":
                        st["down"] += 1
                    st["last_date"] = dt
                    if not st["sample_head"] and head:
                        st["sample_head"] = str(head)[:60]
            else:
                unmatched[fr] += 1

    top10 = sorted(canon_stats.items(), key=lambda kv: (-kv[1]["count"], -kv[1]["up"], kv[0]))[:10]
    return {
        "issues_n": len(rows),
        "month": month or "전체",
        "total_frags": total_frags,
        "matched_frags": matched_frags,
        "how": dict(how_counts),
        "top10": [{"name": k, **v} for k, v in top10],
        "unmatched": [{"frag": k, "count": v} for k, v in unmatched.most_common()],
    }


def _fmt_matches(ms: list, limit: int = 3) -> str:
    if not ms:
        return "—"
    return " · ".join(f"{m['name']}({m['overlap']:.2f}/{m['jaccard']:.2f})" for m in ms[:limit])


def daily_theme_digest(base: str, day: str = None, d: dict = None, limit: int = 12) -> dict:
    """하루 테마 한 줄 요약: 키움 마감 등락·거래대금 + 그날 테마 이유(헤드라인) + 특징주 수."""
    if d is None:
        d = build_dictionary(base)
    kw_to_canon = {e["kiwoom"]: e["canon"] for e in d["entries"]}
    kw_to_codes = load_kiwoom_themes(base, days=30)[0]
    info_names = d["infostock_names"]
    info_to_canon = d["info_to_canon"]

    sm = _ro(os.path.join(base, "intelligence", "sector_monitor.db"))
    rows_sf = []
    if sm:
        try:
            if not day:
                mx = sm.execute("SELECT MAX(substr(ts,1,10)) FROM sector_flow").fetchone()[0]
                day = mx or datetime.date.today().isoformat()
            last_ts = sm.execute(
                "SELECT MAX(ts) FROM sector_flow WHERE substr(ts,1,10)=?", (day,)
            ).fetchone()[0]
            if last_ts:
                rows_sf = sm.execute(
                    "SELECT theme_nm, flu_rt, rising_num, total_num, trde_amt "
                    "FROM sector_flow WHERE ts=? ORDER BY flu_rt DESC",
                    (last_ts,),
                ).fetchall()
        except sqlite3.Error:
            pass
        finally:
            sm.close()
    day = day or datetime.date.today().isoformat()

    # 그날 특징주 코드 집합
    feat_codes = set()
    nl = _ro(os.path.join(base, "intelligence", "news_ledger.db"))
    issues_by_canon = {}
    if nl:
        try:
            feat_codes = {
                _norm_code(r[0])
                for r in nl.execute("SELECT code FROM manual_feature WHERE date=?", (day,))
                if r[0]
            }
            for _, _, theme_raw, direction, head in nl.execute(
                "SELECT date, session, theme, direction, head FROM theme_issue WHERE date=?", (day,)
            ).fetchall():
                for fr in _split_outside_parens(str(theme_raw or "")):
                    m, _ = match_issue_fragment(fr, info_names)
                    if m:
                        cn = info_to_canon.get(m, m)
                        issues_by_canon.setdefault(cn, f"[{direction}] {str(head or '')[:46]}")
        except sqlite3.Error:
            pass
        finally:
            nl.close()

    digest = []
    for knm, flu, up_n, tot_n, amt in rows_sf[:limit]:
        cn = kw_to_canon.get(knm, knm)
        kcodes = kw_to_codes.get(knm, set())
        f_cnt = len(kcodes & feat_codes)
        digest.append({
            "canon": cn,
            "kiwoom": knm,
            "flu_rt": round(float(flu or 0.0), 2),
            "rising": f"{up_n}/{tot_n}",
            "amt_b": round(float(amt or 0.0), 0),
            "feat_cnt": f_cnt,
            "reason": issues_by_canon.get(cn, ""),
        })
    return {"date": day, "total_feat": len(feat_codes), "rows": digest}


def render_markdown(d: dict, issue_res: dict, digest: dict = None) -> str:
    m = d["meta"]
    entries = d["entries"]
    same_list = [e for e in entries if e["info_status"] == "same"]
    near_list = [e for e in entries if e["info_status"] == "near"]
    none_list = [e for e in entries if e["info_status"] == "none"]
    rate = (issue_res["matched_frags"] / issue_res["total_frags"] * 100.0) if issue_res["total_frags"] else 0.0

    lines = [
        "# 🧭 테마 이름 사전 초안 (키움 · 인포스탁 · 관심그룹 · 테마 이유)",
        "",
        f"- **생성:** `scripts/theme_dict.py` (AI 0 · 읽기 전용) · **시각:** `{datetime.datetime.now().strftime('%Y-%m-%d %H:%M KST')}`",
        f"- **키움 출처:** `{m['cutoff']}` · 최신 `{m['max_ts'][:16]}`",
        "",
        "## 요약",
        "",
        f"| 항목 | 수 | 비고 |",
        "|---|---:|---|",
        f"| 키움 테마 수 | {m['kiwoom_n']}개 | {m['cutoff']} |",
        f"| 인포스탁 테마 수 (`infostock_theme`) | {m['infostock_n']}개 | `infostock_member` 기준 |",
        f"| 관심그룹 수 (`kr_heatmap_groups.json`) | {m['group_n']}개 | `groups` |",
        f"| **키움↔인포스탁 같은 테마 (`≥0.50`)** | **{m['info_same']}개** | 대표 이름 = 인포스탁 |",
        f"| 키움↔인포스탁 가까운 테마 (`0.30~0.50`) | {m['info_near']}개 | 수동 확인 후보 |",
        f"| 키움↔인포스탁 짝 없음 (`<0.30`) | {m['info_none']}개 | 별칭/제외 검토 |",
        f"| 키움↔관심그룹 같은/가까운 테마 | {m['group_same']} / {m['group_near']}개 | 겹침 `≥0.50` / `0.30~0.50` |",
        f"| **테마 이유 장부 연결 ({issue_res['month']}, {issue_res['issues_n']}건)** | **{issue_res['matched_frags']}/{issue_res['total_frags']}조각 ({rate:.1f}%)** | {issue_res['how']} |",
        "",
        "> **⚠️ 초안 활용 메모(거대 테마 왜곡):** 겹침 점수(`교집합/작은 쪽`)는 `전기차·밸류업·음식료업종·고령화 사회`처럼 종목이 수십~백 개씩 든 거대 테마가 우연히 `1.00`을 받기 쉬워요(예: `2차전지_완제품(3)` → 자카드 `0.03`인 `전기차`가 `0.50`인 `2차전지(생산)`보다 앞). **2차 5번 실전 매핑 시엔 `자카드 ≥ 0.10`을 함께 보거나 거대 테마(예: 종목 60개↑·밸류업)를 후순위로 두면 정확도가 확 올라가요!**",
        "",
        "## ① 같은 테마 짝 (`overlap ≥ 0.50`, 대표 이름 = 인포스탁)",
        "",
        "| 대표 이름 | 키움 (종목 수) | 인포스탁 상위 3 (겹침/자카드) | 관심그룹 상위 1 (겹침/자카드) |",
        "|---|---|---|---|",
    ]
    for e in same_list:
        g1 = _fmt_matches(e["group_top"], 1) if e["group_status"] in ("same", "near") else "—"
        lines.append(f"| **{e['canon']}** | {e['kiwoom']} ({e['kiwoom_n']}) | {_fmt_matches(e['info_top'], 3)} | {g1} |")

    lines += [
        "",
        "## ② 애매한 것 — 가까운 테마 (`0.30 ≤ overlap < 0.50`)",
        "",
        "| 키움 (종목 수) | 인포스탁 후보 상위 3 (겹침/자카드) | 관심그룹 후보 |",
        "|---|---|---|",
    ]
    for e in near_list:
        lines.append(f"| {e['kiwoom']} ({e['kiwoom_n']}) | {_fmt_matches(e['info_top'], 3)} | {_fmt_matches(e['group_top'], 1)} |")
    if not near_list:
        lines.append("| (없음) | — | — |")

    lines += [
        "",
        "## ③ 짝 없는 것 (`overlap < 0.30`)",
        "",
        "| 키움 (종목 수) | 가장 가까운 인포스탁 참고 | 관심그룹 참고 |",
        "|---|---|---|",
    ]
    for e in none_list:
        lines.append(f"| {e['kiwoom']} ({e['kiwoom_n']}) | {_fmt_matches(e['info_top'], 2)} | {_fmt_matches(e['group_top'], 1)} |")
    if not none_list:
        lines.append("| (없음) | — | — |")

    lines += [
        "",
        f"## ④ {issue_res['month']} 테마 이유 상위 10 (대표 이름 기준, 총 {issue_res['issues_n']}건)",
        "",
        "| 순위 | 대표 이름 | 건수 | 상승/하락 | 대표 헤드라인 |",
        "|---:|---|---:|---|---|",
    ]
    for idx, t in enumerate(issue_res["top10"], 1):
        lines.append(f"| {idx} | **{t['name']}** | {t['count']}건 | {t['up']}/{t['down']} | {t['sample_head']} |")

    lines += [
        "",
        f"## ⑤ 테마 이유 장부 못 맞춘 조각 ({len(issue_res['unmatched'])}종)",
        "",
        "| 조각 이름 | 횟수 |",
        "|---|---:|",
    ]
    for u in issue_res["unmatched"]:
        lines.append(f"| {u['frag']} | {u['count']} |")
    if not issue_res["unmatched"]:
        lines.append("| (전부 매칭!) | 0 |")

    if digest and digest.get("rows"):
        lines += [
            "",
            f"## ⑥ 하루 테마 한 줄 요약 샘플 (`{digest['date']}` 마감 · 특징주 총 {digest['total_feat']}종목)",
            "",
            "| 대표 이름 (키움) | 등락 | 상승/전체 | 대금(억) | 특징주 | 그날 이유 |",
            "|---|---:|---:|---:|---:|---|",
        ]
        for r in digest["rows"]:
            lines.append(
                f"| **{r['canon']}** ({r['kiwoom']}) | {r['flu_rt']:+.2f}% | {r['rising']} | {r['amt_b']:,.0f} | {r['feat_cnt']}개 | {r['reason'] or '—'} |"
            )
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="테마 이름 사전 초안 생성기 (AI 0 · 읽기 전용)")
    ap.add_argument("--base", default=DEFAULT_BASE, help="stock_bot 루트 경로 (읽기 전용)")
    ap.add_argument("--days", type=int, default=30, help="키움 stock_momentum 최근 일수")
    ap.add_argument("--month", default="2026-12", help="테마 이유 집계 월 (YYYY-MM 또는 all)")
    ap.add_argument("--digest-day", help="하루 테마 한 줄 요약 날짜 (생략 시 최신)")
    ap.add_argument("--out", help="마크다운 저장 경로")
    ap.add_argument("--json", dest="json_out", help="사전 JSON 저장 경로")
    args = ap.parse_args(argv)

    month = None if args.month == "all" else args.month
    d = build_dictionary(args.base, days=args.days)
    issue_res = analyze_theme_issues(args.base, d["infostock_names"], d["info_to_canon"], month=month)
    digest = daily_theme_digest(args.base, day=args.digest_day, d=d)
    md = render_markdown(d, issue_res, digest=digest)

    if args.out:
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(md)
        print(f"✅ 테마 이름 사전 저장: {args.out}")
    else:
        print(md)
    if args.json_out:
        os.makedirs(os.path.dirname(os.path.abspath(args.json_out)), exist_ok=True)
        with open(args.json_out, "w", encoding="utf-8") as f:
            json.dump({"dict": d, "issues": issue_res}, f, ensure_ascii=False, indent=2)
        print(f"✅ 테마 이름 사전 JSON 저장: {args.json_out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
