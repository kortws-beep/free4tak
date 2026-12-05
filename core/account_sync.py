"""
account_sync.py — 실계좌 ↔ DB 정합성 자동 체크/정리
================================================================
[하는 일]
봇 시작 시 실계좌와 DB 미매도 레코드를 비교해서:
1. 실계좌에 없는 DB 레코드 → 자동 삭제 (이미 매도된 것)
2. DB에 없는 실계좌 종목   → 경고 알림 (수동 매수된 것)
3. 수량 불일치             → 수량 보정

[지원 봇]
- sbot       : sync_positions()       — KIS API 기준 (한국투자증권)
- cbot       : sync_positions_upbit() — 업비트 API 기준
- sbo2       : 미사용 (자체 _sync_real_positions() 로직 보유)

[사용법]
from account_sync import sync_positions
synced = sync_positions(kis_api, "sbot_trade_history.db", notify_fn, bot_type="sbot")

from account_sync import sync_positions_upbit
synced = sync_positions_upbit(cbot_instance, "cbot_trade_history.db", notify_fn)
"""
import sqlite3
import os
from typing import Callable


def _master_offline_sell(bot_type: str, db_path: str, row_id: int, code: str, buy_price: float,
                         sell_price: float, qty, now: str):
    """★ 2026-11-13 (제미나이 sbot 리뷰 3번) — 봇 꺼진 사이 매도를 봇 DB(trades)에만 쓰고 통합 DB(master_trades:
    저녁 성적표·합산 손실 한도·대시보드)엔 안 넣었음 → 같이 기록하고 통합 포지션도 정리. 실패해도 동기화는 계속."""
    try:
        import master_db
    except Exception:
        return
    name, buy_t = "", ""
    try:
        c = sqlite3.connect(db_path, timeout=10)
        cols = [r[1] for r in c.execute("PRAGMA table_info(trades)")]
        if "buy_time" in cols:
            buy_t = (c.execute("SELECT buy_time FROM trades WHERE id=?", (row_id,)).fetchone() or [""])[0] or ""
        if "stock_name" in cols:
            name = (c.execute("SELECT stock_name FROM trades WHERE id=?", (row_id,)).fetchone() or [""])[0] or ""
        c.close()
    except Exception:
        pass
    try:
        master_db.record_trade(bot_type=bot_type, code=code, buy_price=buy_price, sell_price=sell_price,
                               qty=qty or 0, sell_reason="수동매도(봇 꺼진 사이 감지)", stock_name=name or code,
                               buy_time=str(buy_t).replace("T", " "), sell_time=now.replace("T", " "))
        master_db.remove_position(bot_type, code)
    except Exception as e:
        print(f"⚠️ 통합 DB 기록 실패({code}): {e}")


def recent_sales(api, codes: list, days: int = 30):
    """★ 2026-10-28 — 최근 days일 한투 실현손익에서 codes의 매도 → {code: (평균 매도가, 매도 수량)}.
    ★ 12-06 아라 검토(2-2): 조회 '실패'를 '매도 없음'({})과 구분해 None으로 — 예전엔 실패해도 {}라서 미청산 기록을 지워 버렸음.
      기간도 3일 → 30일(봇이 며칠 꺼져 있던 사이 판 것도 잡게)."""
    import datetime as _dt
    if not codes:
        return {}
    if not hasattr(api, "get_period_trade_profit"):
        return None
    today = _dt.date.today()
    try:
        res = api.get_period_trade_profit((today - _dt.timedelta(days=days)).strftime("%Y%m%d"),
                                          today.strftime("%Y%m%d"))
    except Exception as e:
        print(f"⚠️ 최근 매도 조회 실패: {e}")
        return None
    if not isinstance(res, dict) or "summary" not in res:      # 한투 거부·예외면 summary가 없음 = 조회 실패
        print("⚠️ 최근 매도 조회 실패(한투 응답 이상) — 기록 정리 건너뜀")
        return None
    rows = res.get("trades", [])
    acc = {}
    for r in rows:
        code = (r.get("pdno") or "").strip()
        try:
            q, p = int(float(r.get("sll_qty") or 0)), float(r.get("sll_pric") or 0)
        except (TypeError, ValueError):
            continue
        if code in codes and q > 0 and p > 0:
            tq, tv = acc.get(code, (0, 0.0))
            acc[code] = (tq + q, tv + q * p)
    return {c: (v / q, q) for c, (q, v) in acc.items()}


def sync_positions(
    api,
    db_path: str,
    notify_fn: Callable,
    bot_type: str = "sbot",
) -> dict:
    """
    실계좌 ↔ DB 정합성 체크 및 자동 정리. (KIS API 전용 — sbot)
    반환: 정리된 실계좌 포지션 dict
    """
    print(f"🔍 [{bot_type}] 실계좌 ↔ DB 정합성 체크 중...")

    # 1. 실계좌 조회 (토큰 빈값이면 재발급 후 재시도)
    import time as _time
    if not api.token:
        print("⚠️ 토큰 없음 - 재발급 시도")
        for _i in range(3):
            api.token = api._issue_token()
            if api.token:
                break
            print(f"   재발급 대기 ({_i+1}/3)...")
            _time.sleep(65)
        if not api.token:
            print("❌ 토큰 발급 실패 - account_sync 스킵")
            return {}
    try:
        real_pos = api.get_current_positions()
    except Exception as e:
        print(f"⚠️ 실계좌 조회 실패: {e}")
        return {}
    if real_pos is None:                                         # ★ 12-06 아라 검토(2-1): 조회 실패(None)면 len()에서 멈췄음
        print("⚠️ 실계좌 조회 실패(None) — account_sync 이번엔 건너뜀(DB는 그대로)")
        return None

    print(f"   실계좌: {len(real_pos)}종목 — {list(real_pos.keys())}")

    # 2. DB 미매도 레코드 조회
    db_pos = {}
    try:
        conn = sqlite3.connect(db_path, timeout=10)
        rows = conn.execute("""
            SELECT id, code, buy_price, qty
            FROM trades
            WHERE sell_price IS NULL
            ORDER BY buy_time
        """).fetchall()
        conn.close()
        for row_id, code, buy_price, qty in rows:
            if code not in db_pos:
                db_pos[code] = []
            db_pos[code].append((row_id, buy_price, qty))
    except Exception as e:
        print(f"⚠️ DB 조회 실패: {e}")
        return real_pos

    print(f"   DB 미매도: {len(db_pos)}종목 — {list(db_pos.keys())}")

    # 3. 실계좌에 없는 DB 레코드 — ★ 2026-10-28: 봇이 꺼진(재시작) 사이 대장이 판 것이면 삭제하지 말고 매도로 기록
    #   (파로스아이바이오 -27,908원이 재시작과 겹쳐 '유령'으로 지워져 성적에서 빠졌음). 최근 3일 실현손익에 매도가 없을 때만 삭제.
    ghost_codes = [c for c in db_pos if c not in real_pos]
    sold = recent_sales(api, ghost_codes)
    if sold is None and ghost_codes:                             # ★ 12-06 조회 실패면 지우지 않음(다음 기동 때 다시)
        print(f"   ⏸️ 매도 조회 실패 — 실계좌에 없는 {', '.join(ghost_codes)} 기록은 이번엔 그대로 둠")
        ghost_codes, sold = [], {}
    if sold:
        import datetime as _dt
        now = _dt.datetime.now().isoformat(timespec="seconds")
        try:
            conn = sqlite3.connect(db_path, timeout=10)
            for code, (price, _q) in sold.items():
                for row_id, buy_price, _qty in db_pos[code]:
                    rate = (price - buy_price) / buy_price * 100 if buy_price else 0
                    conn.execute("UPDATE trades SET sell_price=?, sell_time=?, profit_rate=?, sell_reason=? WHERE id=?",
                                 (price, now, rate, "수동매도(봇 꺼진 사이 감지)", row_id))
                    _master_offline_sell(bot_type, db_path, row_id, code, buy_price, price, _qty, now)
                print(f"   📝 매도 기록: {code} @{price:,.0f} — 봇 꺼진 사이 매도(실현손익 조회로 확인)")
            conn.commit()
            conn.close()
            notify_fn(f"📝 [{bot_type}] 봇 꺼진 사이 매도된 종목 기록: {', '.join(sold)}", critical=False)
        except Exception as e:
            print(f"⚠️ 매도 기록 실패: {e}")
        ghost_codes = [c for c in ghost_codes if c not in sold]
    if ghost_codes:
        try:
            conn = sqlite3.connect(db_path, timeout=10)
            for code in ghost_codes:
                ids = [str(r[0]) for r in db_pos[code]]
                conn.execute(
                    f"DELETE FROM trades WHERE id IN ({','.join(ids)})"
                )
                print(f"   🗑️ DB 정리: {code} ({len(ids)}건) — 실계좌에 없음")
            conn.commit()
            conn.close()
            notify_fn(
                f"🔧 [{bot_type}] DB 정합성 정리\n"
                f"실계좌에 없는 미매도 레코드 삭제: {', '.join(ghost_codes)}",
                critical=False,
            )
        except Exception as e:
            print(f"⚠️ DB 정리 실패: {e}")

    # 4. 실계좌에 있는데 DB에 없는 종목 → 경고 + 자동 추가
    missing_codes = [c for c in real_pos if c not in db_pos]
    if missing_codes:
        print(f"   ⚠️ DB 누락 종목: {missing_codes} (수동매수 또는 기록 누락)")
        notify_fn(
            f"⚠️ [{bot_type}] DB 누락 종목 발견\n"
            f"{', '.join(missing_codes)} — 수동매수 또는 기록 누락\n"
            f"매도 체크는 정상 작동하나 복기/성과에서 누락될 수 있어요",
            critical=False,
        )
        # ★ DB에 자동 추가 (손절 체크 정상화)
        try:
            conn = sqlite3.connect(db_path, timeout=10)
            for _c in missing_codes:
                _entry = real_pos[_c].get("entry_price", 0)
                _qty   = real_pos[_c].get("qty", 0)
                if _entry > 0 and _qty > 0:
                    conn.execute(
                        "INSERT INTO trades (code, buy_price, qty, buy_time) "
                        "VALUES (?,?,?,datetime('now','localtime'))",
                        (_c, _entry, _qty)
                    )
                    print(f"   ✅ DB 자동 추가: {_c} ({_entry:,.0f}원 × {_qty}주)")
            conn.commit()
            conn.close()
        except Exception as _e:
            print(f"⚠️ DB 자동 추가 오류: {_e}")

    # 5. 수량 불일치 체크
    for code in real_pos:
        if code not in db_pos:
            continue
        real_qty = real_pos[code].get("qty", 0)
        db_qty   = sum(r[2] for r in db_pos[code])
        if real_qty != db_qty:
            print(f"   ⚠️ 수량 불일치 {code}: 실계좌={real_qty} DB={db_qty}")
            # 수량 보정 (가장 최근 레코드 수량을 실계좌 기준으로)
            try:
                conn = sqlite3.connect(db_path, timeout=10)
                last_id = db_pos[code][-1][0]
                # 오래된 레코드 삭제 후 최신 레코드 수량 보정
                if len(db_pos[code]) > 1:
                    old_ids = [str(r[0]) for r in db_pos[code][:-1]]
                    conn.execute(
                        f"DELETE FROM trades WHERE id IN ({','.join(old_ids)})"
                    )
                conn.execute(
                    "UPDATE trades SET qty=? WHERE id=?",
                    (real_qty, last_id)
                )
                conn.commit()
                conn.close()
                print(f"   ✅ 수량 보정: {code} {db_qty}주 → {real_qty}주")
            except Exception as e:
                print(f"⚠️ 수량 보정 실패: {e}")

    print(f"✅ [{bot_type}] DB 정합성 체크 완료")

    # ★ buy_date 복원 — DB trades 테이블의 buy_time 기준
    import datetime as _dt_sync
    _today = _dt_sync.date.today()
    MAX_HOLD_DAYS = 30  # 30일 이상 된 레코드는 오늘 날짜로 리셋 (오래된 DB 오염 방어)
    try:
        conn = sqlite3.connect(db_path, timeout=10)
        # ★ trades 테이블 없으면 스킵
        tables = [r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
        if "trades" not in tables:
            conn.close()
            return real_pos
        for code in real_pos:
            row = conn.execute("""
                SELECT buy_time FROM trades
                WHERE code=? AND sell_price IS NULL
                ORDER BY buy_time ASC LIMIT 1
            """, (code,)).fetchone()
            if row and row[0]:
                buy_date_str = str(row[0])[:10]
                try:
                    buy_dt = _dt_sync.date.fromisoformat(buy_date_str)
                    days_held = (_today - buy_dt).days
                    if days_held > MAX_HOLD_DAYS:
                        # 너무 오래된 레코드 → 오늘 날짜로 리셋
                        real_pos[code]["buy_date"] = _today.isoformat()
                        print(f"   ⚠️ buy_date 오염 감지: {code} ({buy_date_str}, {days_held}일) → 오늘로 리셋")
                    else:
                        real_pos[code]["buy_date"] = buy_date_str
                        print(f"   📅 buy_date 복원: {code} → {buy_date_str} ({days_held}일 보유)")
                except Exception:
                    real_pos[code]["buy_date"] = _today.isoformat()
                    print(f"   ⚠️ buy_date 파싱 실패: {code} → 오늘로 리셋")
            else:
                # DB에 레코드 없으면 오늘 날짜
                real_pos[code]["buy_date"] = _today.isoformat()
                print(f"   📅 buy_date 없음: {code} → 오늘로 설정")
        conn.close()
    except Exception as e:
        print(f"⚠️ buy_date 복원 오류: {e}")

    return real_pos


# ============================================================
# cbot(업비트) 전용 동기화
# ============================================================
def recent_sales_upbit(cbot, markets: list, days: int = 3, get=None) -> dict:
    """★ 2026-11-06 — 업비트 최근 days일 체결 완료 매도(ask)에서 markets → {market: (평균 매도가, 매도 수량)}. 조회 실패면 {}.
    sync_positions()의 recent_sales(한투)와 같은 역할 — 봇이 꺼진 사이 판 코인을 '유령'으로 지우지 않고 매도로 기록하려고."""
    import datetime as _dt
    import urllib.parse
    if not markets:
        return {}
    params = {"state": "done", "limit": 100, "order_by": "desc"}
    qs = urllib.parse.urlencode(params)
    try:
        if get is None:
            import requests
            get = lambda: requests.get("https://api.upbit.com/v1/orders/closed?" + qs,  # noqa: E731
                                       headers=cbot._get_headers(qs), timeout=10).json()
        orders = get()
    except Exception as e:
        print(f"⚠️ 업비트 최근 매도 조회 실패: {e}")
        return {}
    if not isinstance(orders, list):
        return {}
    since = (_dt.datetime.now() - _dt.timedelta(days=days)).isoformat(timespec="seconds")
    acc = {}
    for o in orders:
        m = o.get("market")
        if o.get("side") != "ask" or m not in markets or (o.get("created_at") or "")[:19] < since:
            continue
        try:
            v, f = float(o.get("executed_volume") or 0), float(o.get("executed_funds") or 0)
        except (TypeError, ValueError):
            continue
        if v > 0 and f > 0:
            tv, tf = acc.get(m, (0.0, 0.0))
            acc[m] = (tv + v, tf + f)
    return {m: (f / v, v) for m, (v, f) in acc.items()}


def sync_positions_upbit(
    cbot,
    db_path: str,
    notify_fn: Callable,
    bot_type: str = "cbot",
) -> dict:
    """
    실계좌(업비트) ↔ DB 정합성 체크 및 자동 정리. (cbot 전용)

    ★ sync_positions()(KIS 전용)와 분리한 이유:
    - cbot은 KisAPI 인스턴스가 없음 — 업비트 REST API + JWT 인증 사용
      (api.token / api._issue_token() 같은 KIS 전용 속성이 존재하지 않음)
    - cbot의 trades 테이블은 종목 컬럼명이 code가 아니라 market
      (예: "KRW-BTC") — 동일 SQL을 그대로 재사용할 수 없음
    - 과거엔 cbot.run()이 sync_positions(self, ...)로 KIS용 함수를
      그대로 호출해 api.token 접근 시 AttributeError가 발생, 매번
      try/except로 조용히 무시되어 사실상 한 번도 동작하지 않았음

    cbot: CoinBot 인스턴스. get_current_positions()를 제공해야 함
          (반환 형식: {"KRW-BTC": {"entry_price", "qty", ...}, ...})
    반환: 정리된 실계좌 포지션 dict
    """
    print(f"🔍 [{bot_type}] 실계좌(업비트) ↔ DB 정합성 체크 중...")

    # 1. 실계좌(업비트) 조회 — 업비트는 JWT를 매 요청마다 새로 만들어
    #    쓰므로 KIS처럼 토큰 캐시/재발급 로직이 필요 없음
    try:
        real_pos = cbot.get_current_positions()
    except Exception as e:
        print(f"⚠️ 실계좌 조회 실패: {e}")
        return {}

    if real_pos is None:
        print("⚠️ 실계좌 조회 실패(None) — 이번엔 건너뜀")
        return None
    print(f"   실계좌: {len(real_pos)}종목 — {list(real_pos.keys())}")

    # 2. DB 미매도 레코드 조회 (★ market 컬럼 — code 아님)
    db_pos = {}
    try:
        conn = sqlite3.connect(db_path, timeout=10)
        rows = conn.execute("""
            SELECT id, market, buy_price, qty
            FROM trades
            WHERE sell_price IS NULL
            ORDER BY buy_time
        """).fetchall()
        conn.close()
        for row_id, market, buy_price, qty in rows:
            if market not in db_pos:
                db_pos[market] = []
            db_pos[market].append((row_id, buy_price, qty))
    except Exception as e:
        print(f"⚠️ DB 조회 실패: {e}")
        return real_pos

    print(f"   DB 미매도: {len(db_pos)}종목 — {list(db_pos.keys())}")

    # 3. 실계좌에 없는 DB 레코드 — ★ 2026-11-06: sync_positions(한투, 10-28)와 같이, 봇이 꺼진 사이 판 것이면
    #   삭제하지 말고 매도로 기록(업비트 최근 3일 체결 매도에 있을 때). 매도가 안 보일 때만 삭제.
    ghost_markets = [m for m in db_pos if m not in real_pos]
    sold = recent_sales_upbit(cbot, ghost_markets) if ghost_markets else {}
    if sold:
        import datetime as _dt
        now = _dt.datetime.now().isoformat(timespec="seconds")
        try:
            conn = sqlite3.connect(db_path, timeout=10)
            for market, (price, _q) in sold.items():
                for row_id, buy_price, qty in db_pos[market]:
                    rate = (price - buy_price) / buy_price * 100 if buy_price else 0
                    conn.execute("UPDATE trades SET sell_price=?, sell_time=?, profit_rate=?, profit_krw=?, sell_reason=? "
                                 "WHERE id=?", (price, now, rate, (price - buy_price) * (qty or 0),
                                                "수동매도(봇 꺼진 사이 감지)", row_id))
                    _master_offline_sell(bot_type, db_path, row_id, market, buy_price, price, qty, now)
                print(f"   📝 매도 기록: {market} @{price:,.4f} — 봇 꺼진 사이 매도(업비트 체결로 확인)")
            conn.commit()
            conn.close()
            notify_fn(f"📝 [{bot_type}] 봇 꺼진 사이 매도된 코인 기록: {', '.join(sold)}", critical=False)
        except Exception as e:
            print(f"⚠️ 매도 기록 실패: {e}")
        ghost_markets = [m for m in ghost_markets if m not in sold]
    if ghost_markets:
        try:
            conn = sqlite3.connect(db_path, timeout=10)
            for market in ghost_markets:
                ids = [str(r[0]) for r in db_pos[market]]
                conn.execute(
                    f"DELETE FROM trades WHERE id IN ({','.join(ids)})"
                )
                print(f"   🗑️ DB 정리: {market} ({len(ids)}건) — 실계좌에 없음")
            conn.commit()
            conn.close()
            notify_fn(
                f"🔧 [{bot_type}] DB 정합성 정리\n"
                f"실계좌에 없는 미매도 레코드 삭제: {', '.join(ghost_markets)}",
                critical=False,
            )
        except Exception as e:
            print(f"⚠️ DB 정리 실패: {e}")

    # 4. 실계좌에 있는데 DB에 없는 코인 → 경고 + 자동 추가
    missing_markets = [m for m in real_pos if m not in db_pos]
    if missing_markets:
        print(f"   ⚠️ DB 누락 종목: {missing_markets} (수동매수 또는 기록 누락)")
        notify_fn(
            f"⚠️ [{bot_type}] DB 누락 종목 발견\n"
            f"{', '.join(missing_markets)} — 수동매수 또는 기록 누락\n"
            f"매도 체크는 정상 작동하나 복기/성과에서 누락될 수 있어요",
            critical=False,
        )
        try:
            conn = sqlite3.connect(db_path, timeout=10)
            for _m in missing_markets:
                _entry = real_pos[_m].get("entry_price", 0)
                _qty   = real_pos[_m].get("qty", 0)
                if _entry > 0 and _qty > 0:
                    conn.execute(
                        "INSERT INTO trades (market, buy_price, qty, buy_time) "
                        "VALUES (?,?,?,datetime('now','localtime'))",
                        (_m, _entry, _qty)
                    )
                    print(f"   ✅ DB 자동 추가: {_m} ({_entry:,.0f}원 × {_qty})")
            conn.commit()
            conn.close()
        except Exception as _e:
            print(f"⚠️ DB 자동 추가 오류: {_e}")

    # 5. 수량 불일치 체크 (코인은 소수점 보유 가능 — 부동소수 오차 허용)
    QTY_TOLERANCE = 1e-6
    for market in real_pos:
        if market not in db_pos:
            continue
        real_qty = real_pos[market].get("qty", 0)
        db_qty   = sum(r[2] for r in db_pos[market])
        if abs(real_qty - db_qty) > QTY_TOLERANCE:
            print(f"   ⚠️ 수량 불일치 {market}: 실계좌={real_qty} DB={db_qty}")
            try:
                conn = sqlite3.connect(db_path, timeout=10)
                last_id = db_pos[market][-1][0]
                if len(db_pos[market]) > 1:
                    old_ids = [str(r[0]) for r in db_pos[market][:-1]]
                    conn.execute(
                        f"DELETE FROM trades WHERE id IN ({','.join(old_ids)})"
                    )
                conn.execute(
                    "UPDATE trades SET qty=? WHERE id=?",
                    (real_qty, last_id)
                )
                conn.commit()
                conn.close()
                print(f"   ✅ 수량 보정: {market} {db_qty} → {real_qty}")
            except Exception as e:
                print(f"⚠️ 수량 보정 실패: {e}")

    print(f"✅ [{bot_type}] DB 정합성 체크 완료")

    # ★ buy_date 복원 — DB trades 테이블의 buy_time 기준
    import datetime as _dt_sync
    _today = _dt_sync.date.today()
    MAX_HOLD_DAYS = 30
    try:
        conn = sqlite3.connect(db_path, timeout=10)
        tables = [r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
        if "trades" not in tables:
            conn.close()
            return real_pos
        for market in real_pos:
            row = conn.execute("""
                SELECT buy_time FROM trades
                WHERE market=? AND sell_price IS NULL
                ORDER BY buy_time ASC LIMIT 1
            """, (market,)).fetchone()
            if row and row[0]:
                buy_date_str = str(row[0])[:10]
                try:
                    buy_dt = _dt_sync.date.fromisoformat(buy_date_str)
                    days_held = (_today - buy_dt).days
                    if days_held > MAX_HOLD_DAYS:
                        real_pos[market]["buy_date"] = _today.isoformat()
                        print(f"   ⚠️ buy_date 오염 감지: {market} ({buy_date_str}, {days_held}일) → 오늘로 리셋")
                    else:
                        real_pos[market]["buy_date"] = buy_date_str
                        print(f"   📅 buy_date 복원: {market} → {buy_date_str} ({days_held}일 보유)")
                except Exception:
                    real_pos[market]["buy_date"] = _today.isoformat()
                    print(f"   ⚠️ buy_date 파싱 실패: {market} → 오늘로 리셋")
            else:
                real_pos[market]["buy_date"] = _today.isoformat()
                print(f"   📅 buy_date 없음: {market} → 오늘로 설정")
        conn.close()
    except Exception as e:
        print(f"⚠️ buy_date 복원 오류: {e}")

    return real_pos
