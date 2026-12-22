"""
sbot_db.py — 스윙봇 매매이력 DB
================================================================
[이 파일이 하는 일 — 비개발자용 설명]

스윙봇이 매수/매도한 기록을 별도 DB에 저장합니다.
단타봇과 DB를 분리해 충돌을 막고, 스윙 특유의 통계를 따로 집계합니다.

[주요 개선 사항]
1. WAL 모드 — 동시 접근 안정성
2. 인덱스 — code, sell_time 조회 속도 향상
3. 부분 매도 지원 — 분할 익절 시 새 행 추가, 잔량 갱신
================================================================
"""
import sqlite3
import datetime
from typing import Optional


SBOT_HIST_DB = "sbot_trade_history.db"


def _connect() -> sqlite3.Connection:
    """WAL 모드 연결"""
    conn = sqlite3.connect(SBOT_HIST_DB, timeout=15)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA busy_timeout=10000")
    return conn


class SwingDB:
    """스윙봇 매매이력 DB."""

    def init_db(self):
        try:
            conn = _connect()
            conn.execute("""
                CREATE TABLE IF NOT EXISTS trades (
                    id          INTEGER PRIMARY KEY AUTOINCREMENT,
                    code        TEXT    NOT NULL,
                    stock_name  TEXT,
                    buy_price   REAL    NOT NULL,
                    buy_time    TEXT    NOT NULL,
                    sell_price  REAL,
                    sell_time   TEXT,
                    qty         INTEGER NOT NULL,
                    profit_rate REAL,
                    sell_reason TEXT,
                    ai_score    INTEGER,
                    ai_reason   TEXT,
                    buy_tag     TEXT    DEFAULT '',  -- 검색식명/슬롯출처 (kiwoom/kisnew/momentum/trend/light/youtube/s7/minervini/수동)
                    hold_days   INTEGER DEFAULT 0,
                    -- ★ 2026-09-29: sbot×sbo2 통합 — sbo2_trades.db가 갖고
                    --   있던 포렌식 컬럼 포팅(대장 승인 계획 문서 참고)
                    grade            TEXT    DEFAULT '',  -- 통합 후보풀 슬롯 출처(buy_tag와 동일값, 조회 편의용 중복)
                    stage_reached    INTEGER DEFAULT 0,    -- 매도 시점까지 도달한 목표단계(0=목표1 미달성, 1+=단계익절 진행)
                    atr_val_at_entry REAL    DEFAULT 0     -- 매수 시점 ATR 절대값
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_sbot_code ON trades(code, sell_time)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_sbot_sell ON trades(sell_time)")
            conn.commit(); conn.close()
            print(f"✅ 스윙 매매이력 DB ({SBOT_HIST_DB})")
        except Exception as e:
            print(f"❌ 스윙 DB 오류: {e}")

    def save_buy(self, code: str, buy_price: float, qty: int,
                 ai_score: int, ai_reason: str, stock_name: str = "",
                 buy_tag: str = "", grade: str = "", atr_val_at_entry: float = 0.0):
        try:
            now  = datetime.datetime.now().isoformat(timespec="seconds")
            conn = _connect()
            # 구버전 DB 대응 — 없는 컬럼만 조용히 추가(sbo2.py의 safe-migration
            # 패턴과 동일: try/except로 이미 있으면 무시)
            for _ddl in (
                "ALTER TABLE trades ADD COLUMN buy_tag TEXT DEFAULT ''",
                "ALTER TABLE trades ADD COLUMN hold_days INTEGER DEFAULT 0",
                "ALTER TABLE trades ADD COLUMN grade TEXT DEFAULT ''",
                "ALTER TABLE trades ADD COLUMN stage_reached INTEGER DEFAULT 0",
                "ALTER TABLE trades ADD COLUMN atr_val_at_entry REAL DEFAULT 0",
            ):
                try:
                    conn.execute(_ddl)
                    conn.commit()
                except Exception:
                    pass
            conn.execute("""
                INSERT INTO trades
                    (code, stock_name, buy_price, buy_time, qty, ai_score, ai_reason,
                     buy_tag, grade, atr_val_at_entry)
                VALUES (?,?,?,?,?,?,?,?,?,?)
            """, (code, stock_name, buy_price, now, qty, ai_score, ai_reason,
                  buy_tag, grade or buy_tag, atr_val_at_entry))
            conn.commit(); conn.close()
        except Exception as e:
            print(f"⚠️ 스윙 매수 저장 오류 {code}: {e}")

    def add_to_open_buy(self, code: str, buy_price: float, qty: int) -> bool:
        """★ 2026-10-06: 2차매수(물타기)를 기존 미청산 행에 합친다(평단 재계산
        + 수량 합산). 기존엔 save_buy()로 행을 하나 더 만들었는데, save_sell()은
        "가장 최근 미청산 행" 하나만 닫아서 — 50%익절 수량을 작은 2차매수
        행과 비교해 전량매도로 처리하고, 1차매수 행은 영원히 미청산으로
        남아 승률/켈리 통계가 틀어졌음. 미청산 행이 없으면 False(호출부가
        save_buy로 폴백)."""
        try:
            conn = _connect()
            row  = conn.execute("""
                SELECT id, buy_price, qty FROM trades
                WHERE code=? AND sell_price IS NULL
                ORDER BY id DESC LIMIT 1
            """, (code,)).fetchone()
            if not row:
                conn.close(); return False
            trade_id, old_price, old_qty = row
            new_qty = (old_qty or 0) + qty
            new_avg = ((old_price or 0) * (old_qty or 0) + buy_price * qty) / new_qty if new_qty else buy_price
            conn.execute("UPDATE trades SET buy_price=?, qty=? WHERE id=?",
                         (round(new_avg, 2), new_qty, trade_id))
            conn.commit(); conn.close()
            return True
        except Exception as e:
            print(f"⚠️ 스윙 2차매수 합산 오류 {code}: {e}")
            return False

    def sync_open_up(self, code: str, real_qty: int, real_avg: float, name: str = "") -> bool:
        """★ 2026-10-28 — 대장이 HTS로 더 산 수량을 열린 매수 행에 반영(잔고 수량 > 장부 열린 행 합계일 때만).
        sbot 매매 판단은 원래 잔고 수량·평단을 매 루프 쓰는데, 장부만 예전 수량이라 팔 때 손익이 덜 기록됐음.
        열린 행이 여러 줄(로보티즈 4주+1주)이면 합계로 비교하고, 늘어난 만큼 마지막 행에 더해 전체 평단이 잔고 평단과 같아지게.
        반영했으면 True."""
        try:
            conn = _connect()
            rows = conn.execute("SELECT id, qty, buy_price FROM trades WHERE code=? AND sell_price IS NULL ORDER BY id",
                                (code,)).fetchall()
            total = sum(r[1] or 0 for r in rows)
            if not rows:
                # ★ 10-29 — 장중에 대장이 새로 산 종목(비나텍)은 재시작 때만 장부에 올라가서, 그 전에 sbot이 팔면 기록이 안 남았음
                if real_qty <= 0 or not real_avg:
                    conn.close(); return False
                conn.execute("INSERT INTO trades (code, stock_name, buy_price, buy_time, qty, ai_score, ai_reason, buy_tag, grade) "
                             "VALUES (?,?,?,?,?,0,'',?,?)",
                             (code, name, real_avg, datetime.datetime.now().isoformat(timespec="seconds"), real_qty, "수동", "수동"))
                conn.commit(); conn.close()
                print(f"   📝 장부 추가 {code}: {real_qty}주 · 평단 {real_avg:,.0f}원(대장 매수)")
                return True
            if real_qty <= total:
                conn.close(); return False
            last_id, last_qty = rows[-1][0], (rows[-1][1] or 0) + (real_qty - total)
            others = sum((r[1] or 0) * (r[2] or 0) for r in rows[:-1])
            price = (real_avg * real_qty - others) / last_qty if real_avg else 0
            if price <= 0:
                price = real_avg or rows[-1][2]
            conn.execute("UPDATE trades SET qty=?, buy_price=? WHERE id=?", (last_qty, price, last_id))
            conn.commit(); conn.close()
            print(f"   📝 장부 수량 반영 {code}: {total}→{real_qty}주 · 평단 {real_avg:,.0f}원(대장 추가매수)")
            return True
        except Exception as e:
            print(f"⚠️ 장부 수량 반영 오류 {code}: {e}")
            return False

    def save_sell(self, code: str, sell_price: float, sell_reason: str,
                  sold_qty: int = 0, stage_reached: int = 0, buy_price: float = None):
        """전량/부분 매도 자동 처리.
        ★ 12-23 buy_price = 실계좌 평단(잔고 동기화 값). 매수 때 장부엔 주문 시세(로보티즈 289,500)가 적혀
          실체결·통합 장부(290,000)와 500원 어긋나고 손익률도 -9.84 vs -10.00으로 달랐음 → 주면 그걸로 고쳐 씀."""
        try:
            now  = datetime.datetime.now().isoformat(timespec="seconds")
            conn = _connect()
            row  = conn.execute("""
                SELECT id, buy_price, qty FROM trades
                WHERE code=? AND sell_price IS NULL
                ORDER BY id DESC LIMIT 1
            """, (code,)).fetchone()
            if not row:
                conn.close(); return

            trade_id, _db_buy, total_qty = row
            if buy_price and buy_price > 0 and abs(float(buy_price) - float(_db_buy or 0)) >= 1:
                conn.execute("UPDATE trades SET buy_price=? WHERE id=?", (float(buy_price), trade_id))
            else:
                buy_price = _db_buy
            profit_rate = ((sell_price - buy_price) / buy_price * 100
                          if buy_price else 0)

            if sold_qty == 0 or sold_qty >= total_qty:
                conn.execute("""
                    UPDATE trades
                    SET sell_price=?, sell_time=?, profit_rate=?, sell_reason=?, stage_reached=?
                    WHERE id=?
                """, (sell_price, now, round(profit_rate, 2), sell_reason, stage_reached, trade_id))
            else:
                # 분할 매도: 매도된 수량만 새 행 추가
                conn.execute("""
                    INSERT INTO trades
                        (code, buy_price, buy_time, qty, sell_price, sell_time,
                         profit_rate, sell_reason, stock_name, ai_score, ai_reason,
                         grade, atr_val_at_entry, stage_reached, buy_tag)
                    SELECT code, buy_price, buy_time, ?, ?, ?, ?, ?, stock_name, ai_score, ai_reason,
                           grade, atr_val_at_entry, ?, buy_tag
                    FROM trades WHERE id=?
                """, (sold_qty, sell_price, now, round(profit_rate, 2),
                      sell_reason, stage_reached, trade_id))
                conn.execute("UPDATE trades SET qty=? WHERE id=?",
                           (total_qty - sold_qty, trade_id))

            conn.commit(); conn.close()
            emoji = "✅" if profit_rate >= 0 else "❌"
            print(f"   {emoji} 스윙이력 {code} | {profit_rate:+.2f}% | {sell_reason}")
        except Exception as e:
            print(f"⚠️ 스윙 매도 저장 오류 {code}: {e}")

    def save_manual_trade(self, code: str, stock_name: str, buy_price: float,
                           sell_price: float, qty: int, sell_reason: str,
                           buy_tag: str = "수동"):
        """수동매매(HTS/MTS 직접 거래) 완결 기록을 매수/매도 한 번에 INSERT.
        save_buy/save_sell은 봇이 만든 매수 행이 있어야 매도를 매칭하는데,
        수동매매는 봇이 매수 행을 만든 적이 없어 이 경로로 따로 기록한다."""
        try:
            now = datetime.datetime.now().isoformat(timespec="seconds")
            profit_rate = ((sell_price - buy_price) / buy_price * 100
                           if buy_price else 0)
            conn = _connect()
            # ★ 2026-10-22: 봇이 받아둔(재시작 때 'DB 누락 → 자동 추가') 열린 매수 행이 있으면 그 행을 닫는다 — 예전엔 새 행만
            #   넣어서 열린 행이 '안 판 종목'으로 영영 남았음(대덕전자 10-22). 일부만 팔았으면 판 수량만 닫힌 행으로 떼어냄.
            row = conn.execute("SELECT id, qty FROM trades WHERE code=? AND sell_price IS NULL ORDER BY id DESC LIMIT 1",
                               (code,)).fetchone()
            if row and (not qty or qty >= (row[1] or 0)):
                conn.execute("""UPDATE trades SET stock_name=COALESCE(NULLIF(stock_name,''), ?), buy_price=?,
                                sell_price=?, sell_time=?, profit_rate=?, sell_reason=?, buy_tag=COALESCE(buy_tag, ?)
                                WHERE id=?""",
                             (stock_name, buy_price, sell_price, now, round(profit_rate, 2), sell_reason, buy_tag, row[0]))
            else:
                conn.execute("""
                    INSERT INTO trades
                        (code, stock_name, buy_price, buy_time, qty,
                         sell_price, sell_time, profit_rate, sell_reason, buy_tag)
                    VALUES (?,?,?,?,?,?,?,?,?,?)
                """, (code, stock_name, buy_price, now, qty,
                      sell_price, now, round(profit_rate, 2), sell_reason, buy_tag))
                if row:
                    conn.execute("UPDATE trades SET qty=? WHERE id=?", ((row[1] or 0) - qty, row[0]))
            conn.commit(); conn.close()
            emoji = "✅" if profit_rate >= 0 else "❌"
            print(f"   {emoji} 수동거래 기록 {code} | {profit_rate:+.2f}% | {sell_reason}")
        except Exception as e:
            print(f"⚠️ 수동거래 저장 오류 {code}: {e}")

    def get_recent_performance(self, days: int = 30) -> Optional[dict]:
        """최근 N일(달력 기준) 실현손익 통계.
        ★ 2026-08-16: 기존엔 "최근 거래 20건"(건수 기준)이었는데, 이게
        자기강화 루프를 만드는 걸 발견 — 매수임계치가 승률 낮다고 올라가면
        거래가 뜸해지고, 거래가 뜸해지면 오래된 나쁜 거래(07-21~29 급락기
        손절들)가 last-20 창에서 안 빠지고 계속 남아 승률이 영원히 낮게
        고정됨(08-16 확인 시점 승률 15%, 그 사이 신규 거래 0건으로 2주+
        정체). 날짜 기준 창으로 바꾸면 거래가 아예 없어도 시간이 지나면
        오래된 나쁜 거래가 자동으로 빠져나가 임계치가 스스로 풀린다."""
        try:
            conn = _connect()
            cutoff = (datetime.datetime.now()
                      - datetime.timedelta(days=days)).isoformat(timespec="seconds")
            # ★ 2026-08-15: 수동매매(buy_tag='수동')는 봇 전략의 신호 품질이
            #   아니라 사용자 개인 판단이므로, 매수점수 동적 조정(승률 기반)
            #   신호에서는 제외 — 안 그러면 봇 성과와 무관한 판단이 임계치를
            #   흔들게 됨. 전체 실현손익 통계(get_today_realized 등)는 여전히
            #   수동매매 포함해서 계산한다(그건 "실제 성과" 질문에 맞는 값).
            rows = conn.execute("""
                SELECT profit_rate, buy_tag FROM trades
                WHERE sell_price IS NOT NULL AND sell_time >= ?
                      AND (buy_tag IS NULL OR buy_tag != '수동')
                ORDER BY id DESC
            """, (cutoff,)).fetchall()
            conn.close()
            if not rows:
                return None
            profits = [r[0] for r in rows if r[0] is not None]
            if not profits:
                return None
            wins = [p for p in profits if p >= 0]
            # buy_tag별 통계
            tag_stats = {}
            for profit_rate, tag in rows:
                if profit_rate is None: continue
                t = tag or "unknown"
                if t not in tag_stats:
                    tag_stats[t] = {"total": 0, "wins": 0, "profits": []}
                tag_stats[t]["total"] += 1
                tag_stats[t]["profits"].append(profit_rate)
                if profit_rate >= 0:
                    tag_stats[t]["wins"] += 1
            tag_summary = {
                t: {
                    "win_rate":   round(v["wins"] / v["total"] * 100, 1),
                    "avg_profit": round(sum(v["profits"]) / v["total"], 2),
                    "total":      v["total"],
                }
                for t, v in tag_stats.items()
            }
            return {
                "total":      len(profits),
                "win_rate":   round(len(wins) / len(profits) * 100, 1),
                "avg_profit": round(sum(profits) / len(profits), 2),
                "by_tag":     tag_summary,
            }
        except Exception:
            return None

    def get_today_realized(self, today: str = None) -> int:
        if not today:
            today = datetime.datetime.now().strftime("%Y-%m-%d")
        try:
            conn = _connect()
            rows = conn.execute("""
                SELECT buy_price, sell_price, qty FROM trades
                WHERE sell_price IS NOT NULL AND sell_time >= ?
            """, (today,)).fetchall()
            conn.close()
            return sum(int((sp - bp) * qty) for bp, sp, qty in rows
                       if sp is not None and bp is not None)
        except Exception:
            return 0

    def void_buy(self, code: str) -> bool:
        """★ 12-06 아라 검토(1-2): 체결 전에 취소된 매수 줄을 지움(daybot_db.void_buy와 같음) — 예전엔 유령 '보유 중' 줄이 남았음."""
        try:
            conn = _connect()
            conn.execute("DELETE FROM trades WHERE id = (SELECT id FROM trades WHERE code=? AND sell_price IS NULL "
                         "ORDER BY id DESC LIMIT 1)", (code,))
            conn.commit(); conn.close()
            return True
        except Exception as e:
            print(f"⚠️ 스윙 매수취소 정리 오류 {code}: {e}")
            return False

    def update_open_buy(self, code: str, qty: int, buy_price: float = None) -> bool:
        """★ 12-06 미체결 취소 전에 일부만 체결된 매수 — 수량(과 실제 평단)을 맞춤."""
        try:
            conn = _connect()
            sub = "(SELECT id FROM trades WHERE code=? AND sell_price IS NULL ORDER BY id DESC LIMIT 1)"
            if buy_price:
                conn.execute(f"UPDATE trades SET qty=?, buy_price=? WHERE id = {sub}", (qty, buy_price, code))
            else:
                conn.execute(f"UPDATE trades SET qty=? WHERE id = {sub}", (qty, code))
            conn.commit(); conn.close()
            return True
        except Exception as e:
            print(f"⚠️ 스윙 부분체결 수량 보정 오류 {code}: {e}")
            return False

    def transfer_out(self, code: str, reason: str = "리나 관리로 이관") -> bool:
        """★ 11-17 리나가 스윙 계좌 종목을 맡으면 sbot의 미청산 줄을 닫음 — 매도가=매수가(손익 0), 통합 성적(master)엔 안 넣음."""
        try:
            conn = _connect()
            cur = conn.execute("UPDATE trades SET sell_price=buy_price, sell_time=?, profit_rate=0, sell_reason=? "
                               "WHERE code=? AND sell_price IS NULL",
                               (datetime.datetime.now().isoformat(timespec="seconds"), reason, code))
            conn.commit(); conn.close()
            return cur.rowcount > 0
        except Exception as e:
            print(f"⚠️ 이관 기록 실패({code}): {e}")
            return False

    # ★ 2026-11-14 대장 "sbot 후보종목도 저장해야지" — 매수 특성 분석·필터 백테스트용(daybot candidate_log와 같은 취지).
    #   같은 날 같은 종목·출처는 점수가 바뀔 때만 다시 씀(1분 루프마다 수십 줄 쌓이지 않게). bought는 trades와 날짜·코드로 맞춰 봄.
    def log_candidates(self, rows: list, mode: str = "buy", _seen: dict = {}) -> int:
        """rows: [{code, name, grade, score, rank_score, price, ai_reason, rank}] / mode: buy(매수 판단) · observe(슬롯 찼을 때 관찰)
        · scored(풀 전체 점수 — 기준 미달 포함). 실패해도 매매엔 영향 없음."""
        try:
            now = datetime.datetime.now()
            day, ts = now.date().isoformat(), now.isoformat(timespec="seconds")
            new = []
            for r in rows:
                key = (day, r.get("code"), r.get("grade", ""), mode)
                sc = round(float(r.get("score") or 0), 1)
                if not r.get("code") or _seen.get(key) == sc:
                    continue
                _seen[key] = sc
                new.append((ts, r["code"], r.get("name", ""), r.get("grade", ""), sc,
                            round(float(r.get("rank_score") or sc), 1), float(r.get("price") or 0),
                            str(r.get("ai_reason", ""))[:300], int(r.get("rank") or 0), mode))
            if not new:
                return 0
            conn = _connect()
            conn.execute("""CREATE TABLE IF NOT EXISTS candidate_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, code TEXT, stock_name TEXT, grade TEXT,
                score REAL, rank_score REAL, price REAL, ai_reason TEXT, rank INTEGER, mode TEXT)""")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_sbot_cand ON candidate_log(code, ts)")
            conn.executemany("INSERT INTO candidate_log (ts, code, stock_name, grade, score, rank_score, price, ai_reason, "
                             "rank, mode) VALUES (?,?,?,?,?,?,?,?,?,?)", new)
            conn.commit(); conn.close()
            if len(_seen) > 20000:
                _seen.clear()
            return len(new)
        except Exception as e:
            print(f"⚠️ 후보 기록 실패: {e}")
            return 0
