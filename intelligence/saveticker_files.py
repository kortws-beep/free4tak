"""
saveticker_files.py — 대장이 받아 두는 세이브티커 자료 읽기 (2026-11-29, 대장)
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
대장: "날씨 판단하기 전에 장전 리포트(PDF)·장마감 리포트(ODT)를 새벽 5~6시에 다운로드 폴더에 받아 두면 참조가 되지 않을까?"
세이브티커는 봇 접속을 막아 서버가 직접 못 읽음(우회 안 함) → 대장이 받아 둔 파일만 읽는다.
  · 장전 리포트: ~/다운로드 'YYYY년 M월 D일 (요일).pdf' — 정규장 날만, 전날 밤 미국 지표·시황
  · 마감 리포트: ~/다운로드 '...마감...' 이 들어간 .odf·.odt(또는 .txt) — 대장 이름 규칙 '20261127마감.odf'(26년 11월 27일·2026-11-27도 됨)
    대장이 텍스트를 LibreOffice로 저장. 미장 마감 날짜(미국 날짜) 기준.
쓰는 곳: news_weather.py 1차(07:10 날씨판) 판단 재료 · event_hub [경제지표] 수집 · logs/saveticker_close/날짜.txt 보관.
"""
import datetime
import glob
import os
import re
import subprocess
import zipfile

PDF_DIR = os.path.expanduser("~/다운로드")
ARCHIVE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs", "saveticker_close")
ARCHIVE_PRE = os.path.join(os.path.dirname(ARCHIVE), "saveticker_preopen")   # ★ 12-12 장전 PDF 글자도 보관(아라 제안)


def date_in_name(name: str):
    b = os.path.basename(name)
    m = (re.search(r"(\d{4}|\d{2})\s*년\s*(\d{1,2})\s*월\s*(\d{1,2})\s*일", b) or re.search(r"(20\d{2})[-.](\d{1,2})[-.](\d{1,2})", b)
         or re.search(r"(20\d{2})(\d{2})(\d{2})", b))          # ★ 11-29 대장 이름 규칙 '20261129마감.odf'
    if not m:
        return None
    y = int(m.group(1))
    y = y + 2000 if y < 100 else y
    try:
        return datetime.date(y, int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None


def text_of(path: str) -> str:
    try:
        if path.lower().endswith(".pdf"):
            return subprocess.run(["pdftotext", "-layout", path, "-"], capture_output=True, text=True, timeout=60).stdout
        if path.lower().endswith((".odt", ".odf")) and zipfile.is_zipfile(path):     # .odf로 저장해도 같은 오픈문서 묶음
            with zipfile.ZipFile(path) as z:
                xml = z.read("content.xml").decode("utf-8", "ignore")
            xml = re.sub(r"<text:(p|h)[^>]*>", "\n", xml)
            xml = re.sub(r"<text:tab/>", "\t", xml)
            xml = re.sub(r"<text:s(?: text:c=\"(\d+)\")?/>", lambda m: " " * int(m.group(1) or 1), xml)
            txt = re.sub(r"<[^>]+>", "", xml)
            return (txt.replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&").replace("&quot;", '"')
                    .replace("&apos;", "'")).strip()
        with open(path, encoding="utf-8", errors="ignore") as f:
            return f.read()
    except Exception as e:
        print(f"⚠️ 세이브 파일 읽기 실패 {os.path.basename(path)}: {e}")
        return ""


def preopen_pdf(day: datetime.date, pdf_dir: str = PDF_DIR):
    """그날(한국) 장전 리포트 PDF 경로(없으면 None)."""
    for p in glob.glob(os.path.join(pdf_dir, "*.pdf")):
        if "마감" not in os.path.basename(p) and date_in_name(p) == day:
            return p
    return None


def close_files(pdf_dir: str = PDF_DIR) -> list:
    """마감 리포트 파일들 [(미장 날짜, 경로)] 날짜순."""
    out = []
    for ext in ("odt", "odf", "txt", "pdf"):
        for p in glob.glob(os.path.join(pdf_dir, f"*.{ext}")):
            if "마감" in os.path.basename(p):
                d = date_in_name(p)
                if d:
                    out.append((d, p))
    return sorted(out)


def prev_us_day(day: datetime.date) -> datetime.date:
    """한국 day 아침 기준 '어젯밤 미국 장' 날짜 — 전날, 월요일이면 금요일(미국 휴장일은 따로 안 봄)."""
    d = day - datetime.timedelta(days=1)
    while d.weekday() >= 5:
        d -= datetime.timedelta(days=1)
    return d


MW_DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "money_weather.db")
MAX_SESSIONS = 4
US_FIXED_HOLIDAYS = {(1, 1), (7, 4), (12, 25)}   # 날짜가 정해진 미국 휴장(신정·독립기념일·성탄) — 옮겨 쉬는 날·추수감사절 등은 '휴장이면 무시'


def last_kr_day(day: datetime.date, db: str = None) -> datetime.date:
    """★ 12-31 대장 "우리장은 쉬지만 미장은 오늘도 해 — 1-4 날씨판은 12-30·12-31 장전·마감 리포트를 다 봐야": 한국 day 전의 마지막 우리 장 날.
    날씨판 DB 코스피 일봉(^KS11 — 12-30~ LS t1514로 채움) 중 day 앞 마지막 날(7일 안) · 못 읽으면 직전 평일(예전 셈법)."""
    try:
        import sqlite3
        c = sqlite3.connect(f"file:{db or MW_DB}?mode=ro", uri=True, timeout=5)
        r = c.execute("SELECT MAX(date) FROM global_daily WHERE symbol='^KS11' AND date<? AND date>=?",
                      (day.isoformat(), (day - datetime.timedelta(days=7)).isoformat())).fetchone()
        c.close()
        if r and r[0]:
            return datetime.date.fromisoformat(r[0])
    except Exception:
        pass
    return prev_us_day(day)


def us_sessions(day: datetime.date, db: str = None) -> list:
    """한국 day 아침까지 우리 장이 쉬는 사이 열렸을 수 있는 미국 장 날짜들(오래된 순) = 직전 우리 장 날 ~ 어제의 평일, 최대 4개.
    평소엔 [어제](월요일이면 [금요일]) — 예전과 같음. 미국 휴장일은 파일이 없어 저절로 빠짐."""
    d, out = last_kr_day(day, db), []
    while d < day:
        if d.weekday() < 5 and (d.month, d.day) not in US_FIXED_HOLIDAYS:
            out.append(d)
        d += datetime.timedelta(days=1)
    return out[-MAX_SESSIONS:] or [prev_us_day(day)]


def latest_close(day: datetime.date, pdf_dir: str = PDF_DIR, within: int = 4):
    """한국 day 아침에 볼 마감 리포트 = 어젯밤 미국 장(prev_us_day) 것만. (날짜, 경로) 또는 None.
    ★ 12-02 버그: 'within일 안 가장 최근'이라 11-30 마감 파일이 없던 12-01 아침에 11-27(4일 전) 마감을 오늘 것처럼 읽음
      → 어젯밤 것 아니면 안 씀(세이브가 07:36처럼 늦게 올리는 날은 그냥 빠짐). within은 호환용(안 씀)."""
    want = prev_us_day(day)
    c = [(d, p) for d, p in close_files(pdf_dir) if d == want]
    return c[-1] if c else None


def archive_close(pdf_dir: str = PDF_DIR) -> int:
    """마감 리포트를 logs/saveticker_close/날짜.txt로 보관(이미 있으면 건너뜀)."""
    os.makedirs(ARCHIVE, exist_ok=True)
    n = 0
    for d, p in close_files(pdf_dir):
        dst = os.path.join(ARCHIVE, f"{d.isoformat()}.txt")
        if os.path.exists(dst):
            continue
        t = text_of(p)
        if t:
            with open(dst, "w", encoding="utf-8") as f:
                f.write(f"[출처 파일] {os.path.basename(p)}\n{t}")
            n += 1
    return n


def archive_preopen(pdf_dir: str = PDF_DIR, archive: str = None) -> int:
    """★ 12-12 장전 리포트 PDF 글자를 logs/saveticker_preopen/날짜.txt로 보관(이미 있으면 건너뜀) — 대장이 다운로드 폴더를
    정리해도 나중에 다시 채점·검증할 수 있게. 그림 페이지(주간 일정 등)는 글자가 없어 event_hub가 따로 읽음."""
    archive = archive or ARCHIVE_PRE
    os.makedirs(archive, exist_ok=True)
    n = 0
    for p in glob.glob(os.path.join(pdf_dir, "*.pdf")):
        if "마감" in os.path.basename(p):
            continue
        d = date_in_name(p)
        if not d:
            continue
        dst = os.path.join(archive, f"{d.isoformat()}.txt")
        if os.path.exists(dst):
            continue
        t = text_of(p)
        if t:
            with open(dst, "w", encoding="utf-8") as f:
                f.write(f"[출처 파일] {os.path.basename(p)}\n{t}")
            n += 1
    return n


def morning_material(day: datetime.date = None, pdf_dir: str = PDF_DIR, limit: int = 3500, db: str = None) -> str:
    """날씨판 1차 재료: 마감 리포트(앞부분 시황 위주) + 장전 리포트 PDF(앞부분). 없으면 ''.
    ★ 12-31 대장: 우리 장이 쉰 사이 미국 장이 여러 번이면(연휴) 그 장마다 장전·마감을 오래된 순으로 다 넣음(us_sessions) —
      1-4(월) 아침 = 12-30·12-31 미국 장(1-1은 미국도 휴장 → 파일 없음). 여러 장이면 장마다 글자 수를 나눠 줄임."""
    day = day or datetime.date.today()
    sessions = us_sessions(day, db)
    lim = limit if len(sessions) <= 1 else max(1500, int(limit * 2 / len(sessions)))
    closes = {d: p for d, p in close_files(pdf_dir)}
    parts = []
    for sd in sessions:
        # ★ 12-10 대장 "장전은 22:30~23:00에 나와(미장 시작 전), 마감은 06~08:30": 'D일' 장전 PDF = D일 밤(미국 D장 시작 전)
        pre = preopen_pdf(sd, pdf_dir)
        if pre:
            t = re.sub(r"[ \t]{2,}", " ", re.sub(r"\n{2,}", "\n", text_of(pre)))
            parts.append(f"[세이브티커 장전 리포트 — {sd.month}/{sd.day} 밤 발행(미국 장 시작 전)]\n{t[:lim]}")
        cp = closes.get(sd)
        if cp:
            t = re.sub(r"\n{3,}", "\n\n", text_of(cp))
            parts.append(f"[세이브티커 마감 리포트 — 미국 {sd.month}/{sd.day} 장]\n{t[:lim]}")
    if len(sessions) > 1 and parts:
        parts.insert(0, f"※ 우리 장이 {last_kr_day(day, db).month}/{last_kr_day(day, db).day} 뒤 쉬는 동안 열린 미국 장 "
                        + "·".join(f"{d.month}/{d.day}" for d in sessions) + "의 리포트를 오래된 순으로 붙임(휴장인 날은 파일 없음)")
    return "\n\n".join(parts)
