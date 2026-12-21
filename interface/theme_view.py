"""
theme_view.py — 🧭 오늘의 테마 (대시보드 /theme, 2026-12-22 아라)
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
`scripts/theme_dict.py`의 `daily_theme_digest()`를 그대로 재사용해,
키움 테마 마감 등락·거래대금 + 인포스탁 대표 이름 + 테마 이유 장부 한 줄 + 특징주 수를
한 화면에 깔끔하게 보여 준다.
  · 시장 정보만 표시(보유 정보 0) → PIN 없이 열람 OK (단, 대장 대시보드에만 — 손님 화면 :5100엔 없음).
  · 5분 캐시(날짜별)로 DB 부담 최소화.
"""
import os
import sqlite3
import sys
import time

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_SCRIPTS = os.path.join(_ROOT, "scripts")
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)

_CACHE = {}
CACHE_TTL = 300


def _ro(path: str):
    if not path or not os.path.exists(path) or os.path.getsize(path) == 0:
        return None
    return sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=5)


def _load_day_issues(base_dir: str, day: str) -> list:
    if not day:
        return []
    con = _ro(os.path.join(base_dir, "intelligence", "news_ledger.db"))
    if not con:
        return []
    try:
        rows = con.execute(
            "SELECT session, theme, direction, head FROM theme_issue "
            "WHERE date=? ORDER BY (direction != '상승'), session, theme",
            (day,),
        ).fetchall()
        return [
            {"session": s or "", "theme": t or "", "direction": dr or "", "head": h or ""}
            for s, t, dr, h in rows
        ]
    except sqlite3.Error:
        return []
    finally:
        con.close()


def _load_bottom_themes(base_dir: str, day: str, canon_map: dict, limit: int = 5) -> list:
    if not day:
        return []
    con = _ro(os.path.join(base_dir, "intelligence", "sector_monitor.db"))
    if not con:
        return []
    try:
        mx = con.execute(
            "SELECT MAX(ts) FROM sector_flow WHERE substr(ts,1,10)=?", (day,)
        ).fetchone()
        if not mx or not mx[0]:
            return []
        rows = con.execute(
            "SELECT theme_nm, flu_rt, rising_num, total_num, trde_amt FROM sector_flow "
            "WHERE ts=? AND flu_rt < 0 ORDER BY flu_rt ASC LIMIT ?",
            (mx[0], limit),
        ).fetchall()
        out = []
        for nm, flu, rise, tot, amt in rows:
            knm = str(nm or "").strip()
            out.append({
                "canon": canon_map.get(knm, knm),
                "kiwoom": knm,
                "flu_rt": round(float(flu or 0.0), 2),
                "rising": f"{int(rise or 0)}/{int(tot or 0)}",
                "amt_b": round(float(amt or 0.0), 1),
            })
        return out
    except sqlite3.Error:
        return []
    finally:
        con.close()


def get_theme_today(day: str = None, base: str = None, limit: int = 20) -> dict:
    import theme_dict
    base_dir = base or theme_dict.DEFAULT_BASE
    key = (base_dir, day or "", limit)
    now = time.time()
    hit = _CACHE.get(key)
    if hit and now - hit[0] < CACHE_TTL:
        return hit[1]
    d = theme_dict.build_dictionary(base_dir)
    dig = theme_dict.daily_theme_digest(base_dir, day=day, d=d, limit=limit)
    meta = d["meta"]
    canon_map = {e["kiwoom"]: e["canon"] for e in (d.get("entries") or [])}
    out = {
        "ok": True,
        "date": dig["date"],
        "total_feat": dig["total_feat"],
        "rows": dig["rows"],
        "issues": _load_day_issues(base_dir, dig["date"]),
        "bottom": _load_bottom_themes(base_dir, dig["date"], canon_map, limit=5),
        "kiwoom_src": meta.get("cutoff", ""),
        "mapped_same": meta.get("info_same", 0),
        "mapped_near": meta.get("info_near", 0),
        "mapped_none": meta.get("info_none", 0),
    }
    _CACHE[key] = (now, out)
    return out


HTML = """<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>오늘의 테마 — 영암9 대시보드</title>
<style>
  :root {
    --bg: #0f1117; --card: #1a1d27; --bd: #2a2d3a;
    --tx: #e2e8f0; --sub: #94a3b8; --up: #ef4444; --dn: #4dabf7; --acc: #14b8a6;
  }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { background: var(--bg); color: var(--tx); font-family: -apple-system, 'Noto Sans KR', sans-serif;
         font-size: 14px; padding: 6px 16px 40px; max-width: 1120px; margin: 0 auto; }
  .head { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 10px; margin: 8px 0 12px; }
  h1 { font-size: 19px; display: flex; align-items: center; gap: 6px; }
  .ctrl { display: flex; gap: 6px; align-items: center; }
  .ctrl input, .ctrl button { background: var(--card); color: var(--tx); border: 1px solid var(--bd);
                              border-radius: 8px; padding: 7px 10px; font-size: 13px; }
  .ctrl button { cursor: pointer; font-weight: 600; }
  .ctrl button:hover { border-color: var(--acc); }
  .meta { font-size: 12px; color: var(--sub); margin-bottom: 12px; }
  .card { background: var(--card); border: 1px solid var(--bd); border-radius: 12px; padding: 14px; overflow-x: auto; margin-bottom: 12px; }
  .card h2 { font-size: 15px; margin-bottom: 10px; display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
  .iss-list { display: grid; gap: 8px; }
  .iss-row { border: 1px solid var(--bd); border-left: 3px solid var(--sub); border-radius: 8px; padding: 8px 10px; background: #131620; }
  .iss-row.up { border-left-color: var(--up); }
  .iss-row.dn { border-left-color: var(--dn); }
  .iss-top { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; margin-bottom: 3px; font-size: 13px; }
  .iss-head { font-size: 12.5px; color: var(--tx); line-height: 1.45; }
  .pill { display: inline-block; padding: 1px 7px; border-radius: 99px; font-size: 11px; border: 1px solid var(--bd); color: var(--sub); }
  .pill.up { color: #fca5a5; border-color: #7f1d1d; background: #450a0a66; font-weight: 700; }
  .pill.dn { color: #93c5fd; border-color: #1e3a8a; background: #17255466; font-weight: 700; }
  table { width: 100%; border-collapse: collapse; min-width: 640px; }
  th { font-size: 11.5px; color: var(--sub); text-align: left; padding: 8px 6px; border-bottom: 1px solid var(--bd); }
  td { padding: 10px 6px; border-bottom: 1px solid var(--bd); font-size: 13px; vertical-align: top; }
  .num { text-align: right; white-space: nowrap; }
  .up { color: var(--up); font-weight: 700; }
  .dn { color: var(--dn); font-weight: 700; }
  .sub { font-size: 11.5px; color: var(--sub); display: block; margin-top: 2px; }
  .badge { display: inline-block; padding: 1px 7px; border-radius: 99px; font-size: 11px;
           background: #14b8a626; color: #5eead4; font-weight: 700; }
  .empty { text-align: center; color: var(--sub); padding: 26px 8px; }
</style>
</head>
<body>
  <div class="head">
    <h1>🧭 오늘의 테마</h1>
    <div class="ctrl">
      <input type="date" id="day" title="조회 날짜 (비우면 최신)">
      <button type="button" onclick="loadTheme(true)">조회</button>
    </div>
  </div>
  <div class="meta" id="meta">불러오는 중…</div>
  <div class="card">
    <h2>💡 그날 이유 있는 테마 전부 <span class="pill" id="iss-cnt">0건</span></h2>
    <div class="iss-list" id="issues"><div class="empty">로딩 중…</div></div>
  </div>
  <div class="card">
    <h2>🔥 상승 상위 테마</h2>
    <table>
      <thead>
        <tr>
          <th style="width:26%">대표 이름 (키움)</th>
          <th class="num" style="width:10%">등락</th>
          <th class="num" style="width:10%">상승/전체</th>
          <th class="num" style="width:10%">대금(억)</th>
          <th class="num" style="width:9%">특징주</th>
          <th>그날 이유 (테마동향)</th>
        </tr>
      </thead>
      <tbody id="tbody">
        <tr><td colspan="6" class="empty">로딩 중…</td></tr>
      </tbody>
    </table>
  </div>
  <div class="card">
    <h2>📉 하락 상위 5 테마</h2>
    <table>
      <thead>
        <tr>
          <th style="width:42%">대표 이름 (키움)</th>
          <th class="num" style="width:18%">등락</th>
          <th class="num" style="width:20%">상승/전체</th>
          <th class="num" style="width:20%">대금(억)</th>
        </tr>
      </thead>
      <tbody id="bottom-body">
        <tr><td colspan="4" class="empty">로딩 중…</td></tr>
      </tbody>
    </table>
  </div>
<script>
const esc = s => String(s||'').replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
async function loadTheme(useInput) {
  const day = useInput ? (document.getElementById('day').value || '').trim() : '';
  const q = day ? '?day=' + encodeURIComponent(day) : '';
  try {
    const r = await fetch('api/theme_today' + q, {cache:'no-store'}).then(x => x.json());
    if (!r.ok) {
      document.getElementById('tbody').innerHTML = `<tr><td colspan="6" class="empty">${esc(r.msg||'불러오기 실패')}</td></tr>`;
      return;
    }
    if (!useInput && r.date) document.getElementById('day').value = r.date;
    document.getElementById('meta').textContent =
      `기준일: ${r.date} 마감 · 특징주 총 ${r.total_feat}종목 · 테마 사전 짝 ${r.mapped_same} / 가까움 ${r.mapped_near} / 없음 ${r.mapped_none} · ${r.kiwoom_src} (시장 정보 · PIN 없음)`;
    const issues = r.issues || [];
    document.getElementById('iss-cnt').textContent = `${issues.length}건`;
    document.getElementById('issues').innerHTML = issues.length ? issues.map(i => {
      const isDn = String(i.direction || '').includes('하락');
      const cls = isDn ? 'dn' : 'up';
      const lbl = isDn ? '🔻 하락' : '🔺 상승';
      return `<div class="iss-row ${cls}">
        <div class="iss-top"><span class="pill ${cls}">${lbl}</span>${i.session ? `<span class="pill">${esc(i.session)}</span>` : ''}<b>${esc(i.theme)}</b></div>
        <div class="iss-head">${esc(i.head)}</div>
      </div>`;
    }).join('') : '<div class="empty">해당 날짜에 기록된 테마 이유가 없어요.</div>';
    const rows = r.rows || [];
    if (!rows.length) {
      document.getElementById('tbody').innerHTML = '<tr><td colspan="6" class="empty">해당 날짜 테마 기록이 없어요.</td></tr>';
    } else {
      document.getElementById('tbody').innerHTML = rows.map(x => {
        const cls = x.flu_rt >= 0 ? 'up' : 'dn';
        const sgn = x.flu_rt >= 0 ? '+' : '';
        const feat = x.feat_cnt > 0 ? `<span class="badge">${x.feat_cnt}개</span>` : '0개';
        return `<tr>
          <td><b>${esc(x.canon)}</b>${x.canon !== x.kiwoom ? `<span class="sub">키움: ${esc(x.kiwoom)}</span>` : ''}</td>
          <td class="num ${cls}">${sgn}${Number(x.flu_rt).toFixed(2)}%</td>
          <td class="num">${esc(x.rising)}</td>
          <td class="num">${Number(x.amt_b).toLocaleString()}</td>
          <td class="num">${feat}</td>
          <td>${x.reason ? esc(x.reason) : '<span style="color:var(--sub)">—</span>'}</td>
        </tr>`;
      }).join('');
    }
    const bottom = r.bottom || [];
    document.getElementById('bottom-body').innerHTML = bottom.length ? bottom.map(x => {
      const cls = x.flu_rt >= 0 ? 'up' : 'dn';
      const sgn = x.flu_rt >= 0 ? '+' : '';
      return `<tr>
        <td><b>${esc(x.canon)}</b>${x.canon !== x.kiwoom ? `<span class="sub">키움: ${esc(x.kiwoom)}</span>` : ''}</td>
        <td class="num ${cls}">${sgn}${Number(x.flu_rt).toFixed(2)}%</td>
        <td class="num">${esc(x.rising)}</td>
        <td class="num">${Number(x.amt_b).toLocaleString()}</td>
      </tr>`;
    }).join('') : '<tr><td colspan="4" class="empty">실제 하락(−%) 테마 기록이 없어요. (현재 키움 테마 저장이 상위 10개 위주라 하락 테마는 위 "이유 있는 테마 전부"의 🔻 하락 항목으로 확인해요.)</td></tr>';
  } catch (e) {
    document.getElementById('tbody').innerHTML = '<tr><td colspan="6" class="empty">연결 오류</td></tr>';
  }
}
loadTheme(false);
</script>
</body>
</html>
"""
