"""
work_board.py — 📋 대시보드 홈 우측 '진행 중인 작업' 패널 (00_협업판.md '## 일감' 표 연동, 2026-12-21 아라)
====================================================================================================
[이 파일이 하는 일 — 비개발자용 설명]
대장(12-21): "대시보드 홈 화면 오른쪽에 현재 진행 중인 작업들을 정리해서 추가하고,
             끝나면 완료 표시할 수 있도록 구성해 보자."
  · 공유 파일 `/home/free4tak/다운로드/아라/00_협업판.md`의 `## 일감` 표만 읽어 목록을 만든다.
  · 완료/되돌리기·새 작업 추가 시 `flock` 파일 잠금으로 안전하게 그 표만 갱신한다.
  · 다른 섹션(`## 사용량`, `## 합쳐 줘`)은 한 글자도 건드리지 않는다.
  · 모든 API는 dashboard.py에서 PIN 확인을 거친다(손님 화면 :5100엔 노출 없음).
"""
import datetime
import fcntl
import os
import re

DEFAULT_ARA_DIR = "/home/free4tak/다운로드/아라"
BOARD_FILE = os.environ.get("BOARD_FILE") or os.path.join(DEFAULT_ARA_DIR, "00_협업판.md")
ALLOWED_OWNERS = ("대장", "누리", "아라", "누리 + 아라", "대장·누리·아라")
_BOLD_RE = re.compile(r"\*\*([^*]+)\*\*")
_TICK_RE = re.compile(r"`([^`]+)`")


def _clean_cell(val: str, limit: int = 200) -> str:
    s = re.sub(r"[\r\n]+", " ", str(val or "")).replace("|", "/").strip()
    return s[:limit]


def _plain_text(md: str) -> str:
    s = _BOLD_RE.sub(r"\1", md or "")
    s = _TICK_RE.sub(r"\1", s)
    return s.strip()


def _is_done_status(status: str) -> bool:
    s = (status or "").strip()
    if "합치기 대기" in s:
        return False
    return ("✅" in s) or s.startswith("완료") or ("끝" in s and "안 끝" not in s)


def _find_tasks_section(lines: list) -> tuple:
    """`## 일감` 표의 (데이터 시작 인덱스, 데이터 끝 인덱스(exclusive)) 반환. 못 찾으면 (-1, -1)."""
    in_sec = False
    header_seen = False
    sep_seen = False
    start = -1
    for i, raw in enumerate(lines):
        s = raw.strip()
        if s.startswith("## "):
            if in_sec:
                return (start, i) if start >= 0 else (-1, -1)
            in_sec = s.startswith("## 일감")
            continue
        if not in_sec:
            continue
        if not header_seen:
            if s.startswith("|") and "#" in s and "일감" in s:
                header_seen = True
            continue
        if not sep_seen:
            if s.startswith("|") and "---" in s:
                sep_seen = True
                start = i + 1
            continue
        if not s.startswith("|"):
            return (start, i)
    if in_sec and start >= 0:
        return (start, len(lines))
    return (-1, -1)


def _split_row(line: str) -> list:
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [c.strip() for c in s.split("|")]


def _join_row(cells: list) -> str:
    return "| " + " | ".join(cells) + " |"


def parse_tasks(md_text: str) -> tuple:
    """(active_list, done_list) 반환. 각 항목은 dict(id, title, owner, status, held, note, done)."""
    lines = (md_text or "").splitlines()
    start, end = _find_tasks_section(lines)
    if start < 0:
        return [], []
    active, done = [], []
    for raw in lines[start:end]:
        if not raw.strip().startswith("|"):
            continue
        cols = _split_row(raw)
        if len(cols) < 4:
            continue
        while len(cols) < 6:
            cols.append("")
        tid = cols[0].strip()
        if not tid or tid == "#":
            continue
        status = cols[3].strip()
        is_done = _is_done_status(status)
        item = {
            "id": tid,
            "title": _plain_text(cols[1]),
            "owner": _plain_text(cols[2]),
            "status": _plain_text(status),
            "held": _plain_text(cols[4]),
            "note": _plain_text(cols[5]),
            "done": is_done,
        }
        (done if is_done else active).append(item)
    return active, done


def list_tasks(path: str = None) -> dict:
    fpath = path or BOARD_FILE
    if not os.path.exists(fpath):
        return {"ok": True, "active": [], "done": [], "file": fpath,
                "now": datetime.datetime.now().strftime("%Y-%m-%d %H:%M")}
    with open(fpath, "r", encoding="utf-8") as f:
        fcntl.flock(f.fileno(), fcntl.LOCK_SH)
        try:
            raw = f.read()
        finally:
            fcntl.flock(f.fileno(), fcntl.LOCK_UN)
    active, done = parse_tasks(raw)
    # 진행 중 우선, 최근 번호가 위로 오면 확인 편함
    def _sort_key(it):
        st = it["status"]
        pri = 0 if "진행" in st else (1 if "대기" in st else 2)
        num = int(it["id"]) if it["id"].isdigit() else 999
        return (pri, -num)
    active.sort(key=_sort_key)
    done.sort(key=lambda it: -(int(it["id"]) if it["id"].isdigit() else 0))
    return {
        "ok": True,
        "active": active,
        "done": done,
        "file": fpath,
        "now": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
    }


def set_task_status(task_id: str, done: bool = True, path: str = None, now: datetime.datetime = None) -> dict:
    tid = _clean_cell(task_id, 20)
    if not tid:
        return {"ok": False, "msg": "작업 번호가 없어요."}
    fpath = path or BOARD_FILE
    if not os.path.exists(fpath):
        return {"ok": False, "msg": "협업판 파일을 찾을 수 없어요."}
    stamp = (now or datetime.datetime.now()).strftime("%m-%d %H:%M")

    with open(fpath, "r+", encoding="utf-8") as f:
        fcntl.flock(f.fileno(), fcntl.LOCK_EX)
        try:
            raw = f.read()
            has_trailing_nl = raw.endswith("\n")
            lines = raw.splitlines()
            start, end = _find_tasks_section(lines)
            if start < 0:
                return {"ok": False, "msg": "## 일감 표를 찾지 못했어요."}
            found = False
            new_status = ""
            for i in range(start, end):
                if not lines[i].strip().startswith("|"):
                    continue
                cols = _split_row(lines[i])
                if len(cols) < 4 or cols[0].strip() != tid:
                    continue
                while len(cols) < 6:
                    cols.append("")
                if done:
                    new_status = f"✅ 완료 ({stamp})"
                    cols[4] = "—"
                else:
                    new_status = f"진행 중 ({stamp} 재개)"
                cols[3] = new_status
                lines[i] = _join_row(cols)
                found = True
                break
            if not found:
                return {"ok": False, "msg": f"#{tid} 작업을 찾지 못했어요."}
            out = "\n".join(lines) + ("\n" if has_trailing_nl else "")
            f.seek(0)
            f.truncate(0)
            f.write(out)
            f.flush()
        finally:
            fcntl.flock(f.fileno(), fcntl.LOCK_UN)
    return {"ok": True, "id": tid, "status": new_status, "done": done}


def add_task(title: str, owner: str = "대장", note: str = "", path: str = None, now: datetime.datetime = None) -> dict:
    title_c = _clean_cell(title, 160)
    if not title_c:
        return {"ok": False, "msg": "작업 제목을 입력해 주세요."}
    owner_c = _clean_cell(owner or "대장", 30)
    note_c = _clean_cell(note, 200)
    stamp = (now or datetime.datetime.now()).strftime("%m-%d %H:%M")
    fpath = path or BOARD_FILE
    if not os.path.exists(fpath):
        return {"ok": False, "msg": "협업판 파일을 찾을 수 없어요."}

    with open(fpath, "r+", encoding="utf-8") as f:
        fcntl.flock(f.fileno(), fcntl.LOCK_EX)
        try:
            raw = f.read()
            has_trailing_nl = raw.endswith("\n")
            lines = raw.splitlines()
            start, end = _find_tasks_section(lines)
            if start < 0:
                return {"ok": False, "msg": "## 일감 표를 찾지 못했어요."}
            max_id = 0
            insert_at = end
            for i in range(start, end):
                if lines[i].strip().startswith("|"):
                    cols = _split_row(lines[i])
                    if cols and cols[0].strip().isdigit():
                        max_id = max(max_id, int(cols[0].strip()))
                    insert_at = i + 1
            new_id = str(max_id + 1)
            status = f"진행 중 ({stamp})"
            new_line = _join_row([new_id, title_c, owner_c, status, "—", note_c or "대시보드에서 추가"])
            lines.insert(insert_at, new_line)
            out = "\n".join(lines) + ("\n" if has_trailing_nl else "")
            f.seek(0)
            f.truncate(0)
            f.write(out)
            f.flush()
        finally:
            fcntl.flock(f.fileno(), fcntl.LOCK_UN)
    return {"ok": True, "id": new_id, "title": title_c, "owner": owner_c, "status": status}
