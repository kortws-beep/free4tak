"""
stock_report.py — 🧾 종목 객관 평가서 (2026-12-15, 대장)
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
대장: "종목은 넘쳐나지만 우리가 그것을 믿어야 하는 이유를 만드는 작업 — 큰 증권사의 종목별 평가에 우리가 만든 3축(💎 3눈금)을
       반영해서 객관화. 내 키움 거래도, 봇들 거래도 그만큼 중요하니까 검증되면 봇에도."
  증권사 평가(한투: 커버 증권사 수·의견·최근 목표가·흐름·올해/내년 추정 이익) + 우리 💎 3눈금(① 영업이익 ② S-RIM)
  → '✅ 믿을 이유 / ⚠️ 조심할 이유' 목록 + '증권사와 우리 눈금이 한 방향인가'.
  점수 하나로 고르는 게 아니라 사고팔 때 읽는 근거. 매매엔 안 씀(검증 뒤 대장 OK로 봇에).
데이터: intelligence/broker_view.py summary · fair_value 줄.
"""


def _pct(a, b):
    return (a / b - 1) * 100 if a and b else None


def build(code: str, fv: dict = None, bv: dict = None, day: str = None) -> dict:
    """→ {good: [..], warn: [..], info: [..], agree: '…', bv: 증권사 요약(목록 포함)}"""
    import broker_view
    bv = bv if bv is not None else broker_view.summary(code, day)
    fv = fv or {}
    good, warn, info = [], [], []
    price = fv.get("price")
    n = bv.get("n", 0)
    # ── 증권사 평가 ──
    if n:
        dist = " · ".join(x for x in (f"매수 {bv.get('buy', 0)}" if bv.get("buy") else "", f"중립 {bv.get('hold', 0)}" if bv.get("hold") else "",
                                       f"매도 {bv.get('sell', 0)}" if bv.get("sell") else "",
                                       f"의견 없음 {bv.get('unrated', 0)}" if bv.get("unrated") else "") if x)
        (good if n >= 3 and bv.get("buy", 0) >= n * 0.7 else info).append(f"증권사 {n}곳이 봄(최근 6개월) — {dist}")
        g = _pct(bv.get("avg"), price)
        avg3, gap3 = bv.get("avg3"), bv.get("gap3")
        if g is not None:
            t = f"최근 목표가 평균 {bv['avg']:,}원({g:+.0f}%, {bv['lo']:,}~{bv['hi']:,})"
            if avg3:
                t += f" · 최근 3곳 평균 {avg3:,}원"
            (good if g >= 20 else (warn if g <= 5 else info)).append(t)
        if avg3 and gap3 is not None and gap3 <= -15:
            warn.append(f"⚠️ 목표가 하향 중 — 최근 3곳 평균({avg3:,}원)이 180일 평균보다 {gap3:+.0f}% 낮음(옛 눈높이 섞임)")
        elif avg3 and gap3 is not None and gap3 >= 15:
            info.append(f"📈 최근 목표가 빠르게 상향 중 — 최근 3곳 평균({avg3:,}원)이 180일 평균보다 {gap3:+.0f}% 높음")
        if bv.get("crowded"):
            warn.append(f"한 달 새 목표가 상향 {bv['up30']}곳 몰림(그 전 달에도) — 이미 늦었을 수 있음(1차 검증: 이런 때 20일 뒤 평균 -9%)")
        elif bv.get("dn30", 0) >= 2:
            warn.append(f"한 달 새 목표가 하향 {bv['dn30']}곳")
        elif bv.get("up30", 0) >= 1 and bv.get("dn30", 0) == 0:
            info.append(f"한 달 새 목표가 상향 {bv['up30']}곳(상향은 주가 뒤에 따라 나오는 편 — 단독 근거로는 약함)")
    else:
        info.append("증권사 평가 없음(커버 밖) — 우리 눈금·재료·수급으로만 판단")
    # ── 실적(올해·내년 추정) ──
    t, nx = bv.get("op_this_e"), bv.get("op_next_e")
    if t and nx and t > 0:
        gr = _pct(nx, t)
        lab = (bv.get("next_label") or "내년").replace(".12E", "")
        if gr >= 10:
            good.append(f"{lab} 영업이익 추정 {gr:+.0f}%(증권사) — 이익이 더 커지는 길목")
        elif gr <= -10:
            warn.append(f"🔻 {lab} 영업이익 추정 {gr:+.0f}% — 피크아웃 주의")
    yoy = fv.get("op_yoy")
    if yoy is not None and yoy > 100:
        if t and nx and nx >= t:
            info.append(f"🔺 올해 이익 {yoy:+.0f}% 급증 — 다만 내년도 더 커지는 추정(꼭지 아닐 수 있음)")
        else:
            warn.append(f"🔺 올해 이익 {yoy:+.0f}% 급증 — 사이클 꼭지일 땐 싸 보임(주의)")
    elif yoy is not None and yoy < -10:
        warn.append(f"📉 이익 {yoy:+.0f}%(감익)")
    # ── 우리 눈금(평균 대비) ──
    for key, nm in (("op", "우리 ① 영업이익 기준"), ("srim", "우리 ② 자산+초과이익(S-RIM) 기준")):
        r = fv.get(f"rel_{key}")
        if r is None:
            continue
        if r >= 20:
            good.append(f"{nm} 평균보다 {r:+.0f}%p 쌈")
        elif r <= -20:
            warn.append(f"{nm} 평균보다 {r:+.0f}%p 비쌈")
    if "부채" in (fv.get("flags") or ""):
        warn.append(f"⚠️ 부채비율 {fv.get('debt_ratio') or 0:.0f}%")
    # ── 한 방향인가 ──
    dirs = {}
    g = _pct(bv.get("avg"), price) if n else None
    if g is not None:
        dirs["증권사"] = 1 if g >= 20 else (-1 if g <= 5 else 0)
    for key, nm in (("op", "①"), ("srim", "②")):
        r = fv.get(f"rel_{key}")
        if r is not None:
            dirs[nm] = 1 if r >= 15 else (-1 if r <= -15 else 0)
    ups, dns = [k for k, v in dirs.items() if v > 0], [k for k, v in dirs.items() if v < 0]
    if len(dirs) >= 2 and len(ups) == len(dirs):
        agree = f"✅ {'·'.join(dirs)} 모두 '싸다' 쪽 — 믿을 근거가 겹침"
    elif len(dirs) >= 2 and len(dns) == len(dirs):
        agree = f"⚠️ {'·'.join(dirs)} 모두 '비싸다' 쪽"
    elif ups and dns:
        agree = f"⚠️ 엇갈림 — 싸다: {'·'.join(ups)} / 비싸다: {'·'.join(dns)}"
    else:
        agree = "· 뚜렷한 쏠림 없음" if dirs else ""
    # ── 🧲 수급 연속성(★ 12-17 대장 "3축에 이어 수급의 연속성도" · 김태성 "이익 증가 OR 기관·외국인 수급 연속성") ──
    #   키움 통합(KRX+NXT) 기관·외국인 — ✅/⚠️ 판정은 안건 19 ⑤ 수급 검증 뒤, 지금은 정보로만
    try:
        import kiwoom_flow
        shares = (fv.get("mkt_cap") * 1e8 / price) if fv.get("mkt_cap") and price else None
        fl = kiwoom_flow.line(kiwoom_flow.stats(code, day, shares=shares))
        if fl:
            info.append(fl)
    except Exception:
        pass
    return {"good": good, "warn": warn, "info": info, "agree": agree,
            "bv": {k: v for k, v in bv.items() if k != "brokers"}, "brokers": (bv.get("brokers") or [])[:12]}
