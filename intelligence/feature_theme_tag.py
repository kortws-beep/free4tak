"""
feature_theme_tag.py — 대장 수기 특징주 '이유'에 테마 붙이기 (2026-12-12, 대장 '월별 테마 달력' 방향타 자료)
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
news_ledger.db manual_feature(대장 수기 특징주 2019~2025, 1.5만 건)의 '이유' 글을 하이쿠가 읽고 테마 이름 하나(+있으면 둘째)를 붙인다.
테마 이름은 대장 월별 테마 그림(season_themes.THEMES)과 지금 주력 분야 목록에서 고르게 하고, 없으면 짧게 새로 짓게 함.
결과: news_ledger.db manual_theme(row_no, theme, theme2, model). 다시 돌리면 안 붙은 줄만 이어서. 매매 안 씀(참조용).
실행: venv/bin/python intelligence/feature_theme_tag.py [최대 줄 수]
"""
import json
import os
import re
import sqlite3
import sys
from concurrent.futures import ThreadPoolExecutor

_HERE = os.path.dirname(os.path.abspath(__file__))
_BASE = os.path.dirname(_HERE)
sys.path[:0] = [_HERE, os.path.join(_BASE, "core")]
import news_ledger  # noqa: E402
import season_themes  # noqa: E402

MODEL = "claude-haiku-5-5"
BATCH = 60
NOW_THEMES = ["반도체", "AI·데이터센터", "로봇", "2차전지", "전력·원전", "조선", "방산", "바이오·신약", "의료기기", "화장품", "게임",
              "엔터·미디어", "금융·증권", "지주사", "건설", "자동차·부품", "해운", "철강·소재", "화학", "통신", "유통·소비", "음식료",
              "정치·인맥", "남북경협", "코로나 진단·치료", "백신", "수소", "5G", "디스플레이", "우주항공", "자사주·주주환원", "실적",
              "수주·공급계약", "인수합병·최대주주", "무상증자·액면분할", "신규상장"]
VOCAB = list(dict.fromkeys(list(season_themes.THEMES) + NOW_THEMES))


def _db():
    c = news_ledger._db()
    c.execute("CREATE TABLE IF NOT EXISTS manual_theme (row_no INTEGER PRIMARY KEY, theme TEXT, theme2 TEXT, model TEXT)")
    return c


def _ask(rows):
    import anthropic
    from common_utils import extract_claude_text
    lines = "\n".join(f"{r} | {n} | {(why or '')[:220].replace(chr(10), ' ')}" for r, n, why in rows)
    prompt = f"""한국 주식 '특징주' 기록이야. 줄마다 '번호 | 종목 | 오른(내린) 이유'. 이유를 보고 테마를 붙여 줘.
- theme: 가장 맞는 테마 하나. 아래 목록에서 고르고, 맞는 게 없으면 6글자 안쪽으로 짧게 새로 지어(예: '탈모치료제').
- theme2: 둘째 테마가 분명할 때만(없으면 빈 문자열).
- 이유가 '알수없음'·종목 설명뿐이면 theme='모름'.
목록: {', '.join(VOCAB)}
JSON 배열만 답해: [{{"n": 번호, "theme": "...", "theme2": "..."}}, ...]

{lines}"""
    # ★ max_tokens 넉넉히 + 생각 짧게(effort low) — 4000이면 생각이 한도를 다 먹어 JSON이 잘림(반복 버그 패턴 6)
    res = anthropic.Anthropic().messages.create(model=MODEL, max_tokens=8000, output_config={"effort": "low"},
                                                messages=[{"role": "user", "content": prompt}])
    try:
        import ai_usage
        ai_usage.record(res, "feature_theme_tag:특징주 테마 붙이기")
    except Exception:
        pass
    m = re.search(r"\[.*\]", extract_claude_text(res), re.S)
    return json.loads(m.group(0)) if m else []


def run(limit: int = None) -> int:
    c = _db()
    todo = c.execute("SELECT row_no, name, reason FROM manual_feature WHERE row_no NOT IN (SELECT row_no FROM manual_theme) "
                     "ORDER BY row_no").fetchall()
    c.close()
    if limit:
        todo = todo[:limit]
    batches = [todo[i:i + BATCH] for i in range(0, len(todo), BATCH)]
    done = 0

    def work(b):
        try:
            return b, _ask(b)
        except Exception as e:
            print(f"⚠️ 묶음 실패({b[0][0]}~): {e}", flush=True)
            return b, []

    with ThreadPoolExecutor(4) as ex:
        for i, (b, out) in enumerate(ex.map(work, batches)):
            ok = {r for r, *_ in b}
            c = _db()
            for o in out:
                try:
                    n = int(o.get("n"))
                except (TypeError, ValueError):
                    continue
                if n in ok:
                    c.execute("INSERT OR REPLACE INTO manual_theme VALUES (?,?,?,?)",
                              (n, (o.get("theme") or "모름").strip(), (o.get("theme2") or "").strip(), MODEL))
                    done += 1
            c.commit()
            c.close()
            if i % 20 == 0:
                print(f"{i + 1}/{len(batches)} 묶음 · 붙임 {done}", flush=True)
    return done


if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv(os.path.join(_BASE, ".env"))
    n = run(int(sys.argv[1]) if len(sys.argv) > 1 else None)
    print(f"✅ 테마 붙임 {n}줄")
