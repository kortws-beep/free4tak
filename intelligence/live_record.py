"""
live_record.py — 유튜브 라이브 녹화 공용(압축·끊김 살리기·끊기면 이어 받기) (2026-12-08, 아라 검토 1번)
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
youtube_live_monitor.py엔 11-12·11-14 사고 뒤 넣은 방어 장치가 있는데, 새로 만든 영상 녹화 두 곳
(MTN 아침 화면 mtn_video_capture.py · 매경 카드 yt_av_test.py)엔 빠져 있었음:
  ① --add-header Accept-Encoding:gzip — 라이브 재생목록을 압축해서 받음(안 하면 회선을 많이 먹음)
  ② --no-part — 끊겨도 받은 만큼 파일로 남김(예전엔 .part로 남아 '실패'로 그날 녹화가 통째로 버려짐)
  ③ 끊기면 남은 시간만큼 다시 받아 조각으로 모은 뒤 ffmpeg로 이어 붙임(조각이 하나면 그대로)
"""
import datetime
import os
import subprocess
import time

YTDLP = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "venv", "bin", "yt-dlp")
MIN_PIECE = 1_000_000        # 1MB 안 되는 조각은 버림(접속만 하고 끊긴 것)
MIN_LEFT = 30                # 남은 시간이 이보다 짧으면 다시 받지 않음
MAX_TRIES = 8


def _run(url: str, fmt: str, path: str, sec: int, run=subprocess.run):
    cmd = [YTDLP, "-f", fmt, "--add-header", "Accept-Encoding:gzip", "--no-part",
           "--downloader", "ffmpeg", "--downloader-args", f"ffmpeg_i:-t {sec}", "-o", path, url]
    return run(cmd, capture_output=True, text=True, timeout=sec + 300)


def _concat(pieces: list, out: str) -> bool:
    lst = out + ".list"
    with open(lst, "w", encoding="utf-8") as f:
        for p in pieces:
            f.write(f"file '{p}'\n")
    r = subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy",
                        "-f", "mpegts", out], capture_output=True, text=True)
    os.remove(lst)
    return r.returncode == 0 and os.path.exists(out)


def record(url: str, fmt: str, out: str, until: datetime.datetime, now=datetime.datetime.now,
           run=subprocess.run, log=print) -> bool:
    """until까지 녹화 → out. 끊기면 남은 시간 이어 받기. 하나라도 받았으면 True."""
    pieces, tries = [], 0
    while tries < MAX_TRIES:
        left = int((until - now()).total_seconds())
        if left < MIN_LEFT:
            break
        tries += 1
        piece = f"{out}.p{tries}"
        r = _run(url, fmt, piece, left, run)
        if os.path.exists(piece) and os.path.getsize(piece) >= MIN_PIECE:
            pieces.append(piece)
        elif os.path.exists(piece):
            os.remove(piece)
        left2 = int((until - now()).total_seconds())
        if left2 >= MIN_LEFT:
            log(f"{now():%H:%M:%S} 녹화 끊김(rc={getattr(r, 'returncode', '?')}) — {left2}초 남아 이어 받기 {tries}/{MAX_TRIES}")
            time.sleep(5)
    if not pieces:
        return False
    if len(pieces) == 1:
        os.replace(pieces[0], out)
    else:
        ok = _concat(pieces, out)
        if not ok:                       # 이어 붙이기 실패 → 제일 긴 조각이라도
            big = max(pieces, key=os.path.getsize)
            os.replace(big, out)
        for p in pieces:
            if os.path.exists(p):
                os.remove(p)
        log(f"{now():%H:%M:%S} 조각 {len(pieces)}개 이어 붙임")
    return os.path.exists(out)
