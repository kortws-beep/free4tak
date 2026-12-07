"""
trade_accounts.py — 매매 계좌 목록 한 곳 (2026-12-07, 아라 리나 리뷰·대장 "나중에 3호 봇으로 떼기 쉽게")
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
12-07 아라 리뷰: 스윙 계좌(@s)가 대시보드 /lina·`해제` 명령·sbot 매수 루프에서 따로따로 빠져 있었음
(새 계좌를 붙일 때 파일마다 손으로 넣다 보니 한쪽만 빠짐). → 계좌 정의를 여기 하나로 모으고 리나·대시보드가 같이 씀.
  kiwoom  키움(대장 수동·장기 보유)      등록 키 '코드'    글자 K
  daybot  한투 데이봇 계좌               등록 키 '코드@d'  글자 D
  swing   한투 스윙(sbot) 계좌           등록 키 '코드@s'  글자 S
나중에 3호 봇(수동매매 감시·매매 전담, 12-19 평가 뒤)으로 떼어낼 때 이 파일을 그대로 가져가면 됨.
"""
import os

ACCOUNTS = {
    "kiwoom": {"label": "키움", "long": "키움", "letter": "K", "suffix": ""},
    "daybot": {"label": "데이봇", "long": "한투 데이봇 계좌", "letter": "D", "suffix": "@d"},
    "swing": {"label": "스윙", "long": "한투 스윙(sbot) 계좌", "letter": "S", "suffix": "@s"},
}
ORDER = ("kiwoom", "daybot", "swing")


def wkey(code: str, account: str = "kiwoom") -> str:
    """리나 등록 키 — 키움은 '코드', 한투는 '코드@d'·'코드@s'."""
    return code + ACCOUNTS.get(account, ACCOUNTS["kiwoom"])["suffix"]


def account_of_key(key: str, w: dict = None) -> str:
    if isinstance(w, dict) and w.get("account") in ACCOUNTS:
        return w["account"]
    for a, v in ACCOUNTS.items():
        if v["suffix"] and key.endswith(v["suffix"]):
            return a
    return "kiwoom"


def keys_for(code: str) -> list:
    """한 종목이 계좌별로 가질 수 있는 등록 키 전부."""
    return [wkey(code, a) for a in ORDER]


def label(account: str, long: bool = False) -> str:
    a = ACCOUNTS.get(account or "kiwoom", ACCOUNTS["kiwoom"])
    return a["long" if long else "label"]


def kis_for(account: str):
    """계좌별 한투 API — daybot(기본 키) / swing(sbot 계좌 KIS_*2). 키움은 None."""
    from kis_api import KisAPI
    if account == "swing":
        return KisAPI(appkey=os.getenv("KIS_APPKEY2"), secret=os.getenv("KIS_SECRET2"),
                      cano=os.getenv("KIS_CANO2"), acnt=os.getenv("KIS_ACNT_PRDT_CD2"))
    if account == "daybot":
        return KisAPI()
    return None
