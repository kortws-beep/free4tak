"""
counter_pick.py — `!반작용`: AI 안 묻은 섹터에 `!반도체`(김태성 전략) 기준 적용 (2026-12-01, 대장)
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
대장(12-01): "!반도체의 반대 개념으로 AI가 안 묻은 섹터 중 !반도체 개념을 적용해서 어떤 종목이 나오는지 보게 — !반작용"
  · 기준은 `!반도체`와 똑같음(intelligence/semi_pick.py 재사용):
      6개월 고점 대비 💎 -50%↓ & 올해 영업이익 증가 = 추가매수 검토 / 👀 -30~-50% 지켜보기 / 이익 감소는 교체 후보
  · 대상만 다름: 한투 관심그룹 중 AI 바람과 거리가 먼 분야(2차전지·조선·철강·방산·우주·통신·바이오·화장품·
    미용의료기기·방패(통신담배·식음료·유통패션·보험금융)·여행레저·보안·엔터·코인)
  · AI 묻은 분야(반도체·전력·원전·신재생·로봇)에 한 번이라도 들어 있는 종목은 뺌 — 섞인 그룹(new·isee5·SUB)도 안 씀
  · S7 대형주(삼성전자·하이닉스 등)도 뺌(!반도체와 같음)
매매는 대장 판단 — 신호 아님.
"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
import semi_pick  # noqa: E402

AI_PREFIX = ("반도체", "전력", "원전", "신재생", "로봇")
MIXED = {"new", "isee5", "SUB"}
TITLE = "⚖️ **반작용 — AI 안 묻은 섹터 선별** {now} (!반도체 기준 · 관심그룹 비AI 분야 {n}종목 · 6개월 고점 대비 · 매매는 대장 판단)"


def is_ai(group: str) -> bool:
    return group.startswith(AI_PREFIX)


def universe(groups: dict) -> dict:
    """{(code, name): [분야...]} — 비AI 분야 종목, AI 분야와 겹치면 제외."""
    import kr_heatmap
    ai_codes = {c for g, v in groups.items() if is_ai(g) for c, _ in v}
    out = {}
    for g, v in groups.items():
        if g in MIXED or is_ai(g):
            continue
        for code, n in v:
            if code in ai_codes or code in kr_heatmap.S7_CODES:
                continue
            out.setdefault((code, n), []).append(g)
    return out


def candidates(**kw) -> list:
    return semi_pick.candidates(uni_fn=universe, **kw)


def report() -> str:
    rows = candidates()
    return semi_pick.format_rows(rows, semi_pick.holdings_view(rows), title=TITLE, hold_label="비AI 분야")


if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv(os.path.join(os.path.dirname(_HERE), ".env"))
    print(report())
