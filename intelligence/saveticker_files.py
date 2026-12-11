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


def morning_material(day: datetime.date = None, pdf_dir: str = PDF_DIR, limit: int = 3500) -> str:
    """날씨판 1차 재료: 마감 리포트(앞부분 시황 위주) + 장전 리포트 PDF(앞부분). 없으면 ''."""
    day = day or datetime.date.today()
    parts = []
    lc = latest_close(day, pdf_dir)
    if lc:
        t = re.sub(r"\n{3,}", "\n\n", text_of(lc[1]))
        parts.append(f"[세이브티커 마감 리포트 — 미국 {lc[0].month}/{lc[0].day} 장]\n{t[:limit]}")
    # ★ 12-10 대장 "장전은 22:30~23:00에 나와(미장 시작 전), 마감은 06~08:30 — 장전은 1차, 마감은 최종 판정에": 'D일' 장전 PDF는
    #   D일 밤에 나오는데 예전엔 아침에 '오늘(D+1) 날짜' PDF를 찾아 늘 없었음(장전이 날씨판에 한 번도 안 들어감) → 어젯밤(전 거래일) 것
    pd = prev_us_day(day)
    pre = preopen_pdf(pd, pdf_dir)
    if pre:
        t = re.sub(r"[ \t]{2,}", " ", re.sub(r"\n{2,}", "\n", text_of(pre)))
        parts.append(f"[세이브티커 장전 리포트 — {pd.month}/{pd.day} 밤 발행(미국 장 시작 전)]\n{t[:limit]}")
    return "\n\n".join(parts)
