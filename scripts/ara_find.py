"""
ara_find.py — 아라(제미나이) 전용 안전한 읽기 도구 (2026-12-16, 대장·아라)
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
아라 앱엔 검색(grep)·끝줄 보기(tail)·시각(date) 도구가 없고, 셸 rg를 열면 '읽기 금지 목록'(.env·토큰)을
비켜 갈 수 있어서 12-16에 뺐다. 대신 금지 파일을 **처음부터 못 보게 만든** 작은 도구 하나만 허용한다.
  · find  낱말 [하위폴더]   → stock_bot 코드·문서(.py .md .sh .service .sql)에서 '파일:줄: 내용' (최대 200줄)
  · tail  logs/파일 [줄수]  → logs/ 폴더 안 로그의 끝 N줄(최대 500)
  · now                    → 지금 KST 날짜·요일·시각
지키는 것: 아래 금지 이름·폴더는 절대 열지 않음 · stock_bot 밖 경로·심볼릭 링크로 빠져나가기 막음 ·
  키처럼 생긴 글자는 가림. 아라는 stock_bot에 못 쓰므로 이 도구를 고칠 수도 없다(고치기는 누리).
실행:  /home/free4tak/k-bot/stock_bot/venv/bin/python3 /home/free4tak/k-bot/stock_bot/scripts/ara_find.py find KIS_APPKEY
"""
import datetime
import os
import re
import sys

ROOT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
LOGS = os.path.join(ROOT, "logs")
EXTS = (".py", ".md", ".sh", ".service", ".sql")
SKIP_DIRS = {".git", ".claude", "venv", "node_modules", "__pycache__", "backups", ".pytest_cache"}
BAD_NAME = re.compile(r"(^\.env|token|secret|credential|\.session|\.pem$|\.key$|\.dat$)", re.I)
MASK = re.compile(r"(?i)((?:app_?key|secret|token|password|passwd|bearer|authorization|cano|acnt)[\"'\s:=]+)([A-Za-z0-9+/=_\-\.]{12,})")
MAX_FIND, MAX_TAIL, MAX_COL = 200, 500, 220


def _safe_dir(name: str) -> bool:
    return not (name in SKIP_DIRS or name.startswith("archive_") or name.startswith("."))


def _inside(path: str, base: str) -> bool:
    real = os.path.realpath(path)
    return real == base or real.startswith(base + os.sep)


def _mask(line: str) -> str:
    return MASK.sub(lambda m: m.group(1) + "‹가림›", line)


def find(word: str, sub: str = "", out=print) -> int:
    if not word or len(word) < 2:
        out("❌ 낱말을 2글자 이상 주세요")
        return 0
    base = os.path.join(ROOT, sub) if sub else ROOT
    if not _inside(base, ROOT) or not os.path.isdir(base):
        out("❌ stock_bot 안 폴더만 찾을 수 있어요")
        return 0
    n = 0
    for d, dirs, files in os.walk(base):
        dirs[:] = sorted(x for x in dirs if _safe_dir(x) and not os.path.islink(os.path.join(d, x)))
        for f in sorted(files):
            p = os.path.join(d, f)
            if not f.endswith(EXTS) or BAD_NAME.search(f) or os.path.islink(p) or not _inside(p, ROOT):
                continue
            try:
                with open(p, encoding="utf-8", errors="replace") as fh:
                    for i, line in enumerate(fh, 1):
                        if word in line:
                            out(f"{os.path.relpath(p, ROOT)}:{i}: {_mask(line.rstrip())[:MAX_COL]}")
                            n += 1
                            if n >= MAX_FIND:
                                out(f"… {MAX_FIND}줄에서 멈춤 — 낱말이나 폴더를 좁혀 주세요")
                                return n
            except OSError:
                continue
    if not n:
        out("(찾은 줄 없음)")
    return n


def tail(rel: str, lines: int = 50, out=print) -> int:
    p = os.path.join(ROOT, rel)
    if not _inside(p, os.path.realpath(LOGS)) or BAD_NAME.search(os.path.basename(p)) or not os.path.isfile(p):
        out("❌ logs/ 폴더 안 로그 파일만 볼 수 있어요")
        return 0
    lines = max(1, min(int(lines), MAX_TAIL))
    with open(p, "rb") as fh:                       # 큰 파일도 끝에서부터 조금씩만 읽음
        fh.seek(0, 2)
        pos, buf = fh.tell(), b""
        while pos > 0 and buf.count(b"\n") <= lines:
            step = min(65536, pos)
            pos -= step
            fh.seek(pos)
            buf = fh.read(step) + buf
    got = buf.decode("utf-8", errors="replace").splitlines()[-lines:]
    for ln in got:
        out(_mask(ln)[:MAX_COL * 2])
    return len(got)


def now(out=print) -> str:
    t = datetime.datetime.now()
    s = f"{t:%Y-%m-%d} ({'월화수목금토일'[t.weekday()]}) {t:%H:%M:%S} KST"
    out(s)
    return s


def main(argv) -> int:
    if not argv or argv[0] not in ("find", "tail", "now"):
        print(__doc__.split("실행:")[0].strip())
        return 1
    if argv[0] == "now":
        now()
    elif argv[0] == "find":
        find(argv[1] if len(argv) > 1 else "", argv[2] if len(argv) > 2 else "")
    else:
        tail(argv[1] if len(argv) > 1 else "", int(argv[2]) if len(argv) > 2 and argv[2].isdigit() else 50)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
