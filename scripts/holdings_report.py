"""
holdings_report.py — 대장 키움 보유 종목 분석(💎 3눈금·🧾 평가서·🧲 키움 통합 수급·📰 특징주·평가손익) (2026-12-17, 대장)
대장 "키움에 보유한 종목들만 대상으로 우리 종목분석을 투입해 보여 줘 — 시스템 반영 말고 실제 내용만" → "저장해 두었다가 가끔 봐야지".
조회·계산만(우리 DB엔 안 씀, 수급은 임시 파일). 결과 JSON = scripts/holdings_report.json(git 제외) → 누리가 표로 정리.
⚠️ 대장 보유 정보 — 손님 화면·외부 공유 금지. 실행: venv/bin/python3 scripts/holdings_report.py
"""
import os, sys, json, sqlite3, datetime, time
B='/home/free4tak/k-bot/stock_bot'
for d in ("core","intelligence","lina_bot"): sys.path.insert(0, os.path.join(B,d))
os.chdir(os.path.join(B,"lina_bot")); import backfill_investor as _b
from kiwoom_api import KiwoomAPI
import kiwoom_auto_register as kar, fair_value as FV, broker_view as BV, stock_report as SR, kiwoom_flow as KF
day = datetime.date.today().isoformat()
h = KiwoomAPI().holdings() or {}
fvc = sqlite3.connect(f"file:{B}/intelligence/fair_value.db?mode=ro", uri=True)
gm, bias = FV._latest_gm(fvc), FV._latest_bias(fvc)
memb = FV._membership(FV._groups())
saved = FV.many(list(h), day)
tmp = "/tmp/holdings_report_flow.db"
if os.path.exists(tmp): os.remove(tmp)
tok = KiwoomAPI().get_token()
nl = sqlite3.connect(f"file:{B}/intelligence/news_ledger.db?mode=ro", uri=True)
out = []
for code, v in h.items():
    name = (v.get("name") or "").lstrip("*").strip(); qty = int(v.get("qty") or 0); avg = float(v.get("avg") or 0); cred = int(v.get("credit") or 0)
    px = kar.price_now(code)
    fv = saved.get(code)
    if not fv:
        try:
            p = FV.use_broker_target(code, FV.fetch(code), day)
            fv = FV.apply_bias(FV.evaluate(code, p, memb.get(code, []), gm), bias)
        except Exception as e:
            fv = {"grade": "계산 못 함", "err": str(e)[:60]}
    try:
        KF.save(code, KF.fetch(code, (datetime.date.today()-datetime.timedelta(days=150)).strftime("%Y%m%d"), datetime.date.today().strftime("%Y%m%d"), tok), tmp)
    except Exception as e:
        pass
    time.sleep(0.35)
    shares = (fv.get("mkt_cap") * 1e8 / fv["price"]) if fv.get("mkt_cap") and fv.get("price") else None
    fl = KF.stats(code, db=tmp, shares=shares)
    rep = SR.build(code, fv, None, day)
    rep["info"] = [x for x in rep["info"] if not x.startswith("🧲")]
    feats = nl.execute("select date, substr(reason,1,60) from manual_feature where code=? and date>=? order by date desc", (code, (datetime.date.today()-datetime.timedelta(days=45)).isoformat())).fetchall()
    out.append({"code": code, "name": name, "qty": qty, "avg": round(avg), "px": px, "pct": round((px/avg-1)*100, 1) if px and avg else None,
                "pnl": round(qty*(px-avg)) if px and avg else None, "credit": cred, "grade": fv.get("grade"), "flags": fv.get("flags"),
                "gap_op": fv.get("gap_op"), "gap_srim": fv.get("gap_srim"), "gap_cons": fv.get("gap_cons"), "cons_src": fv.get("cons_src"),
                "op_yoy": fv.get("op_yoy"), "grp": fv.get("grp"), "good": rep["good"], "warn": rep["warn"], "info": rep["info"], "agree": rep["agree"],
                "flow": KF.line(fl), "fs": fl.get("frgn_streak"), "is": fl.get("inst_streak"), "f20": fl.get("frgn20"), "i20": fl.get("inst20"),
                "feats": feats[:3], "nfeat": len(feats)})
json.dump(out, open(os.path.join(B, "scripts", "holdings_report.json"), "w"), ensure_ascii=False, indent=1)
print("종목", len(out))
