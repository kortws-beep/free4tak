"""
youtube_count.py — 유튜브 추천 '횟수' 세는 규칙 한 곳 (2026-12-05, 대장)
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
대장(12-05): "전문가·애널들이 교차 출연해서 그 넘이 그 넘인 경우가 많아 — 2일 이내 동일 전문가가 다른 방송에서
같은 종목을 추천했을 경우 카운트에서 제외하자."
  · 같은 종목 추천 기록 [(날짜, 채널, 전문가)]을 날짜순으로 보면서,
    이미 센 추천 중에 '같은 전문가 + 다른 채널 + 2일 이내'가 있으면 이번 것은 안 셈(같은 사람 같은 의견).
  · 전문가 이름을 모르는(빈칸) 추천은 예전처럼 그냥 셈.
쓰는 곳: core/candidate_pool.py(sbot 매매 후보 2회↑), intelligence/youtube_stock_monitor.py(리포트 횟수)
"""
import datetime
import re

DUP_EXPERT_DAYS = 2


# ★ 12-21 대장 정정 — 화면 판독(AI)이 자주 틀리는 출연자 이름 → 바른 이름
EXPERT_FIX = {"이창왕": "이창원", "이조호": "이주호"}   # ★ 12-23 이코노보이스 이주호 대표


def fix_expert(name) -> str:
    """원문(직함 포함) 그대로 두고 이름만 바로잡음 — '이창왕 대표' → '이창원 대표'."""
    s = name or ""
    for bad, good in EXPERT_FIX.items():
        s = s.replace(bad, good)
    return s


def norm_expert(name) -> str:
    """'이권희 대표' '이권희대표님' → '이권희'. 사람 이름(한글 2~4자)이 아니면 ''."""
    s = re.sub(r"\s+", "", fix_expert(name))
    s = re.sub(r"(대표|위원|전문가|팀장|본부장|이사|부장|센터장|연구원|애널리스트|소장|원장|님)+$", "", s)
    return s if re.fullmatch(r"[가-힣]{2,4}", s) and s not in ("모름", "없음", "알수없음", "진행자", "앵커") else ""


def _d(s):
    return datetime.date.fromisoformat(s[:10])


def counted(rows) -> list:
    """rows: [(pick_date, channel, expert)] → 셀 것만 남긴 같은 형태 리스트(날짜순)."""
    kept = []
    for date, ch, ex in sorted(rows, key=lambda r: r[0]):
        e = norm_expert(ex)
        if e and any(k_e == e and k_ch != ch and abs((_d(date) - _d(k_d)).days) <= DUP_EXPERT_DAYS
                     for k_d, k_ch, k_e in kept):
            continue
        kept.append((date, ch, e))
    return kept
