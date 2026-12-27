"""
life_store.py — 대장 개인 생활 저장소: 할 일·일정 / 가계부 / 농사 일지(+사진) (2026-12-22 아라)
================================================================================================
저장 위치 (봇·주식과 분리 — 주간 백업에 포함):
  - DB:   /home/free4tak/다운로드/대장/생활/daejang_life.db
  - 사진: /home/free4tak/다운로드/대장/생활/farm_photos/YYYY/MM/<uuid>.jpg (+ _t.jpg 썸네일)
주의:
  - 모든 API는 dashboard.py에서 PIN(_pin_ok) 확인 후 호출한다.
  - 키움 이달 실현손익은 intelligence/manual_daily.db 를 읽기 전용으로 참고만 한다(가계부에 안 씀).
"""
import datetime
import io
import os
import sqlite3
import uuid

DEFAULT_LIFE_DIR = "/home/free4tak/다운로드/대장/생활"
DEFAULT_DB = os.path.join(DEFAULT_LIFE_DIR, "daejang_life.db")
DEFAULT_PHOTOS = os.path.join(DEFAULT_LIFE_DIR, "farm_photos")
MANUAL_DAILY_DB = "/home/free4tak/k-bot/stock_bot/intelligence/manual_daily.db"

TODO_CATEGORIES = ("시골집", "스마트팜", "농사", "계좌", "가족", "병원", "기타")
LEDGER_KINDS = ("입금", "출금", "이체")
# ★ 12-27 대장 2차 보정: '계좌(직접 입력)' → '계정'(고르기만) — 현금 · 통장 3개 · 카드 2개, 계정 묶음별로 계산
ACCOUNT_GROUPS = (
    ("현금", ("현금",)),
    ("계좌", ("농협583", "농협448", "하나은행주계좌")),
    ("카드", ("현대카드", "하나카드")),
)
DEFAULT_ACCOUNTS = tuple(a for _, accts in ACCOUNT_GROUPS for a in accts)
ACCOUNT_GROUP_OF = {a: g for g, accts in ACCOUNT_GROUPS for a in accts}
DEFAULT_LEDGER_CATEGORIES = (
    "생활비", "식비", "공과금", "차량", "의료", "경조사",
    "시골집", "스마트팜", "농사", "투자 이체", "봇 시드", "수익 출금", "기타",
)
FARM_STAGES = {
    "고추": ("씨앗·육묘", "밭 준비", "정식(아주심기)", "지주·줄치기", "웃거름", "방제", "수확", "건조", "판매·자가소비"),
    "벼": ("볍씨 소독·침종", "육묘(못자리)", "논갈이·써레질", "모내기", "물 관리", "비료", "방제", "수확(콤바인)", "건조·도정", "판매·수매"),
}
PHOTO_TAGS = ("병충해", "생육 상태", "수확", "작업 전/후", "기타")
MAX_PHOTO_BYTES = 15 * 1024 * 1024
MAX_ORIG_SIDE = 2000
MAX_THUMB_SIDE = 400


def db_path() -> str:
    return os.environ.get("DAEJANG_LIFE_DB") or DEFAULT_DB


def photos_dir() -> str:
    return os.environ.get("DAEJANG_FARM_PHOTOS") or DEFAULT_PHOTOS


def _now_iso() -> str:
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _today_iso() -> str:
    return datetime.date.today().isoformat()


def _connect(path: str = None) -> sqlite3.Connection:
    p = path or db_path()
    os.makedirs(os.path.dirname(os.path.abspath(p)), exist_ok=True)
    con = sqlite3.connect(p, timeout=10)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA foreign_keys=ON")
    init_db(con)
    return con


def init_db(con: sqlite3.Connection) -> None:
    con.executescript("""
        CREATE TABLE IF NOT EXISTS todo (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            due_date TEXT DEFAULT '',
            due_time TEXT DEFAULT '',
            category TEXT DEFAULT '기타',
            done_at TEXT DEFAULT NULL,
            note TEXT DEFAULT '',
            created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_todo_due ON todo(due_date, done_at);

        CREATE TABLE IF NOT EXISTS ledger (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT NOT NULL,
            kind TEXT NOT NULL,
            amount INTEGER NOT NULL,
            account TEXT DEFAULT '',
            category TEXT DEFAULT '기타',
            memo TEXT DEFAULT '',
            deleted_at TEXT DEFAULT NULL,
            created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_ledger_date ON ledger(date, deleted_at);

        CREATE TABLE IF NOT EXISTS ledger_goal (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            target_amount INTEGER NOT NULL,
            match_category TEXT DEFAULT '',
            memo TEXT DEFAULT '',
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS meta_option (
            group_name TEXT NOT NULL,
            value TEXT NOT NULL,
            created_at TEXT NOT NULL,
            PRIMARY KEY(group_name, value)
        );

        CREATE TABLE IF NOT EXISTS farm_plot (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            area_py REAL DEFAULT 0,
            crop TEXT DEFAULT '',
            year INTEGER NOT NULL,
            note TEXT DEFAULT '',
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS farm_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT NOT NULL,
            plot_id INTEGER DEFAULT NULL,
            crop TEXT DEFAULT '',
            stage TEXT DEFAULT '',
            work TEXT NOT NULL,
            material TEXT DEFAULT '',
            qty REAL DEFAULT NULL,
            unit TEXT DEFAULT '',
            cost INTEGER DEFAULT 0,
            weather TEXT DEFAULT '',
            note TEXT DEFAULT '',
            sensor_note TEXT DEFAULT '',
            created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_farm_log_date ON farm_log(date, crop);

        CREATE TABLE IF NOT EXISTS farm_sale (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT NOT NULL,
            plot_id INTEGER DEFAULT NULL,
            crop TEXT DEFAULT '',
            qty REAL DEFAULT NULL,
            unit TEXT DEFAULT 'kg',
            amount INTEGER NOT NULL,
            buyer TEXT DEFAULT '',
            note TEXT DEFAULT '',
            created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_farm_sale_date ON farm_sale(date, crop);

        CREATE TABLE IF NOT EXISTS farm_photo (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            log_id INTEGER DEFAULT NULL,
            plot_id INTEGER DEFAULT NULL,
            date TEXT NOT NULL,
            tag TEXT DEFAULT '생육 상태',
            caption TEXT DEFAULT '',
            path TEXT NOT NULL,
            thumb_path TEXT NOT NULL,
            w INTEGER DEFAULT 0,
            h INTEGER DEFAULT 0,
            created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_farm_photo_date ON farm_photo(date, tag);

        CREATE TABLE IF NOT EXISTS glucose (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT NOT NULL,
            slot TEXT NOT NULL,
            value INTEGER NOT NULL,
            memo TEXT DEFAULT '',
            created_at TEXT NOT NULL,
            UNIQUE(date, slot)
        );

        CREATE TABLE IF NOT EXISTS ledger_fixed_skip (
            month TEXT NOT NULL,
            fixed_id INTEGER NOT NULL,
            created_at TEXT NOT NULL,
            PRIMARY KEY(month, fixed_id)
        );
        CREATE TABLE IF NOT EXISTS ledger_fixed (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            kind TEXT DEFAULT '출금',
            amount INTEGER DEFAULT NULL,
            account TEXT DEFAULT '',
            to_account TEXT DEFAULT '',
            day INTEGER DEFAULT NULL,
            category TEXT DEFAULT '기타',
            memo TEXT DEFAULT '',
            active INTEGER DEFAULT 1,
            created_at TEXT NOT NULL
        );
    """)
    # ★ 12-27 가계부: 이체 '받는 계정'(to_account) · 고정 지출 연결(fixed_id) — 예전 DB엔 칸 추가
    cols = {r[1] for r in con.execute("PRAGMA table_info(ledger)")}
    if "to_account" not in cols:
        con.execute("ALTER TABLE ledger ADD COLUMN to_account TEXT DEFAULT ''")
    if "fixed_id" not in cols:
        con.execute("ALTER TABLE ledger ADD COLUMN fixed_id INTEGER DEFAULT NULL")
    if "variable" not in {r[1] for r in con.execute("PRAGMA table_info(ledger_fixed)")}:   # ★ 12-27 매달 금액이 바뀌는 항목(전기·수도·카드값)
        con.execute("ALTER TABLE ledger_fixed ADD COLUMN variable INTEGER DEFAULT 0")


def _clean_date(val: str, allow_empty: bool = False) -> str:
    s = str(val or "").strip()[:10]
    if not s:
        return "" if allow_empty else _today_iso()
    try:
        return datetime.date.fromisoformat(s).isoformat()
    except ValueError:
        return "" if allow_empty else _today_iso()


def _clean_int(val, default: int = 0) -> int:
    if val is None or val == "":
        return default
    try:
        return int(round(float(str(val).replace(",", "").strip())))
    except (TypeError, ValueError):
        return default


def _clean_float(val):
    if val is None or val == "":
        return None
    try:
        return float(str(val).replace(",", "").strip())
    except (TypeError, ValueError):
        return None


# ============================================================
# A. 할 일·일정 (todo)
# ============================================================
def list_todos(path: str = None, today: str = None) -> dict:
    td = _clean_date(today) if today else _today_iso()
    soon_end = (datetime.date.fromisoformat(td) + datetime.timedelta(days=7)).isoformat()
    con = _connect(path)
    try:
        rows = [dict(r) for r in con.execute(
            "SELECT * FROM todo ORDER BY (done_at IS NOT NULL), (due_date = ''), due_date, due_time, id DESC"
        ).fetchall()]
    finally:
        con.close()

    overdue, today_list, soon, later, undated, done = [], [], [], [], [], []
    for r in rows:
        d = r.get("due_date") or ""
        if r.get("done_at"):
            done.append(r)
        elif not d:
            undated.append(r)
        elif d < td:
            overdue.append(r)
        elif d == td:
            today_list.append(r)
        elif d <= soon_end:
            soon.append(r)
        else:
            later.append(r)
    done.sort(key=lambda x: x.get("done_at") or "", reverse=True)
    return {
        "ok": True,
        "today": td,
        "categories": list(TODO_CATEGORIES),
        "overdue": overdue,
        "today_items": today_list,
        "soon": soon,
        "later": later,
        "undated": undated,
        "done": done[:100],
        "counts": {
            "overdue": len(overdue),
            "today": len(today_list),
            "soon": len(soon),
            "active": len(overdue) + len(today_list) + len(soon) + len(later) + len(undated),
            "done": len(done),
        },
    }


def add_todo(title: str, due_date: str = "", due_time: str = "", category: str = "기타",
             note: str = "", path: str = None) -> dict:
    t = str(title or "").strip()[:160]
    if not t:
        return {"ok": False, "msg": "제목을 입력해 주세요."}
    dd = _clean_date(due_date, allow_empty=True)
    dt = str(due_time or "").strip()[:5]
    cat = str(category or "기타").strip()[:30] or "기타"
    nt = str(note or "").strip()[:500]
    con = _connect(path)
    try:
        cur = con.execute(
            "INSERT INTO todo (title, due_date, due_time, category, done_at, note, created_at) VALUES (?,?,?,?,NULL,?,?)",
            (t, dd, dt, cat, nt, _now_iso()),
        )
        con.commit()
        tid = cur.lastrowid
    finally:
        con.close()
    return {"ok": True, "id": tid}


def toggle_todo(todo_id: int, done: bool = True, path: str = None) -> dict:
    try:
        tid = int(todo_id)
    except (TypeError, ValueError):
        return {"ok": False, "msg": "잘못된 번호예요."}
    con = _connect(path)
    try:
        val = _now_iso() if done else None
        cur = con.execute("UPDATE todo SET done_at=? WHERE id=?", (val, tid))
        con.commit()
        if cur.rowcount == 0:
            return {"ok": False, "msg": "항목을 찾지 못했어요."}
    finally:
        con.close()
    return {"ok": True, "id": tid, "done": bool(done)}


def update_todo(todo_id: int, title: str = None, due_date: str = None, due_time: str = None,
                category: str = None, note: str = None, path: str = None) -> dict:
    try:
        tid = int(todo_id)
    except (TypeError, ValueError):
        return {"ok": False, "msg": "잘못된 번호예요."}
    con = _connect(path)
    try:
        row = con.execute("SELECT * FROM todo WHERE id=?", (tid,)).fetchone()
        if not row:
            return {"ok": False, "msg": "항목을 찾지 못했어요."}
        ntitle = row["title"] if title is None else (str(title).strip()[:160] or row["title"])
        ndue = row["due_date"] if due_date is None else _clean_date(due_date, allow_empty=True)
        ntime = row["due_time"] if due_time is None else str(due_time).strip()[:5]
        ncat = row["category"] if category is None else (str(category).strip()[:30] or "기타")
        nnote = row["note"] if note is None else str(note).strip()[:500]
        con.execute(
            "UPDATE todo SET title=?, due_date=?, due_time=?, category=?, note=? WHERE id=?",
            (ntitle, ndue, ntime, ncat, nnote, tid),
        )
        con.commit()
    finally:
        con.close()
    return {"ok": True, "id": tid}


def delete_todo(todo_id: int, path: str = None) -> dict:
    try:
        tid = int(todo_id)
    except (TypeError, ValueError):
        return {"ok": False, "msg": "잘못된 번호예요."}
    con = _connect(path)
    try:
        cur = con.execute("DELETE FROM todo WHERE id=?", (tid,))
        con.commit()
        if cur.rowcount == 0:
            return {"ok": False, "msg": "항목을 찾지 못했어요."}
    finally:
        con.close()
    return {"ok": True, "id": tid}


# ============================================================
# B. 가계부 (ledger + ledger_goal + 키움 실현손익 참고)
# ============================================================
def _list_options(con: sqlite3.Connection, group_name: str, defaults: tuple) -> list:
    custom = [r[0] for r in con.execute(
        "SELECT value FROM meta_option WHERE group_name=? ORDER BY value", (group_name,)
    ).fetchall()]
    out = list(defaults)
    for v in custom:
        if v not in out:
            out.append(v)
    return out


def _save_option_if_new(con: sqlite3.Connection, group_name: str, value: str, defaults: tuple) -> None:
    v = str(value or "").strip()[:40]
    if v and v not in defaults:
        con.execute(
            "INSERT OR IGNORE INTO meta_option (group_name, value, created_at) VALUES (?,?,?)",
            (group_name, v, _now_iso()),
        )


def kiwoom_month_pnl(month: str, manual_db: str = None) -> dict:
    """대장 키움 이달 실현손익 (읽기 전용 참고 — 가계부 DB엔 쓰지 않음)."""
    mp = manual_db or MANUAL_DAILY_DB
    if not mp or not os.path.exists(mp) or os.path.getsize(mp) == 0:
        return {"available": False, "pnl": None, "days": 0}
    try:
        con = sqlite3.connect(f"file:{mp}?mode=ro", uri=True, timeout=5)
        try:
            row = con.execute(
                "SELECT COALESCE(SUM(pnl), 0), COUNT(*) FROM daily_total WHERE broker='키움' AND date LIKE ?",
                (f"{month}%",),
            ).fetchone()
        finally:
            con.close()
        return {"available": True, "pnl": int(row[0] or 0), "days": int(row[1] or 0)}
    except Exception:
        return {"available": False, "pnl": None, "days": 0}


def money_summary(month: str = None, include_deleted: bool = False, path: str = None, manual_db: str = None) -> dict:
    ym = str(month or _today_iso()[:7]).strip()[:7]
    if len(ym) != 7 or ym[4] != "-":
        ym = _today_iso()[:7]
    con = _connect(path)
    try:
        where_del = "" if include_deleted else "AND deleted_at IS NULL"
        rows = [dict(r) for r in con.execute(
            f"SELECT * FROM ledger WHERE date LIKE ? {where_del} ORDER BY date DESC, id DESC",
            (f"{ym}%",),
        ).fetchall()]
        active = [r for r in rows if not r.get("deleted_at")]
        income = sum(r["amount"] for r in active if r["kind"] == "입금")
        expense = sum(r["amount"] for r in active if r["kind"] == "출금")
        transfer = sum(r["amount"] for r in active if r["kind"] == "이체")

        cat_map = {}
        acct_map = {}
        for r in active:
            if r["kind"] == "출금":
                c = r["category"] or "기타"
                cat_map[c] = cat_map.get(c, 0) + r["amount"]
            a = r["account"] or "미지정"
            item = acct_map.setdefault(a, {"account": a, "in": 0, "out": 0, "xfer": 0, "xfer_in": 0})
            if r["kind"] == "입금":
                item["in"] += r["amount"]
            elif r["kind"] == "출금":
                item["out"] += r["amount"]
            else:
                item["xfer"] += r["amount"]           # 보낸 이체(이 계정에서 빠짐)
                to = (r.get("to_account") or "").strip()
                if to:                                 # ★ 12-27 받는 계정엔 들어옴(수입·지출 합계엔 안 들어감)
                    acct_map.setdefault(to, {"account": to, "in": 0, "out": 0, "xfer": 0, "xfer_in": 0})["xfer_in"] += r["amount"]

        by_cat = sorted([{"category": k, "amount": v} for k, v in cat_map.items()], key=lambda x: -x["amount"])
        by_acct = sorted(acct_map.values(), key=lambda x: -(x["in"] + x["out"] + x["xfer"]))
        fixed = fixed_month(con, ym)
        import calendar
        month_end = f"{ym}-{calendar.monthrange(int(ym[:4]), int(ym[5:7]))[1]:02d}"
        cum_rows = [dict(r) for r in con.execute("SELECT * FROM ledger WHERE date <= ? AND deleted_at IS NULL", (month_end,))]
        by_group = account_groups(acct_map, fixed["left_by_account"], _acct_flow(cum_rows))

        # 목표 저금통 (전체 누적 — 분류별 출금 합계 자동 연결)
        goals_raw = [dict(r) for r in con.execute("SELECT * FROM ledger_goal ORDER BY id").fetchall()]
        goals = []
        for g in goals_raw:
            mc = (g.get("match_category") or "").strip()
            spent = 0
            if mc:
                spent = int(con.execute(
                    "SELECT COALESCE(SUM(amount), 0) FROM ledger WHERE kind='출금' AND category=? AND deleted_at IS NULL",
                    (mc,),
                ).fetchone()[0] or 0)
            tgt = max(1, int(g.get("target_amount") or 0))
            goals.append({**g, "spent": spent, "pct": round(min(100.0, spent / tgt * 100), 1)})

        accounts = list(DEFAULT_ACCOUNTS)            # ★ 12-27 계정은 고르기만(예전 직접 입력값은 목록에 안 띄움)
        categories = _list_options(con, "ledger_category", DEFAULT_LEDGER_CATEGORIES)
        del_cnt = int(con.execute(
            "SELECT COUNT(*) FROM ledger WHERE date LIKE ? AND deleted_at IS NOT NULL", (f"{ym}%",)
        ).fetchone()[0] or 0)
    finally:
        con.close()

    return {
        "ok": True,
        "month": ym,
        "income": income,
        "expense": expense,
        "transfer": transfer,
        "net": income - expense,
        "by_category": by_cat,
        "by_account": by_acct,
        "by_group": by_group,
        "fixed": fixed,
        "account_groups": [[g, list(a)] for g, a in ACCOUNT_GROUPS],
        "rows": rows,
        "deleted_count": del_cnt,
        "goals": goals,
        "accounts": accounts,
        "categories": categories,
        "kiwoom_pnl": kiwoom_month_pnl(ym, manual_db=manual_db),
    }


def _acct_flow(rows) -> dict:
    """[ledger 행] → {계정: {in, out, xfer(보냄), xfer_in(받음)}}."""
    m = {}
    z = lambda a: m.setdefault(a, {"account": a, "in": 0, "out": 0, "xfer": 0, "xfer_in": 0})   # noqa: E731
    for r in rows:
        it = z(r["account"] or "미지정")
        if r["kind"] == "입금":
            it["in"] += r["amount"]
        elif r["kind"] == "출금":
            it["out"] += r["amount"]
        else:
            it["xfer"] += r["amount"]
            to = (r.get("to_account") or "").strip() if isinstance(r, dict) else (r["to_account"] or "")
            if to:
                z(to)["xfer_in"] += r["amount"]
    return m


def account_groups(acct_map: dict, fixed_left: dict = None, cum_map: dict = None) -> dict:
    """★ 12-27 계정 묶음별 계산 — 현금·계좌: 입금 − 출금 − 보낸 이체 + 받은 이체 = 남은 금액(+ 소계)
    / 카드: 사용 = 출금 − 입금(환불), 낸 카드값 = 받은 이체 (+ 합계).
    fixed_left = {계정: 이번 달 아직 안 빠진 고정 지출(금액 아는 것)} → 현금·계좌는 '고정 빼면 여유'도.
    목록에 없는 예전 계정 이름은 '기타'로(남은 금액 방식)."""
    fixed_left = fixed_left or {}
    cum_map = cum_map if cum_map is not None else acct_map      # ★ 12-27 잔액 = 처음부터 그달 끝까지 누적(대장 "현재에 맞춰야")
    z = {"in": 0, "out": 0, "xfer": 0, "xfer_in": 0}
    out = {}
    for g, accts in ACCOUNT_GROUPS:
        items = []
        for a in accts:
            m = {**z, **(acct_map.get(a) or {})}
            cm = {**z, **(cum_map.get(a) or {})}
            row = {"account": a, "in": m["in"], "out": m["out"], "xfer": m["xfer"], "xfer_in": m["xfer_in"]}
            if g == "카드":
                row["used"] = m["out"] - m["in"]                         # 이번 달 사용
                row["paid"] = m["xfer_in"]                               # 이번 달 낸 카드값
                row["unpaid"] = cm["out"] - cm["in"] - cm["xfer_in"]     # 누적 — 아직 안 낸 카드값
            else:
                row["month_net"] = m["in"] - m["out"] - m["xfer"] + m["xfer_in"]
                row["left"] = cm["in"] - cm["out"] - cm["xfer"] + cm["xfer_in"]   # 잔액(누적)
                row["fixed_left"] = fixed_left.get(a, 0)
                row["spendable"] = row["left"] - row["fixed_left"]
            items.append(row)
        sub = {"items": items, "in": sum(i["in"] for i in items), "out": sum(i["out"] for i in items)}
        if g == "카드":
            sub["used"] = sum(i["used"] for i in items)
            sub["paid"] = sum(i["paid"] for i in items)
            sub["unpaid"] = sum(i["unpaid"] for i in items)
        else:
            sub["left"] = sum(i["left"] for i in items)
            sub["month_net"] = sum(i["month_net"] for i in items)
            sub["fixed_left"] = sum(i["fixed_left"] for i in items)
            sub["spendable"] = sub["left"] - sub["fixed_left"]
        out[g] = sub
    extra = [{"account": a, "in": m["in"], "out": m["out"], "xfer": m["xfer"],
              "left": m["in"] - m["out"] - m["xfer"] + m.get("xfer_in", 0)}
             for a, m in cum_map.items() if a not in ACCOUNT_GROUP_OF]
    if extra:
        out["기타"] = {"items": extra, "in": sum(i["in"] for i in extra), "out": sum(i["out"] for i in extra),
                     "left": sum(i["left"] for i in extra)}
    return out


def add_ledger(date: str, kind: str, amount, account: str = "", category: str = "기타",
               memo: str = "", path: str = None, to_account: str = "", fixed_id=None) -> dict:
    k = str(kind or "").strip()
    if k not in LEDGER_KINDS:
        return {"ok": False, "msg": "구분은 입금/출금/이체 중 하나여야 해요."}
    amt = _clean_int(amount, 0)
    if amt <= 0:
        return {"ok": False, "msg": "금액은 0보다 크게 입력해 주세요."}
    dt = _clean_date(date)
    acct = str(account or "").strip()[:40]
    if acct not in DEFAULT_ACCOUNTS:                 # ★ 12-27 계정은 목록에서만
        return {"ok": False, "msg": f"계정을 목록에서 골라 주세요({' · '.join(DEFAULT_ACCOUNTS)})."}
    to = str(to_account or "").strip()[:40] if k == "이체" else ""
    if k == "이체" and to and (to not in DEFAULT_ACCOUNTS or to == acct):
        return {"ok": False, "msg": "받는 계정을 목록에서(보내는 계정과 다르게) 골라 주세요."}
    cat = str(category or "기타").strip()[:40] or "기타"
    mm = str(memo or "").strip()[:300]
    con = _connect(path)
    try:
        _save_option_if_new(con, "ledger_category", cat, DEFAULT_LEDGER_CATEGORIES)
        cur = con.execute(
            "INSERT INTO ledger (date, kind, amount, account, category, memo, deleted_at, created_at, to_account, fixed_id) "
            "VALUES (?,?,?,?,?,?,NULL,?,?,?)",
            (dt, k, amt, acct, cat, mm, _now_iso(), to, fixed_id),
        )
        con.commit()
        lid = cur.lastrowid
    finally:
        con.close()
    return {"ok": True, "id": lid}


def update_ledger(ledger_id: int, date: str = None, kind: str = None, amount=None,
                  account: str = None, category: str = None, memo: str = None, path: str = None,
                  to_account: str = None) -> dict:
    try:
        lid = int(ledger_id)
    except (TypeError, ValueError):
        return {"ok": False, "msg": "잘못된 번호예요."}
    con = _connect(path)
    try:
        row = con.execute("SELECT * FROM ledger WHERE id=?", (lid,)).fetchone()
        if not row:
            return {"ok": False, "msg": "기록을 찾지 못했어요."}
        nd = row["date"] if date is None else _clean_date(date)
        nk = row["kind"] if kind is None else (kind if kind in LEDGER_KINDS else row["kind"])
        na = row["amount"] if amount is None else _clean_int(amount, row["amount"])
        if na <= 0:
            return {"ok": False, "msg": "금액은 0보다 크게 입력해 주세요."}
        nac = row["account"] if account is None else str(account).strip()[:40]
        if nac != row["account"] and nac not in DEFAULT_ACCOUNTS:     # ★ 12-27 바꿀 땐 목록 안 계정만(예전 값 그대로 두는 건 OK)
            return {"ok": False, "msg": "계정을 목록에서 골라 주세요."}
        ncat = row["category"] if category is None else (str(category).strip()[:40] or "기타")
        nmm = row["memo"] if memo is None else str(memo).strip()[:300]
        nto = (row["to_account"] or "") if to_account is None else str(to_account).strip()[:40]
        if nk != "이체":
            nto = ""
        elif nto and (nto not in DEFAULT_ACCOUNTS or nto == nac):
            return {"ok": False, "msg": "받는 계정을 목록에서(보내는 계정과 다르게) 골라 주세요."}
        _save_option_if_new(con, "ledger_category", ncat, DEFAULT_LEDGER_CATEGORIES)
        con.execute(
            "UPDATE ledger SET date=?, kind=?, amount=?, account=?, category=?, memo=?, to_account=? WHERE id=?",
            (nd, nk, na, nac, ncat, nmm, nto, lid),
        )
        con.commit()
    finally:
        con.close()
    return {"ok": True, "id": lid}


def soft_delete_ledger(ledger_id: int, restore: bool = False, path: str = None) -> dict:
    try:
        lid = int(ledger_id)
    except (TypeError, ValueError):
        return {"ok": False, "msg": "잘못된 번호예요."}
    con = _connect(path)
    try:
        val = None if restore else _now_iso()
        cur = con.execute("UPDATE ledger SET deleted_at=? WHERE id=?", (val, lid))
        con.commit()
        if cur.rowcount == 0:
            return {"ok": False, "msg": "기록을 찾지 못했어요."}
    finally:
        con.close()
    return {"ok": True, "id": lid, "restored": bool(restore)}


def add_goal(name: str, target_amount, match_category: str = "", memo: str = "", path: str = None) -> dict:
    nm = str(name or "").strip()[:80]
    tgt = _clean_int(target_amount, 0)
    if not nm or tgt <= 0:
        return {"ok": False, "msg": "목표 이름과 금액을 입력해 주세요."}
    mc = str(match_category or "").strip()[:40]
    mm = str(memo or "").strip()[:200]
    con = _connect(path)
    try:
        cur = con.execute(
            "INSERT INTO ledger_goal (name, target_amount, match_category, memo, created_at) VALUES (?,?,?,?,?)",
            (nm, tgt, mc, mm, _now_iso()),
        )
        con.commit()
        gid = cur.lastrowid
    finally:
        con.close()
    return {"ok": True, "id": gid}


def delete_goal(goal_id: int, path: str = None) -> dict:
    try:
        gid = int(goal_id)
    except (TypeError, ValueError):
        return {"ok": False, "msg": "잘못된 번호예요."}
    con = _connect(path)
    try:
        con.execute("DELETE FROM ledger_goal WHERE id=?", (gid,))
        con.commit()
    finally:
        con.close()
    return {"ok": True}


# ============================================================
# B2. 농사 일지 (farm_plot + farm_log + farm_sale + farm_photo)
# ============================================================
def farm_overview(year: int = None, crop: str = "", plot_id=None, tag: str = "", path: str = None) -> dict:
    yr = int(year or datetime.date.today().year)
    today = datetime.date.today()
    prev_yr = yr - 1
    prev_start = datetime.date(prev_yr, today.month, min(today.day, 28)) - datetime.timedelta(days=14)
    prev_end = datetime.date(prev_yr, today.month, min(today.day, 28)) + datetime.timedelta(days=14)

    con = _connect(path)
    try:
        plots = [dict(r) for r in con.execute(
            "SELECT * FROM farm_plot ORDER BY (year != ?), year DESC, id", (yr,)
        ).fetchall()]
        plot_map = {p["id"]: p for p in plots}

        params = [f"{yr}-%"]
        wh = ["date LIKE ?"]
        if crop:
            wh.append("crop = ?")
            params.append(crop)
        if plot_id not in (None, "", "0"):
            wh.append("plot_id = ?")
            params.append(int(plot_id))
        logs = [dict(r) for r in con.execute(
            f"SELECT * FROM farm_log WHERE {' AND '.join(wh)} ORDER BY date DESC, id DESC", params
        ).fetchall()]

        # 사진 목록
        p_params = [f"{yr}-%"]
        p_wh = ["date LIKE ?"]
        if tag:
            p_wh.append("tag = ?")
            p_params.append(tag)
        if plot_id not in (None, "", "0"):
            p_wh.append("plot_id = ?")
            p_params.append(int(plot_id))
        photos = [dict(r) for r in con.execute(
            f"SELECT * FROM farm_photo WHERE {' AND '.join(p_wh)} ORDER BY date DESC, id DESC", p_params
        ).fetchall()]

        # 사진 연결
        by_log = {}
        for ph in photos:
            if ph.get("log_id"):
                by_log.setdefault(ph["log_id"], []).append({
                    "id": ph["id"], "tag": ph["tag"], "caption": ph["caption"], "date": ph["date"],
                })
        for lg in logs:
            lg["plot_name"] = plot_map.get(lg.get("plot_id"), {}).get("name", "")
            lg["photos"] = by_log.get(lg["id"], [])

        # 수확·판매 및 작물별 손익
        sales = [dict(r) for r in con.execute(
            "SELECT * FROM farm_sale WHERE date LIKE ? ORDER BY date DESC, id DESC", (f"{yr}-%",)
        ).fetchall()]
        pnl_map = {}
        for lg in con.execute(
            "SELECT crop, COALESCE(SUM(cost), 0) FROM farm_log WHERE date LIKE ? GROUP BY crop", (f"{yr}-%",)
        ).fetchall():
            c_name = lg[0] or "기타"
            pnl_map.setdefault(c_name, {"crop": c_name, "cost": 0, "sales": 0, "qty": 0.0})["cost"] = int(lg[1] or 0)
        for sl in sales:
            c_name = sl.get("crop") or "기타"
            item = pnl_map.setdefault(c_name, {"crop": c_name, "cost": 0, "sales": 0, "qty": 0.0})
            item["sales"] += int(sl.get("amount") or 0)
            if sl.get("qty"):
                item["qty"] += float(sl["qty"])
        crop_pnl = []
        for v in pnl_map.values():
            v["profit"] = v["sales"] - v["cost"]
            crop_pnl.append(v)
        crop_pnl.sort(key=lambda x: -(x["sales"] + x["cost"]))

        # 직전 해 같은 시기 작업 참고 (둘째 해부터 자동 채워짐)
        last_year_hints = [dict(r) for r in con.execute(
            "SELECT date, crop, stage, work, material FROM farm_log WHERE date BETWEEN ? AND ? ORDER BY date",
            (prev_start.isoformat(), prev_end.isoformat()),
        ).fetchall()]

        # custom stages
        custom_stages = [r[0] for r in con.execute(
            "SELECT value FROM meta_option WHERE group_name='farm_stage' ORDER BY value"
        ).fetchall()]
    finally:
        con.close()

    return {
        "ok": True,
        "year": yr,
        "plots": plots,
        "logs": logs,
        "photos": [
            {
                "id": ph["id"], "log_id": ph["log_id"], "plot_id": ph["plot_id"],
                "plot_name": plot_map.get(ph.get("plot_id"), {}).get("name", ""),
                "date": ph["date"], "tag": ph["tag"], "caption": ph["caption"],
                "w": ph["w"], "h": ph["h"],
            }
            for ph in photos
        ],
        "sales": sales,
        "crop_pnl": crop_pnl,
        "stages": {k: list(v) for k, v in FARM_STAGES.items()},
        "custom_stages": custom_stages,
        "photo_tags": list(PHOTO_TAGS),
        "last_year_hints": last_year_hints,
    }


def add_plot(name: str, area_py=0, crop: str = "", year: int = None, note: str = "", path: str = None) -> dict:
    nm = str(name or "").strip()[:80]
    if not nm:
        return {"ok": False, "msg": "밭·논 이름을 입력해 주세요."}
    yr = int(year or datetime.date.today().year)
    ar = _clean_float(area_py) or 0.0
    cp = str(crop or "").strip()[:40]
    nt = str(note or "").strip()[:200]
    con = _connect(path)
    try:
        cur = con.execute(
            "INSERT INTO farm_plot (name, area_py, crop, year, note, created_at) VALUES (?,?,?,?,?,?)",
            (nm, ar, cp, yr, nt, _now_iso()),
        )
        con.commit()
        pid = cur.lastrowid
    finally:
        con.close()
    return {"ok": True, "id": pid}


def add_farm_log(date: str, work: str, plot_id=None, crop: str = "", stage: str = "",
                 material: str = "", qty=None, unit: str = "", cost=0, weather: str = "",
                 note: str = "", link_money: bool = False, money_account: str = "현대카드",
                 link_todo: bool = False, path: str = None) -> dict:
    wk = str(work or "").strip()[:200]
    if not wk:
        return {"ok": False, "msg": "작업 내용을 입력해 주세요."}
    dt = _clean_date(date)
    pid = int(plot_id) if str(plot_id or "").isdigit() and int(plot_id) > 0 else None
    cp = str(crop or "").strip()[:40]
    stg = str(stage or "").strip()[:40]
    mat = str(material or "").strip()[:100]
    qv = _clean_float(qty)
    uv = str(unit or "").strip()[:20]
    cv = max(0, _clean_int(cost, 0))
    wt = str(weather or "").strip()[:40]
    nt = str(note or "").strip()[:500]
    con = _connect(path)
    try:
        if not cp and pid:
            pr = con.execute("SELECT crop FROM farm_plot WHERE id=?", (pid,)).fetchone()
            if pr and pr["crop"]:
                cp = pr["crop"]
        all_preset = {s for vs in FARM_STAGES.values() for s in vs}
        if stg and stg not in all_preset:
            _save_option_if_new(con, "farm_stage", stg, ())
        cur = con.execute(
            "INSERT INTO farm_log (date, plot_id, crop, stage, work, material, qty, unit, cost, weather, note, sensor_note, created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,'',?)",
            (dt, pid, cp, stg, wk, mat, qv, uv, cv, wt, nt, _now_iso()),
        )
        lid = cur.lastrowid
        ledger_id = None
        if link_money and cv > 0:
            memo = " ".join(x for x in [cp, stg, wk, mat] if x)[:200]
            lcur = con.execute(
                "INSERT INTO ledger (date, kind, amount, account, category, memo, deleted_at, created_at) "
                "VALUES (?,?,?,?,?,?,NULL,?)",
                (dt, "출금", cv, (money_account if money_account in DEFAULT_ACCOUNTS else "현대카드"), "농사", f"[농사] {memo}", _now_iso()),
            )
            ledger_id = lcur.lastrowid
        todo_id = None
        if link_todo:
            title = " ".join(x for x in [cp, stg or wk] if x)[:140]
            tcur = con.execute(
                "INSERT INTO todo (title, due_date, due_time, category, done_at, note, created_at) VALUES (?,?,?,'농사',NULL,?,?)",
                (title, dt, "", wk[:300], _now_iso()),
            )
            todo_id = tcur.lastrowid
        con.commit()
    finally:
        con.close()
    return {"ok": True, "id": lid, "ledger_id": ledger_id, "todo_id": todo_id}


def delete_farm_log(log_id: int, path: str = None) -> dict:
    try:
        lid = int(log_id)
    except (TypeError, ValueError):
        return {"ok": False, "msg": "잘못된 번호예요."}
    con = _connect(path)
    try:
        cur = con.execute("DELETE FROM farm_log WHERE id=?", (lid,))
        con.commit()
        if cur.rowcount == 0:
            return {"ok": False, "msg": "일지를 찾지 못했어요."}
    finally:
        con.close()
    return {"ok": True}


def add_farm_sale(date: str, crop: str, amount, qty=None, unit: str = "kg", plot_id=None,
                  buyer: str = "", note: str = "", link_money: bool = False,
                  money_account: str = "현금", path: str = None) -> dict:
    amt = max(0, _clean_int(amount, 0))
    if amt <= 0:
        return {"ok": False, "msg": "판매 금액을 입력해 주세요."}
    dt = _clean_date(date)
    cp = str(crop or "").strip()[:40] or "기타"
    qv = _clean_float(qty)
    uv = str(unit or "kg").strip()[:20]
    pid = int(plot_id) if str(plot_id or "").isdigit() and int(plot_id) > 0 else None
    by = str(buyer or "").strip()[:60]
    nt = str(note or "").strip()[:300]
    con = _connect(path)
    try:
        cur = con.execute(
            "INSERT INTO farm_sale (date, plot_id, crop, qty, unit, amount, buyer, note, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
            (dt, pid, cp, qv, uv, amt, by, nt, _now_iso()),
        )
        sid = cur.lastrowid
        ledger_id = None
        if link_money:
            memo = f"[농사 판매] {cp}" + (f" {qv:g}{uv}" if qv else "") + (f" ({by})" if by else "")
            lcur = con.execute(
                "INSERT INTO ledger (date, kind, amount, account, category, memo, deleted_at, created_at) "
                "VALUES (?,?,?,?,?,?,NULL,?)",
                (dt, "입금", amt, (money_account if money_account in DEFAULT_ACCOUNTS else "현금"), "농사", memo[:200], _now_iso()),
            )
            ledger_id = lcur.lastrowid
        con.commit()
    finally:
        con.close()
    return {"ok": True, "id": sid, "ledger_id": ledger_id}


def save_farm_photo(file_bytes: bytes, date: str = "", log_id=None, plot_id=None,
                    tag: str = "생육 상태", caption: str = "",
                    path: str = None, pdir: str = None) -> dict:
    """이미지 검증 → 원본 긴 변 2000px / 썸네일 400px JPEG 저장 (서버 UUID 파일명)."""
    if not file_bytes:
        return {"ok": False, "msg": "빈 파일이에요."}
    if len(file_bytes) > MAX_PHOTO_BYTES:
        return {"ok": False, "msg": "파일이 너무 커요(최대 15MB)."}
    try:
        from PIL import Image, ImageOps
        img = Image.open(io.BytesIO(file_bytes))
        img.verify()
        img = Image.open(io.BytesIO(file_bytes))
        img = ImageOps.exif_transpose(img)
        if img.mode not in ("RGB", "L"):
            img = img.convert("RGB")
        elif img.mode == "L":
            img = img.convert("RGB")
    except Exception:
        return {"ok": False, "msg": "이미지 파일만 올릴 수 있어요."}

    dt = _clean_date(date)
    ym_parts = dt[:7].split("-")
    base_dir = os.path.realpath(pdir or photos_dir())
    sub_dir = os.path.join(ym_parts[0], ym_parts[1])
    abs_sub = os.path.join(base_dir, sub_dir)
    os.makedirs(abs_sub, exist_ok=True)

    uid = uuid.uuid4().hex
    rel_orig = os.path.join(sub_dir, f"{uid}.jpg")
    rel_thumb = os.path.join(sub_dir, f"{uid}_t.jpg")
    abs_orig = os.path.join(base_dir, rel_orig)
    abs_thumb = os.path.join(base_dir, rel_thumb)

    orig = img.copy()
    orig.thumbnail((MAX_ORIG_SIDE, MAX_ORIG_SIDE))
    w, h = orig.size
    orig.save(abs_orig, format="JPEG", quality=85, optimize=True)

    thumb = orig.copy()
    thumb.thumbnail((MAX_THUMB_SIDE, MAX_THUMB_SIDE))
    thumb.save(abs_thumb, format="JPEG", quality=78, optimize=True)

    lid = int(log_id) if str(log_id or "").isdigit() and int(log_id) > 0 else None
    pid = int(plot_id) if str(plot_id or "").isdigit() and int(plot_id) > 0 else None
    tg = str(tag or "생육 상태").strip()[:30]
    if tg not in PHOTO_TAGS:
        tg = "기타"
    cap = str(caption or "").strip()[:200]

    con = _connect(path)
    try:
        cur = con.execute(
            "INSERT INTO farm_photo (log_id, plot_id, date, tag, caption, path, thumb_path, w, h, created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?)",
            (lid, pid, dt, tg, cap, rel_orig, rel_thumb, w, h, _now_iso()),
        )
        con.commit()
        ph_id = cur.lastrowid
    finally:
        con.close()
    return {"ok": True, "id": ph_id, "w": w, "h": h, "date": dt, "tag": tg, "caption": cap}


def get_farm_photo_file(photo_id: int, thumb: bool = False, path: str = None, pdir: str = None):
    """(abs_file_path, 'image/jpeg') 또는 None — 경로 탈출(traversal) 차단."""
    try:
        ph_id = int(photo_id)
    except (TypeError, ValueError):
        return None
    con = _connect(path)
    try:
        row = con.execute("SELECT path, thumb_path FROM farm_photo WHERE id=?", (ph_id,)).fetchone()
    finally:
        con.close()
    if not row:
        return None
    rel = row["thumb_path"] if thumb else row["path"]
    base_dir = os.path.realpath(pdir or photos_dir())
    target = os.path.realpath(os.path.join(base_dir, rel))
    if not target.startswith(base_dir + os.sep) or not os.path.isfile(target):
        return None
    return target, "image/jpeg"


# ============================================================
# D. 🩸 혈당 (2026-12-25 대장 — 식전·밤 하루 두 번, 그래프)
# ============================================================
GLUCOSE_SLOTS = ("식전", "밤")          # 대장: 하루 네 번은 짜증 → 식전(아침 공복)·밤 두 번. 같은 날 같은 때는 덮어씀
GLUCOSE_MIN, GLUCOSE_MAX = 20, 600       # mg/dL — 이 밖은 잘못 친 숫자로 보고 안 받음


def add_glucose(date: str, slot: str, value, memo: str = "", path: str = None) -> dict:
    v = _clean_int(value, 0)
    if slot not in GLUCOSE_SLOTS:
        return {"ok": False, "msg": f"때는 {'·'.join(GLUCOSE_SLOTS)} 중 하나예요"}
    if not (GLUCOSE_MIN <= v <= GLUCOSE_MAX):
        return {"ok": False, "msg": f"혈당 숫자를 확인해 주세요({GLUCOSE_MIN}~{GLUCOSE_MAX})"}
    d = _clean_date(date)
    con = _connect(path)
    try:
        con.execute("INSERT INTO glucose (date, slot, value, memo, created_at) VALUES (?,?,?,?,?) "
                    "ON CONFLICT(date, slot) DO UPDATE SET value=excluded.value, memo=excluded.memo, created_at=excluded.created_at",
                    (d, slot, v, str(memo or "")[:200], _now_iso()))
        con.commit()
    finally:
        con.close()
    return {"ok": True, "date": d, "slot": slot, "value": v}


def delete_glucose(gid, path: str = None) -> dict:
    con = _connect(path)
    try:
        n = con.execute("DELETE FROM glucose WHERE id=?", (_clean_int(gid, -1),)).rowcount
        con.commit()
    finally:
        con.close()
    return {"ok": bool(n)}


def _avg(xs):
    return round(sum(xs) / len(xs)) if xs else None


def glucose_summary(days: int = 30, path: str = None, today: str = None) -> dict:
    """→ {"rows": [최근 days일 기록(오래된 순)], "stats": {slot: {avg7, avg30, min, max, n}}, "days"}."""
    td = datetime.date.fromisoformat(_clean_date(today)) if today else datetime.date.today()
    days = max(7, min(_clean_int(days, 30), 730))
    start = (td - datetime.timedelta(days=days - 1)).isoformat()
    s30, s7 = (td - datetime.timedelta(days=29)).isoformat(), (td - datetime.timedelta(days=6)).isoformat()
    con = _connect(path)
    try:
        rows = [dict(r) for r in con.execute("SELECT id, date, slot, value, memo FROM glucose WHERE date>=? AND date<=? "
                                             "ORDER BY date, CASE slot WHEN '식전' THEN 0 ELSE 1 END", (start, td.isoformat()))]
        recent = [dict(r) for r in con.execute("SELECT date, slot, value FROM glucose WHERE date>=? AND date<=?", (s30, td.isoformat()))]
    finally:
        con.close()
    stats = {}
    for sl in GLUCOSE_SLOTS:
        v30 = [r["value"] for r in recent if r["slot"] == sl]
        v7 = [r["value"] for r in recent if r["slot"] == sl and r["date"] >= s7]
        stats[sl] = {"avg7": _avg(v7), "avg30": _avg(v30), "min": min(v30) if v30 else None,
                     "max": max(v30) if v30 else None, "n": len(v30)}
    return {"ok": True, "days": days, "today": td.isoformat(), "rows": rows, "stats": stats, "slots": list(GLUCOSE_SLOTS)}


# ============================================================
# B2. 📌 고정 지출 (2026-12-27 대장 — 매달 빠지는 전기·수도·통신·연금·보험·렌탈·카드값…)
# ============================================================
def _clean_fixed(name, kind, amount, account, to_account, day, category):
    nm = str(name or "").strip()[:60]
    if not nm:
        return None, "이름을 넣어 주세요."
    k = kind if kind in ("출금", "이체") else "출금"
    amt = _clean_int(amount, 0) if amount not in (None, "") else None
    if amt is not None and amt <= 0:
        amt = None
    acct = str(account or "").strip()[:40]
    if acct and acct not in DEFAULT_ACCOUNTS:
        return None, "계정을 목록에서 골라 주세요(모르면 비워 두기)."
    to = str(to_account or "").strip()[:40] if k == "이체" else ""
    if to and to not in DEFAULT_ACCOUNTS:
        return None, "받는 계정을 목록에서 골라 주세요."
    d = _clean_int(day, 0) if day not in (None, "") else None
    if d is not None and not (1 <= d <= 31):
        d = None
    cat = str(category or "기타").strip()[:40] or "기타"
    return (nm, k, amt, acct, to, d, cat), ""


def add_fixed(name: str, amount=None, account: str = "", day=None, category: str = "기타", kind: str = "출금",
              to_account: str = "", memo: str = "", path: str = None, variable: bool = False) -> dict:
    v, err = _clean_fixed(name, kind, amount, account, to_account, day, category)
    if err:
        return {"ok": False, "msg": err}
    con = _connect(path)
    try:
        cur = con.execute("INSERT INTO ledger_fixed (name, kind, amount, account, to_account, day, category, memo, active, created_at, variable) "
                          "VALUES (?,?,?,?,?,?,?,?,1,?,?)", (*v[:2], v[2], v[3], v[4], v[5], v[6], str(memo or "")[:200], _now_iso(),
                                                             1 if variable else 0))
        con.commit()
        return {"ok": True, "id": cur.lastrowid}
    finally:
        con.close()


def update_fixed(fixed_id, name=None, amount="__keep__", account=None, day="__keep__", category=None, kind=None,
                 to_account=None, memo=None, path: str = None, variable=None) -> dict:
    con = _connect(path)
    try:
        r = con.execute("SELECT * FROM ledger_fixed WHERE id=?", (_clean_int(fixed_id, -1),)).fetchone()
        if not r:
            return {"ok": False, "msg": "항목을 찾지 못했어요."}
        v, err = _clean_fixed(r["name"] if name is None else name, r["kind"] if kind is None else kind,
                              r["amount"] if amount == "__keep__" else amount, r["account"] if account is None else account,
                              r["to_account"] if to_account is None else to_account, r["day"] if day == "__keep__" else day,
                              r["category"] if category is None else category)
        if err:
            return {"ok": False, "msg": err}
        var = r["variable"] if variable is None else (1 if str(variable).lower() in ("1", "true", "yes") or variable is True else 0)
        con.execute("UPDATE ledger_fixed SET name=?, kind=?, amount=?, account=?, to_account=?, day=?, category=?, memo=?, variable=? "
                    "WHERE id=?", (*v, r["memo"] if memo is None else str(memo)[:200], var, r["id"]))
        con.commit()
        return {"ok": True, "id": r["id"]}
    finally:
        con.close()


def delete_fixed(fixed_id, path: str = None) -> dict:
    """끔(active=0) — 지난 기록은 그대로."""
    con = _connect(path)
    try:
        n = con.execute("UPDATE ledger_fixed SET active=0 WHERE id=?", (_clean_int(fixed_id, -1),)).rowcount
        con.commit()
        return {"ok": bool(n)}
    finally:
        con.close()


FIXED_START_MONTH = "2027-01"     # ★ 12-27 대장 "고정 지출은 1월 1일부터 — 남은 12월은 내가 적을게"


def fixed_month(con: sqlite3.Connection, ym: str) -> dict:
    """이번 달 고정 지출 상태 — 항목마다 기록됐나(ledger.fixed_id) · 예정 합계 · 계정별 아직 안 빠진 금액.
    FIXED_START_MONTH 전 달은 빈 상태(시작 전)로."""
    import calendar
    if ym < FIXED_START_MONTH:
        n = con.execute("SELECT COUNT(*) FROM ledger_fixed WHERE active=1").fetchone()[0]
        return {"items": [], "count": 0, "registered": n, "not_started": True, "start_month": FIXED_START_MONTH, "done": 0,
                "total_fixed": 0, "variable_count": 0, "variable_est": 0, "total_known": 0, "unknown_amount": 0,
                "paid_total": 0, "left_known": 0, "left_by_account": {}}
    y, m = int(ym[:4]), int(ym[5:7])
    last = calendar.monthrange(y, m)[1]
    paid = {}
    for r in con.execute("SELECT id, fixed_id, amount, date FROM ledger WHERE fixed_id IS NOT NULL AND date LIKE ? "
                         "AND deleted_at IS NULL", (f"{ym}%",)):
        paid[r["fixed_id"]] = {"ledger_id": r["id"], "actual": r["amount"], "date": r["date"]}
    skipped = {r[0] for r in con.execute("SELECT fixed_id FROM ledger_fixed_skip WHERE month=?", (ym,))}
    pm = f"{y - 1}-12" if m == 1 else f"{y}-{m - 1:02d}"
    last_actual = {r[0]: r[1] for r in con.execute("SELECT fixed_id, amount FROM ledger WHERE fixed_id IS NOT NULL AND date LIKE ? "
                                                    "AND deleted_at IS NULL", (f"{pm}%",))}
    items, left_by = [], {}
    for r in con.execute("SELECT * FROM ledger_fixed WHERE active=1 ORDER BY COALESCE(day, 99), account, id"):
        it = dict(r)
        it["due"] = f"{ym}-{min(it['day'], last):02d}" if it.get("day") else None
        it.update(paid.get(it["id"]) or {})
        it["last_actual"] = last_actual.get(it["id"])     # 지난달 실제(매달 바뀌는 항목 참고)
        it["skipped"] = it["id"] in skipped and it["id"] not in paid
        it["done"] = it["id"] in paid or it["skipped"]
        est = it.get("amount") or (it["last_actual"] if it.get("variable") else None)   # 바뀌는 항목은 지난달 실제로 어림
        it["estimate"] = est
        if not it["done"] and est and it.get("account"):
            left_by[it["account"]] = left_by.get(it["account"], 0) + est
        items.append(it)
    fixed_amt = [i for i in items if not i.get("variable") and i.get("amount")]
    var = [i for i in items if i.get("variable")]
    return {"items": items, "count": len(items), "done": sum(1 for i in items if i["done"]),
            "total_fixed": sum(i["amount"] for i in fixed_amt),                              # 늘 같은 금액 합계
            "variable_count": len(var), "variable_est": sum(i.get("last_actual") or 0 for i in var),   # 바뀌는 것(지난달 실제 합)
            "total_known": sum(i["amount"] for i in fixed_amt),
            "unknown_amount": sum(1 for i in items if not i.get("variable") and not i.get("amount")),
            "paid_total": sum(i.get("actual") or 0 for i in items if i["done"]),
            "left_known": sum(i["estimate"] or 0 for i in items if not i["done"]), "left_by_account": left_by}


def pay_fixed(fixed_id, amount=None, date: str = "", account: str = "", path: str = None) -> dict:
    """고정 지출 '빠졌어요' — 가계부 한 줄로 기록(같은 달 두 번은 안 됨). 금액·계정 비면 등록값."""
    con = _connect(path)
    try:
        r = con.execute("SELECT * FROM ledger_fixed WHERE id=?", (_clean_int(fixed_id, -1),)).fetchone()
    finally:
        con.close()
    if not r:
        return {"ok": False, "msg": "항목을 찾지 못했어요."}
    dt = _clean_date(date)
    con = _connect(path)
    try:
        dup = con.execute("SELECT id FROM ledger WHERE fixed_id=? AND date LIKE ? AND deleted_at IS NULL",
                          (r["id"], f"{dt[:7]}%")).fetchone()
    finally:
        con.close()
    if dup:
        return {"ok": False, "msg": "이번 달엔 이미 기록했어요(고치려면 기록 목록에서 수정)."}
    amt = amount if amount not in (None, "") else r["amount"]
    acct = account or r["account"]
    if not r["variable"] and not r["amount"] and _clean_int(amt, 0) > 0:      # ★ 12-27 늘 같은 금액인데 몰랐던 것 → 처음 낸 금액을 기억
        update_fixed(r["id"], amount=amt, path=path)
    if not r["account"] and acct in DEFAULT_ACCOUNTS:                          # 계정 몰랐던 것도 처음 고른 계정 기억
        update_fixed(r["id"], account=acct, path=path)
    return add_ledger(dt, r["kind"], amt, acct, r["category"], f"[고정] {r['name']}" + (f" · {r['memo']}" if r["memo"] else ""),
                      path=path, to_account=r["to_account"], fixed_id=r["id"])


def skip_fixed(fixed_id, month: str = None, undo: bool = False, path: str = None) -> dict:
    """★ 12-27 '이번 달은 이미 처리'(가계부 쓰기 전에 빠졌거나 따로 적은 것) — 기록 없이 완료 표시만. undo면 되돌림."""
    ym = str(month or _today_iso()[:7])[:7]
    con = _connect(path)
    try:
        if undo:
            con.execute("DELETE FROM ledger_fixed_skip WHERE month=? AND fixed_id=?", (ym, _clean_int(fixed_id, -1)))
        else:
            con.execute("INSERT OR IGNORE INTO ledger_fixed_skip VALUES (?,?,?)", (ym, _clean_int(fixed_id, -1), _now_iso()))
        con.commit()
        return {"ok": True}
    finally:
        con.close()

