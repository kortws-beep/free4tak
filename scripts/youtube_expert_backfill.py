"""youtube_expert_backfill.py — 지난 유튜브 추천에 '추천한 전문가' 이름 채우기 (2026-12-05, 1회성)
저장된 라이브 전사문(logs/youtube_live/날짜/채널_시작-끝.txt)에서 추천 저장 시각 직전에 끝난 구간을 찾아
그 종목 주변 글(없으면 구간 전체)을 AI(유튜브 모니터와 같은 Haiku)에 물어봄.
실행: venv/bin/python scripts/youtube_expert_backfill.py [--dry]
"""
import glob
import os
import sqlite3
import sys
from concurrent.futures import ThreadPoolExecutor

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for d in ("core", "intelligence"):
    sys.path.insert(0, os.path.join(BASE, d))
import youtube_stock_monitor as M  # noqa: E402

HANDLE = {v: k for k, v in M.CHANNELS.items()}
TDIR = os.path.join(BASE, "logs", "youtube_live")


def chunk_text(date, handle, hhmm):
    best = None
    for f in glob.glob(os.path.join(TDIR, date, f"{handle}_*.txt")):
        end = os.path.basename(f).rsplit("-", 1)[1][:4]
        if end <= hhmm and (best is None or end > best[0]):
            best = (end, f)
    return open(best[1], encoding="utf-8").read() if best else ""


def window(text, name):
    i = text.find(name)
    if i < 0:
        return text[-12000:]
    return text[max(0, i - 6000): i + 3000]


def main(dry):
    llm = M._get_llm_client()
    c = sqlite3.connect(M.DB_PATH, timeout=10)
    rows = c.execute("SELECT id, pick_date, stock_name, channel, created_at FROM youtube_picks "
                     "WHERE COALESCE(expert,'')='' AND channel IN (?,?)", tuple(HANDLE)).fetchall()
    jobs = []
    for pid, d, n, ch, ca in rows:
        t = chunk_text(d, HANDLE[ch], (ca or "")[11:16].replace(":", ""))
        if t:
            jobs.append((pid, n, ch, window(t, n)))
    print(f"대상 {len(rows)}건 · 전사문 찾음 {len(jobs)}건")
    if dry:
        return
    with ThreadPoolExecutor(4) as ex:
        res = list(ex.map(lambda j: (j[0], j[1], j[2], M.find_expert(j[1], j[3], llm)), jobs))
    for pid, n, ch, e in res:
        if e:
            c.execute("UPDATE youtube_picks SET expert=? WHERE id=?", (e, pid))
    c.commit()
    got = [r for r in res if r[3]]
    print(f"이름 채움 {len(got)}/{len(jobs)}")
    for pid, n, ch, e in got[:15]:
        print(f"  {n} · {ch[:4]} · {e}")


if __name__ == "__main__":
    main("--dry" in sys.argv)
