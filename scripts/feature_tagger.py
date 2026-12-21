"""
feature_tagger.py — 특징주 꼬리표 정밀화 + 관심그룹 밖 단골 종목 편입 제안표 (AI 0 · 읽기 전용)
================================================================================================
2026-12-22 아라 (누리 추천 #3 범위 축소판):
  1) 기존 거친 키워드('투자' 등) 때문에 한화투자증권·NH투자증권·'투자의견'·'설비 투자 없이'까지
     'M&A/투자유치'로 과다 매칭(249건)되던 문제를 해결한다.
  2) LG에너지솔루션 랜섬웨어 피해('사이버 공격')처럼 피해 기사가 '보안/양자'로 잡히던 오탐도 걸러낸다.
  3) 최근 N일 특징주(manual_feature) × 관심그룹(kr_heatmap_groups.json) × 키움 테마(kiwoom_theme_member)를
     대조해 '미편입 단골 종목 편입 제안표'와 위험 신호(거래정지/관리종목/상폐)를 자동 산출한다.
실행:
  venv/bin/python3 scripts/feature_tagger.py --days 90 --out /home/free4tak/다운로드/아라/2026-12-22_아라_특징주꼬리표_관심그룹편입제안.md
"""
import argparse
import collections
import datetime
import json
import os
import re
import sqlite3
import sys

DEFAULT_BASE = "/home/free4tak/k-bot/stock_bot"
NOT_SECTOR = {"isee5", "끼", "v알림"}

# 증권사 이름·리포트 고정 문구·일반 공시 문구 제거용
_BROKER_RE = re.compile(
    r"(?:NH|KB|SK|DB|LS|DS|iM|IBK|BNK|KT|하나|한화|한국|신한|삼성|미래에셋|키움|대신|메리츠|유안타|유진|교보|현대차|하이|다올|이베스트|부국|신영|상상인|케이프|SK증권|한양|리딩|코리안리)"
    r"\s*투자\s*증권"
)
_REPORT_BOILER_RE = re.compile(
    r"(?:▷\s*)?(?:투자의견|투자\s*의견|목표주가|목표가)\s*[:：][^\n▷]*"
)
_SPACE_FIX_RE = re.compile(r"\s+")
_RISK_RE = re.compile(r"매매거래정지|거래정지\s*예고|관리종목|상장폐지|회생절차|감사의견\s*거절|불성실공시|투자경고|투자위험")

# 기존(BEFORE) 비교용 거친 '투자' 규칙
OLD_MA_RE = re.compile(r"M&A|인수|합병|투자|유증|유상증자|CB|전환사채|공개매수|지분")

# 정밀(AFTER) 재료 꼬리표 규칙 — (태그, 정규식, 제외 정규식 or None)
TAG_RULES = [
    ("M&A/투자유치",
     re.compile(r"M&A|인수\s*합병|경영권\s*인수|공개매수|최대주주\s*변경|지분\s*취득|지분\s*매각|유상증자|사모\s*전환사채|전환사채권|신주인수권부사채|투자\s*유치|전략적\s*투자|지분\s*투자|투자사\b|시리즈\s*[ABC]|벤처투자|스팩\s*합병"),
     None),
    ("실적/주주환원",
     re.compile(r"실적\s*개선|어닝\s*서프라이즈|흑자\s*전환|턴어라운드|영업이익\s*\+|매출액\s*증가|사상\s*최대|역대\s*최대|자사주\s*취득|자사주\s*소각|자기주식|현금\s*배당|결산\s*배당|시가배당|기업가치\s*제고|밸류업|무상증자"),
     None),
    ("수주/공급계약",
     re.compile(r"공급\s*계약|장기\s*공급|수주\s*소식|대규모\s*수주|납품\s*계약|양산\s*공급|벤더\s*등록|초도\s*공급|단일판매"),
     None),
    ("AI/데이터센터",
     re.compile(r"데이터\s*센터|생성형\s*AI|온톨로지\s*AI|AI\s*반도체|AI\s*신약|AI\s*에이전트|AI\s*인프라|AI\s*플랫폼|AX\(|인공지능\s*\(AI\)|LLM|GPU|NPU|클라우드\s*AI"),
     None),
    ("반도체/HBM",
     re.compile(r"반도체|HBM|파운드리|웨이퍼|CXL|유리기판|소부장|노광|식각|세정\s*소재|패키징|후공정|DDR5|SSD\s*컨트롤러|메모리\s*공급"),
     None),
    ("보안/양자",
     re.compile(r"양자\s*내성|PQC|양자\s*암호|양자\s*컴퓨팅|정보\s*보안|사이버\s*보안|보안\s*솔루션|보안\s*시장|보안형\s*AI|오펜시브\s*보안|SSL\s*복호화|해킹\s*방어|보안\s*투자\s*확대"),
     re.compile(r"영업정지|전\s*글로벌\s*생산시설|가동\s*중단|가동\s*재개")),
    ("바이오/신약",
     re.compile(r"신약|임상\s*[123]상|FDA|식약처|기술\s*이전|라이선스\s*아웃|ADC|비만\s*치료|면역\s*항암|유전자\s*치료|의료\s*AI|의료\s*기기|비대면\s*진료|원격\s*진료|JP\s*모건|헬스케어\s*컨퍼런스|재생의료"),
     None),
    ("로봇/피지컬AI",
     re.compile(r"휴머노이드|로봇|피지컬\s*AI|Physical\s*AI|로보틱스|자율\s*주행|감속기|액추에이터|스마트팩토리|이송\s*로봇"),
     None),
    ("조선/방산",
     re.compile(r"조선|구축함|잠수함|함정|LNG\s*선|방산|방위\s*산업|국방비|전투기|미사일|탄약|자주포|수출\s*계약.*방위"),
     None),
    ("원전/전력",
     re.compile(r"원전|원자력|SMR|소형\s*모듈|변압기|전력망|초고압|전선|연료전지|SOFC|PAFC|ESS|에너지\s*저장|태양광|폴리실리콘"),
     None),
    ("2차전지",
     re.compile(r"2차전지|이차전지|양극재|음극재|전해질|분리막|전고체|배터리\s*셀|리튬|폐배터리"),
     None),
    ("화장품/소비",
     re.compile(r"K-?\s*뷰티|화장품|색조|기초\s*화장|ODM|더마|면세점|인바운드|방한\s*객|여행\s*수요"),
     None),
    ("자동차/자율주행",
     re.compile(r"자율\s*주행|자동차\s*전장|PBV|전기차\s*출시|모빌리티|현대차\s*그룹.*로봇|완성차|타이어|기어\s*제조"),
     None),
    ("우주/항공",
     re.compile(r"우주|위성|발사체|스페이스X|누리호|항공우주|드론|UAM|도심항공"),
     None),
]

TAG_TO_GROUP = {
    "AI/데이터센터": "AI·소프트웨어(신설 검토)",
    "반도체/HBM": "반도체_소재부품 / HBM패키징",
    "보안/양자": "보안",
    "바이오/신약": "바이오_신약 / 미용의료기기",
    "로봇/피지컬AI": "로봇_피지컬AI자동화",
    "조선/방산": "조선 / 방산",
    "원전/전력": "원전_기자재 / 전력_변압기",
    "2차전지": "2차전지_셀양극재",
    "화장품/소비": "화장품",
    "자동차/자율주행": "자동차_부품",
    "우주/항공": "우주",
}


def _ro(path: str):
    if not path or not os.path.exists(path) or os.path.getsize(path) == 0:
        return None
    return sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=10)


def split_reason(text: str) -> tuple:
    """(핵심 제목, 본문) 분리."""
    s = str(text or "").strip()
    if "▷" in s:
        head, body = s.split("▷", 1)
        return head.strip(), body.strip()
    return s, ""


def clean_reason(text: str) -> str:
    """증권사명·투자의견·목표주가 고정 문구를 걷어내고 공백을 정돈한다."""
    s = str(text or "")
    s = _BROKER_RE.sub(" ", s)
    s = _REPORT_BOILER_RE.sub(" ", s)
    # '대규모 투자 없이', '설비 투자 없이' 같은 부정/일반 서술어 제거
    s = re.sub(r"(?:대규모|추가|별도|설비|중장기적인?)\s*투자(?:\s*없이|\s*부담|\s*확대|\s*가\s*필요)", " ", s)
    # 줄바꿈 사이 끊긴 한글 단어 일부 복원('양 자내성암호' → '양자내성암호', '투 자증권')
    s = re.sub(r"양\s+자", "양자", s)
    s = re.sub(r"투\s+자", "투자", s)
    return _SPACE_FIX_RE.sub(" ", s).strip()


def tag_reason(text: str) -> list:
    """정밀 규칙으로 재료 꼬리표 목록 반환(중복 제거)."""
    raw = str(text or "")
    cleaned = clean_reason(raw)
    head, _ = split_reason(raw)
    head_c = clean_reason(head)
    tags = []
    for tag, pat, excl in TAG_RULES:
        if pat.search(cleaned):
            if excl and excl.search(head_c):
                continue
            tags.append(tag)
    return tags


def is_risk_stock(text: str) -> bool:
    return bool(_RISK_RE.search(str(text or "")))


def load_heatmap_groups(base: str) -> dict:
    p = os.path.join(base, "intelligence", "kr_heatmap_groups.json")
    if not os.path.exists(p):
        return {}
    with open(p, encoding="utf-8") as f:
        data = json.load(f)
    if isinstance(data, dict) and isinstance(data.get("groups"), dict):
        data = data["groups"]
    out = {}
    for gnm, members in (data or {}).items():
        if str(gnm).strip().lower() in NOT_SECTOR:
            continue
        pairs = []
        if isinstance(members, list):
            for it in members:
                if isinstance(it, (list, tuple)) and len(it) >= 2:
                    pairs.append((str(it[0]).strip(), str(it[1]).strip()))
                elif isinstance(it, dict):
                    pairs.append((str(it.get("code") or "").strip(), str(it.get("name") or "").strip()))
        out[str(gnm).strip()] = pairs
    return out


def load_kiwoom_member_themes(base: str) -> dict:
    """{code: [theme_nm, ...]} — sector_engine.db kiwoom_theme_member 읽기 전용."""
    con = _ro(os.path.join(base, "intelligence", "sector_engine.db"))
    if not con:
        return {}
    try:
        rows = con.execute("SELECT code, theme_nm FROM kiwoom_theme_member ORDER BY theme_nm").fetchall()
        mp = collections.defaultdict(list)
        for code, tnm in rows:
            c, t = str(code or "").strip(), str(tnm or "").strip()
            if c and t and t not in mp[c]:
                mp[c].append(t)
        return dict(mp)
    except sqlite3.Error:
        return {}
    finally:
        con.close()


def analyze(base: str = DEFAULT_BASE, days: int = 90, min_count: int = 3) -> dict:
    con = _ro(os.path.join(base, "intelligence", "news_ledger.db"))
    if not con:
        return {"ok": False, "msg": "news_ledger.db 없음"}
    try:
        mx = con.execute("SELECT MAX(date) FROM manual_feature").fetchone()[0]
        if not mx:
            return {"ok": False, "msg": "manual_feature 기록 없음"}
        cutoff = (datetime.date.fromisoformat(mx) - datetime.timedelta(days=days)).isoformat()
        rows = con.execute(
            "SELECT date, name, code, reason FROM manual_feature WHERE date >= ? ORDER BY date DESC",
            (cutoff,),
        ).fetchall()
    finally:
        con.close()

    groups = load_heatmap_groups(base)
    kw_themes = load_kiwoom_member_themes(base)
    code_to_groups = collections.defaultdict(list)
    name_to_groups = collections.defaultdict(list)
    for gnm, pairs in groups.items():
        for code, nm in pairs:
            if code:
                code_to_groups[code].append(gnm)
            if nm:
                name_to_groups[nm].append(gnm)

    old_ma_cnt = 0
    tag_counts = collections.Counter()
    false_pos_samples = []
    stock_stat = {}

    for d, nm, code, reason in rows:
        r_str = str(reason or "")
        nm_s = str(nm or "").strip()
        cd_s = str(code or "").strip()
        key = (cd_s, nm_s)
        tags = tag_reason(r_str)
        old_hit = bool(OLD_MA_RE.search(r_str))
        new_hit = "M&A/투자유치" in tags
        if old_hit:
            old_ma_cnt += 1
        if old_hit and not new_hit and len(false_pos_samples) < 8:
            head, _ = split_reason(r_str)
            false_pos_samples.append({"date": d, "name": nm_s, "head": head[:80]})
        for t in tags:
            tag_counts[t] += 1

        st_item = stock_stat.setdefault(key, {
            "code": cd_s, "name": nm_s, "count": 0,
            "tags": collections.Counter(), "risk": False,
            "last_date": d, "last_head": split_reason(r_str)[0][:70],
            "groups": sorted(set(code_to_groups.get(cd_s, []) + name_to_groups.get(nm_s, []))),
            "kw_themes": kw_themes.get(cd_s, [])[:3],
        })
        st_item["count"] += 1
        for t in tags:
            st_item["tags"][t] += 1
        if is_risk_stock(r_str):
            st_item["risk"] = True

    def _fmt(item):
        top_tags = [(t, cnt) for t, cnt in item["tags"].most_common(3)]
        suggest = ""
        for t, _ in top_tags:
            if t in TAG_TO_GROUP:
                suggest = TAG_TO_GROUP[t]
                break
        if not suggest and item["kw_themes"]:
            suggest = f"키움:{item['kw_themes'][0]}"
        return {
            "code": item["code"],
            "name": item["name"],
            "count": item["count"],
            "top_tags": top_tags,
            "risk": item["risk"],
            "groups": item["groups"],
            "kw_themes": item["kw_themes"],
            "suggest_group": suggest or "(수동 확인)",
            "last_date": item["last_date"],
            "last_head": item["last_head"],
        }

    all_ranked = sorted(stock_stat.values(), key=lambda x: (-x["count"], x["risk"], x["name"]))
    unmapped = [_fmt(x) for x in all_ranked if not x["groups"] and x["count"] >= min_count]
    top20 = [_fmt(x) for x in all_ranked[:20]]

    # 그룹 겹침 점검 (new 제외·포함 별도 표기)
    overlaps = []
    gnms = sorted(groups.keys())
    gsets = {g: {c for c, _ in groups[g] if c} for g in gnms}
    for i in range(len(gnms)):
        for j in range(i + 1, len(gnms)):
            a, b = gnms[i], gnms[j]
            sa, sb = gsets[a], gsets[b]
            if not sa or not sb:
                continue
            inter = len(sa & sb)
            ov = inter / min(len(sa), len(sb))
            if ov >= 0.40 and inter >= 2:
                overlaps.append({"a": a, "an": len(sa), "b": b, "bn": len(sb), "inter": inter, "ov": round(ov, 2)})
    overlaps.sort(key=lambda x: (-x["ov"], -x["inter"]))

    return {
        "ok": True,
        "cutoff": cutoff,
        "latest": mx,
        "total_rows": len(rows),
        "total_stocks": len(stock_stat),
        "group_count": len(groups),
        "old_ma_count": old_ma_cnt,
        "new_ma_count": tag_counts.get("M&A/투자유치", 0),
        "false_pos_samples": false_pos_samples,
        "tag_counts": tag_counts.most_common(),
        "top20": top20,
        "unmapped": unmapped,
        "unmapped_clean": [u for u in unmapped if not u["risk"]],
        "unmapped_risk": [u for u in unmapped if u["risk"]],
        "overlaps": overlaps,
        "min_count": min_count,
    }


def render_markdown(res: dict) -> str:
    if not res.get("ok"):
        return f"# 오류: {res.get('msg')}\n"
    diff = res["old_ma_count"] - res["new_ma_count"]
    pct = (diff / res["old_ma_count"] * 100.0) if res["old_ma_count"] else 0.0
    lines = [
        "# 🏷️ 특징주 꼬리표 정밀화 & 관심그룹 편입 제안표 (AI 0)",
        "",
        f"- **생성 시각:** `{datetime.datetime.now().strftime('%Y-%m-%d %H:%M KST')}` · **스크립트:** `scripts/feature_tagger.py` (읽기 전용)",
        f"- **표본:** `manual_feature` (`{res['cutoff']} ~ {res['latest']}`) 총 **{res['total_rows']}건** ({res['total_stocks']}종목) × 관심그룹 **{res['group_count']}개**",
        "",
        "## ① 핵심 개선: `M&A/투자유치` 오탐 제거 (BEFORE vs AFTER)",
        "",
        "| 구분 | 건수 | 비고 |",
        "|---|---:|---|",
        f"| 이전 (거친 `투자` 포함) | **{res['old_ma_count']}건** | 증권사명(`한화·NH투자증권`) · `투자의견` · `설비 투자 없이`까지 잡힘 |",
        f"| **정밀화 이후** | **{res['new_ma_count']}건** | **-{diff}건 ({pct:.1f}% 오탐 제거!)** · 진짜 인수·합병·공개매수·지분투자·CB/유증만 |",
        "",
        "> **추가 오탐 수정:** `보안/양자`에서 피해 기사(`영업정지·가동 중단`) 제외 → `LG에너지솔루션` 랜섬웨어 피해가 `보안/양자`로 찍히던 오탐 제거.",
        "",
        "### 걸러진 오탐 샘플 (일부)",
        "",
        "| 날짜 | 종목 | 제목 |",
        "|---|---|---|",
    ]
    for s in res["false_pos_samples"]:
        lines.append(f"| `{s['date']}` | {s['name']} | {s['head']} |")

    lines += [
        "",
        "## ② 정밀 재료 꼬리표 분포",
        "",
        "| 재료 꼬리표 | 등장 건수 |",
        "|---|---:|",
    ]
    for tg, cnt in res["tag_counts"]:
        lines.append(f"| {tg} | {cnt}건 |")

    lines += [
        "",
        f"## ③ 관심그룹 미편입 단골 종목 편입 제안표 ({res['min_count']}회↑ · 총 {len(res['unmapped'])}종목)",
        "",
        f"- **편입 검토 후보:** **{len(res['unmapped_clean'])}종목** / **⚠️ 위험 신호 제외 권고:** **{len(res['unmapped_risk'])}종목**",
        "",
        "| 구분 | 종목(코드) | 횟수 | 정밀 재료 꼬리표 | 키움 테마 (`ka90002`) | 추천 관심그룹 | 최근 제목 (`날짜`) |",
        "|---|---|---:|---|---|---|---|",
    ]
    for u in res["unmapped"]:
        flag = "⚠️ 주의" if u["risk"] else "✅ 후보"
        tstr = ", ".join(f"{t}({c})" for t, c in u["top_tags"]) or "—"
        kstr = ", ".join(u["kw_themes"][:2]) or "—"
        lines.append(
            f"| {flag} | **{u['name']}** (`{u['code']}`) | {u['count']}회 | {tstr} | {kstr} | {u['suggest_group']} | {u['last_head']} (`{u['last_date']}`) |"
        )

    lines += [
        "",
        "## ④ 관심그룹 겹침 높은 쌍 (`overlap ≥ 0.40`)",
        "",
        "| 그룹 A (종목수) | 그룹 B (종목수) | 교집합 | 겹침 비율 |",
        "|---|---|---:|---:|",
    ]
    for o in res["overlaps"]:
        lines.append(f"| {o['a']} ({o['an']}) | {o['b']} ({o['bn']}) | {o['inter']}개 | {o['ov']:.2f} |")
    if not res["overlaps"]:
        lines.append("| (없음) | — | — | — |")

    lines += [
        "",
        "## ⑤ [누리 2차 검토용 설계 메모] `sector_monitor` 하락 테마 저장 *(코드 미수정)*",
        "",
        "- **핵심 발견:** `core/kiwoom_api.py:282-284`의 `get_theme_top()`은 이미 `ka90001` 호출 1번으로 **전체 테마 목록(`thema_grp`)을 받아온 뒤** `items[:top_n]`으로 잘라서 버리고 있어요!",
        "- **왜 분리 저장이 좋은가:** 기존 `sector_flow`(상위 10개)에 하락 테마를 섞으면 `sbot`·바톤터치(`detect_baton_touch`)·`trde_amt` 흐름·KIS 시세 호출량이 바뀔 수 있어요.",
        "- **추천 최소 변경안 (2차 검토용):**",
        "  1. `core/kiwoom_api.py`에 기존 `get_theme_top`은 그대로 두고 `get_theme_snapshot()`(또는 `return_all=True`) 추가 → **키움 API 추가 호출 0회, KIS 추가 호출 0회**.",
        "  2. `intelligence/sector_monitor.db`에 가벼운 표 `sector_close_all(date, ts, theme_cd, theme_nm, flu_rt, rising_num, total_num)` 신설 → 장 마감(`15:25~15:35`) 또는 5분 주기로 전체(또는 상위 10 + 하위 10) **등락 숫자만** 저장(하루 ~150행, 연 4만 행 미만).",
        "  3. `interface/theme_view.py`의 `_load_bottom_themes()`가 `sector_close_all`이 있으면 거기서 음수(`flu_rt < 0`) 하위 5개를 바로 읽고, 없으면 기존 `sector_flow` 폴백.",
        "",
    ]
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="특징주 꼬리표 정밀화 & 편입 제안표 (AI 0 · 읽기 전용)")
    ap.add_argument("--base", default=DEFAULT_BASE)
    ap.add_argument("--days", type=int, default=90)
    ap.add_argument("--min-count", type=int, default=3)
    ap.add_argument("--out", help="마크다운 리포트 저장 경로")
    args = ap.parse_args(argv)

    res = analyze(base=args.base, days=args.days, min_count=args.min_count)
    md = render_markdown(res)
    if args.out:
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(md)
        print(f"✅ 특징주 정밀 리포트 저장: {args.out}")
        print(f"   M&A/투자유치: {res['old_ma_count']} → {res['new_ma_count']} / 미편입 단골: {len(res['unmapped'])} (위험 {len(res['unmapped_risk'])})")
    else:
        print(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
