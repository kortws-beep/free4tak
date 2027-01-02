"""
dashboard.py — 영암9 통합 대시보드 (Flask + 모바일)
================================================================
[접근 방법]
  http://서버IP:5000        ← PC/모바일 브라우저
  http://localhost:5000     ← 로컬

[실행]
  cd /home/free4tak/k-bot/stock_bot
  source venv/bin/activate
  python3 interface/dashboard.py

[기능]
  - 실시간 세 봇 합산 손익 (5초 갱신)
  - 포지션 통합 현황
  - 리스크 한도 게이지
  - sector_monitor 테마 TOP5
  - 긴급 전봇 중단/재개 버튼
  - 일일 손실 한도 설정
  - /lina — 리나 등록종목 모바일 보기 + 전량 매도/해제 버튼(PIN)(2026-10-20)
  - /feed — 키키·리나·산야 메시지 모아보기(2026-10-20)
  - /bots — 🧭 봇 지도(docs/botmaps) + 변경 이력(docs/CHANGELOG_KO.md)(2026-10-22, 12-09 합침) · 세 화면 위쪽 탭으로 오감
  - /weather — 자금시장 날씨판(키키 관제 태세·층별 이유·분야 날씨·이벤트·최근 기록)(2026-11-17)
================================================================
"""
import os
import sys
import json
import datetime
import sqlite3

_BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _d in ["core", "intelligence", "interface", "bots", ""]:
    _p = os.path.join(_BASE, _d)
    if _p not in sys.path:
        sys.path.insert(0, _p)

from flask import Flask, jsonify, request, render_template_string
from dotenv import load_dotenv
load_dotenv(os.path.join(_BASE, ".env"))

from master_db import get_all_positions, get_today_summary, get_performance
from unified_risk import get_status, pause_all, resume_all, set_daily_loss_limit

app = Flask(__name__)

SECTOR_DB = os.path.join(_BASE, "intelligence", "sector_monitor.db")   # ★ 12-09 아라 리나 지도 메모 2: 옛 루트 경로라 섹터 API가 늘 비었음

# ============================================================
# HTML 템플릿 (모바일 반응형)
# ============================================================
HTML = """<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0">
<title>영암9 대시보드</title>
<style>
  :root {
    --bg: #0f1117; --card: #1a1d27; --border: #2a2d3a;
    --text: #e2e8f0; --sub: #94a3b8; --green: #ef4444;
    --red: #4dabf7; --yellow: #f59e0b; --blue: #3b82f6;
    --purple: #8b5cf6;
  }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { background: var(--bg); color: var(--text); font-family: -apple-system, sans-serif;
         font-size: 14px; padding: 12px; }
  h1 { font-size: 18px; font-weight: 700; margin-bottom: 12px;
       display: flex; align-items: center; gap: 8px; }
  .grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 10px; margin-bottom: 12px; }
  .grid-3 { display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; margin-bottom: 12px; }
  .grid-2 { display: grid; grid-template-columns: repeat(2, 1fr); gap: 10px; margin-bottom: 12px; }   /* ★ 12-09 코인 카드 빠져 2칸 */
  .card { background: var(--card); border: 1px solid var(--border);
          border-radius: 12px; padding: 14px; }
  .card-title { font-size: 11px; color: var(--sub); margin-bottom: 6px; text-transform: uppercase; letter-spacing: 0.5px; }
  .card-value { font-size: 22px; font-weight: 700; }
  .card-sub { font-size: 11px; color: var(--sub); margin-top: 4px; }
  .green { color: var(--green); }
  .red { color: var(--red); }
  .yellow { color: var(--yellow); }
  .blue { color: var(--blue); }
  .section { margin-bottom: 14px; }
  .section-title { font-size: 13px; font-weight: 600; color: var(--sub);
                   margin-bottom: 8px; padding-bottom: 6px;
                   border-bottom: 1px solid var(--border); }
  /* 리스크 게이지 */
  .gauge-wrap { background: var(--border); border-radius: 99px; height: 10px;
                overflow: hidden; margin: 8px 0; }
  .gauge-bar { height: 100%; border-radius: 99px; transition: width 0.5s; }
  /* 포지션 테이블 */
  .pos-table { width: 100%; border-collapse: collapse; }
  .pos-table th { font-size: 10px; color: var(--sub); text-align: left;
                  padding: 6px 4px; border-bottom: 1px solid var(--border); }
  .pos-table td { padding: 8px 4px; border-bottom: 1px solid var(--border);
                  font-size: 13px; }
  .badge { display: inline-block; padding: 2px 7px; border-radius: 99px;
           font-size: 10px; font-weight: 600; }
  .badge-n { background: #1d4ed820; color: var(--blue); }
  .badge-s { background: #7c3aed20; color: var(--purple); }
  .badge-c { background: #d9770620; color: var(--yellow); }
  /* 버튼 */
  .btn { width: 100%; padding: 12px; border: none; border-radius: 10px;
         font-size: 14px; font-weight: 600; cursor: pointer; margin-bottom: 8px; }
  .btn-red { background: #ef444420; color: var(--red); border: 1px solid #ef444440; }
  .btn-green { background: #10b98120; color: var(--green); border: 1px solid #10b98140; }
  .btn-blue { background: #3b82f620; color: var(--blue); border: 1px solid #3b82f640; }
  /* 테마 */
  .theme-row { display: flex; justify-content: space-between; align-items: center;
               padding: 7px 0; border-bottom: 1px solid var(--border); }
  .theme-name { font-size: 13px; }
  .theme-rate { font-size: 13px; font-weight: 600; }
  /* 상태 점 */
  .dot { width: 8px; height: 8px; border-radius: 50%; display: inline-block; margin-right: 5px; }
  .dot-green { background: var(--green); box-shadow: 0 0 6px var(--green); }
  .dot-yellow { background: var(--yellow); box-shadow: 0 0 6px var(--yellow); }
  .dot-red { background: var(--red); box-shadow: 0 0 6px var(--red); animation: blink 1s infinite; }
  @keyframes blink { 50% { opacity: 0.3; } }
  .limit-input { background: var(--border); border: 1px solid var(--border);
                 color: var(--text); border-radius: 8px; padding: 8px 12px;
                 width: 100%; font-size: 14px; margin-bottom: 8px; }
  .update-time { font-size: 10px; color: var(--sub); text-align: right; margin-top: 8px; }
  /* ★ 12-21 대장: 홈 3단 레이아웃(좌측 큰 메뉴 · 중앙 대시보드 · 우측 진행 중인 작업) */
  .home-layout { display: grid; grid-template-columns: 1fr; gap: 14px; align-items: start; }
  .side-nav { background: var(--card); border: 1px solid var(--border); border-radius: 14px; padding: 12px; }
  .side-nav-title { font-size: 12px; font-weight: 700; color: var(--sub); margin: 0 0 8px 4px; letter-spacing: 0.4px; }
  .nav-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; }
  .nav-tile { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 5px;
              padding: 12px 6px; border-radius: 12px; border: 1px solid var(--border); background: #141720;
              color: var(--text); text-decoration: none; font-size: 13px; font-weight: 600;
              transition: background .15s, border-color .15s, transform .1s; text-align: center; }
  .nav-tile .ico { font-size: 22px; line-height: 1; }
  .nav-tile:hover { background: #222738; border-color: #4b5563; transform: translateY(-1px); }
  .nav-tile.on { border-color: var(--blue); background: #1d4ed826; color: #fff; }
  .nav-tile.highlight { border-color: #14b8a680; background: #14b8a618; }
  /* 우측 진행 중인 작업 */
  .task-panel { background: var(--card); border: 1px solid var(--border); border-radius: 14px; padding: 14px; }
  .task-head { display: flex; justify-content: space-between; align-items: center; gap: 8px; margin-bottom: 10px; }
  .task-head h2 { font-size: 15px; font-weight: 700; margin: 0; display: flex; align-items: center; gap: 6px; }
  .task-count { font-size: 12px; font-weight: 700; background: #3b82f625; color: #93c5fd; padding: 2px 8px; border-radius: 99px; }
  .task-pin-row { display: flex; gap: 6px; align-items: center; margin-bottom: 10px; }
  .task-pin { flex: 1; background: #12151f; border: 1px solid var(--border); color: var(--text);
              border-radius: 8px; padding: 7px 10px; font-size: 13px; }
  .task-btn-sm { background: #252b3b; color: var(--text); border: 1px solid #3a4256; border-radius: 8px;
                 padding: 7px 10px; font-size: 12px; font-weight: 600; cursor: pointer; white-space: nowrap; }
  .task-btn-sm:hover { background: #2f374b; }
  .task-list { display: flex; flex-direction: column; gap: 8px; }
  .task-item { background: #141720; border: 1px solid var(--border); border-radius: 10px; padding: 10px; }
  .task-item.done { opacity: 0.68; }
  .task-top { display: flex; justify-content: space-between; align-items: flex-start; gap: 8px; }
  .task-title { font-size: 13px; font-weight: 600; line-height: 1.4; word-break: keep-all; }
  .task-item.done .task-title { text-decoration: line-through; color: var(--sub); }
  .task-meta { display: flex; flex-wrap: wrap; gap: 5px; align-items: center; margin-top: 6px; font-size: 11px; color: var(--sub); }
  .task-pill { padding: 1px 7px; border-radius: 99px; background: #252b3b; color: #cbd5e1; font-weight: 600; }
  .task-pill.ing { background: #3b82f628; color: #93c5fd; }
  .task-pill.wait { background: #f59e0b28; color: #fcd34d; }
  .task-pill.merge { background: #8b5cf628; color: #c4b5fd; }
  .task-pill.ok { background: #10b98128; color: #6ee7b7; }
  .task-act { border: 1px solid #10b98160; background: #10b9811e; color: #6ee7b7; border-radius: 8px;
              padding: 4px 8px; font-size: 11.5px; font-weight: 700; cursor: pointer; white-space: nowrap; flex-shrink: 0; }
  .task-act:hover { background: #10b98138; }
  .task-act.undo { border-color: #64748b80; background: #64748b22; color: #cbd5e1; }
  .task-add { margin-top: 10px; padding-top: 10px; border-top: 1px solid var(--border); display: flex; flex-direction: column; gap: 6px; }
  .task-add-row { display: flex; gap: 6px; }
  .task-add input, .task-add select { background: #12151f; border: 1px solid var(--border); color: var(--text);
                                      border-radius: 8px; padding: 7px 9px; font-size: 12.5px; }
  .task-add input { width: 100%; }
  .task-add select { flex: 0 0 88px; }
  .task-done-wrap { margin-top: 10px; }
  .task-done-wrap summary { font-size: 12px; color: var(--sub); cursor: pointer; padding: 4px 2px; }
  .task-msg { font-size: 12px; color: var(--sub); text-align: center; padding: 14px 6px; }
  .home-main { min-width: 0; }
  /* ★ 12-31 홈 개편 — 유리판·은은한 빛·큰 숫자 */
  .nav-tile.vbt-tile { border-style: dashed; border-color: #7c3aed88; color: #c4b5fd; }
  .nav-group { font-size: 11px; color: #64748b; font-weight: 700; letter-spacing: .4px; margin: 12px 4px 6px; }
  .home-tile { margin-bottom: 4px; }
  .hero { display: grid; grid-template-columns: 1fr; gap: 12px; margin-bottom: 14px; }
  .kpi { position: relative; border-radius: 16px; padding: 16px 18px; background: linear-gradient(160deg,#171b29,#11141d);
         border: 1px solid rgba(99,102,241,.25); box-shadow: 0 0 0 1px rgba(255,255,255,.02) inset, 0 8px 30px rgba(0,0,0,.35); overflow: hidden; }
  .kpi::before { content: ""; position: absolute; inset: -40% -20% auto auto; width: 180px; height: 180px; border-radius: 50%;
                 background: radial-gradient(circle, rgba(99,102,241,.18), transparent 70%); }
  .k-t { font-size: 13px; color: #94a3b8; font-weight: 700; letter-spacing: .3px; }
  .k-lock { font-size: 11px; opacity: .7; }
  .k-v { font-size: 30px; font-weight: 800; margin: 6px 0 4px; letter-spacing: -.5px; }
  .k-s { font-size: 13px; color: #a5b4c8; line-height: 1.5; }
  .k-bar { height: 6px; border-radius: 99px; background: #1f2433; overflow: hidden; margin: 4px 0 8px; }
  .k-bar i { display: block; height: 100%; width: 0; border-radius: 99px; background: linear-gradient(90deg,#f87171,#facc15,#4ade80); transition: width .6s; }
  .duo { display: grid; grid-template-columns: 1fr; gap: 12px; margin-bottom: 14px; }
  .glass { background: rgba(26,29,39,.78); border: 1px solid rgba(96,165,250,.16); border-radius: 16px; padding: 14px 16px;
           box-shadow: 0 8px 28px rgba(0,0,0,.28); backdrop-filter: blur(6px); }
  .g-h { display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px; font-size: 15px; }
  .g-h a { font-size: 12px; color: #93c5fd; text-decoration: none; }
  .g-at { font-size: 12px; color: #64748b; }
  .g-b .r { display: flex; justify-content: space-between; gap: 8px; padding: 7px 0; border-top: 1px solid rgba(148,163,184,.1); font-size: 14px; }
  .g-b .r:first-child { border-top: 0; }
  .g-b .r small { color: #94a3b8; font-size: 12px; }
  .up { color: #f87171; font-weight: 700; } .dn { color: #60a5fa; font-weight: 700; }
  .sys { margin-bottom: 14px; }
  .sys-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(190px, 1fr)); gap: 8px; }
  .chip { border-radius: 12px; padding: 9px 11px; background: #12151f; border: 1px solid #232838; font-size: 13px; line-height: 1.4; }
  .chip b { font-size: 13.5px; } .chip .d { color: #7c8aa0; font-size: 11.5px; } .chip .t { color: #94a3b8; font-size: 11.5px; float: right; }
  .chip.ok { border-color: rgba(74,222,128,.28); } .chip.warn { border-color: rgba(250,204,21,.55); box-shadow: 0 0 10px rgba(250,204,21,.15); }
  .chip.bad { border-color: rgba(248,113,113,.7); box-shadow: 0 0 12px rgba(248,113,113,.25); } .chip.rest { opacity: .7; }
  .botops { background: #141720; border: 1px solid var(--border); border-radius: 14px; padding: 10px 14px; margin-bottom: 14px; }
  .botops > summary { cursor: pointer; font-weight: 700; font-size: 14px; padding: 4px 0; }
  .botops > summary span { color: #64748b; font-weight: 400; font-size: 12px; }
  .botops[open] > summary { margin-bottom: 12px; }
  @media (min-width: 600px) {
    body { max-width: 720px; margin: 0 auto; padding: 20px; }
    .grid-3 { grid-template-columns: repeat(3, 1fr); }
    .nav-grid { grid-template-columns: repeat(4, 1fr); }
  }
  @media (min-width: 1120px) {
    body { max-width: 1440px; padding: 18px 22px; }
    .home-layout { grid-template-columns: 230px minmax(520px, 1fr) 340px; gap: 18px; }
    .hero { grid-template-columns: 1.15fr 1fr 1fr; } .duo { grid-template-columns: 1fr 1fr; }
    .side-nav { position: sticky; top: 16px; padding: 14px; }
    .nav-grid { grid-template-columns: 1fr; gap: 7px; }
    .nav-tile { flex-direction: row; justify-content: flex-start; gap: 11px; padding: 11px 14px; font-size: 14.5px; text-align: left; }
    .nav-tile .ico { font-size: 20px; width: 26px; text-align: center; }
    .task-panel { position: sticky; top: 16px; max-height: calc(100vh - 32px); overflow-y: auto; }
  }
</style>
</head>
<body>
<div class="home-layout">
  <!-- 좌측 큰 메뉴 (회의실 포함) -->
  <aside class="side-nav nav" aria-label="대시보드 메뉴">
    <a class="nav-tile on home-tile" href="./" data-p=""><span class="ico">🏠</span><span>홈</span></a>
    <div class="nav-group">🌅 아침 판단</div>
    <div class="nav-grid">
      <a class="nav-tile" href="weather" data-p="weather"><span class="ico">🌦️</span><span>날씨</span></a>
      <a class="nav-tile" href="theme" data-p="theme"><span class="ico">🧭</span><span>오늘의 테마</span></a>
      <a class="nav-tile" href="map" data-p="map"><span class="ico">🗺️</span><span>맵</span></a>
      <a class="nav-tile" href="picks" data-p="picks"><span class="ico">🎯</span><span>후보</span></a>
      <a class="nav-tile" href="calendar" data-p="calendar"><span class="ico">📅</span><span>달력</span></a>
      <a class="nav-tile" href="stocknews" data-p="stocknews"><span class="ico">📰</span><span>종목</span></a>
    </div>
    <div class="nav-group">💼 내 계좌</div>
    <div class="nav-grid">
      <a class="nav-tile" href="care" data-p="care"><span class="ico">🛡️</span><span>KIWOOM CARE</span></a>
      <a class="nav-tile" href="feed" data-p="feed"><span class="ico">🗂️</span><span>메시지</span></a>
    </div>
    <div class="nav-group">🤖 봇</div>
    <div class="nav-grid">
      <a class="nav-tile" href="bots" data-p="bots"><span class="ico">🧭</span><span>봇 지도</span></a>
      <a class="nav-tile" href="engines" data-p="engines"><span class="ico">🏁</span><span>대항전</span></a>
      <a class="nav-tile vbt-tile" data-vbt="1" href="http://100.81.218.118:5200/" title="가상 백테스터 연구소(:5200, Tailscale)"><span class="ico">🧪</span><span>VBT 연구소 ↗</span></a>
    </div>
    <div class="nav-group">🤝 협업</div>
    <div class="nav-grid">
      <a class="nav-tile" href="meeting" data-p="meeting"><span class="ico">💬</span><span>회의실</span></a>
      <a class="nav-tile" href="paste" data-p="paste"><span class="ico">📥</span><span>붙여넣기</span></a>
    </div>
    <div class="nav-group">🏡 생활</div>
    <div class="nav-grid">
      <a class="nav-tile" href="life" data-p="life"><span class="ico">🏡</span><span>생활 (할 일·가계부·혈당)</span></a>
      <a class="nav-tile" href="agri" data-p="agri"><span class="ico">🌾</span><span>농업 (농사·스마트팜)</span></a>
    </div>
  </aside>

  <!-- 중앙 기존 대시보드 -->
  <main class="home-main">
<h1>
  <span id="risk-dot" class="dot dot-green"></span>
  영암9 대시보드
</h1>

<!-- ★ 12-31 대장 개편: 홈 = 대장 아침 한 장(날씨·대장 키움·봇) + 당일 부각·조용한 매집 + 지금 돌아가는 것 -->
<section class="hero">
  <div class="kpi" id="k-weather"><div class="k-t">🌦️ 오늘 날씨</div><div class="k-v" id="kw-state">—</div>
    <div class="k-bar"><i id="kw-bar"></i></div><div class="k-s" id="kw-sub">—</div></div>
  <div class="kpi" id="k-kiwoom"><div class="k-t">💼 대장 키움 <span class="k-lock">🔒</span></div><div class="k-v" id="kk-last">—</div>
    <div class="k-s" id="kk-sub">오른쪽 할 일 칸에 PIN을 넣으면 보여요</div></div>
  <div class="kpi" id="k-bots"><div class="k-t">🤖 봇 오늘</div><div class="k-v" id="kb-pnl">—</div><div class="k-s" id="kb-sub">—</div></div>
</section>
<section class="duo">
  <div class="glass"><div class="g-h"><b>⚡ 당일 부각</b><a href="picks">카드 전체 ↗</a></div><div id="h-hot" class="g-b">불러오는 중…</div></div>
  <div class="glass"><div class="g-h"><b>🧲 조용한 매집</b><a href="picks">전체 ↗</a></div><div id="h-qa" class="g-b">불러오는 중…</div></div>
</section>
<section class="glass sys"><div class="g-h"><b>🛰️ 지금 돌아가는 것</b><span id="h-sys-at" class="g-at"></span></div><div id="h-sys" class="sys-grid">불러오는 중…</div></section>
<details class="botops" id="botops"><summary>🤖 봇 운영판 — 봇별 손익 · 리스크 한도 · 보유 포지션 · 테마 TOP5 · 긴급 제어 · 손실 한도 <span>(눌러서 펼치기)</span></summary>
<!-- 합산 손익 -->
<div class="grid-2 section" id="summary-cards">
  <div class="card">
    <div class="card-title">daybot 손익</div>
    <div class="card-value" id="daybot-pnl">—</div>
    <div class="card-sub" id="daybot-trade">—</div>
  </div>
  <div class="card">
    <div class="card-title">sbot 손익</div>
    <div class="card-value" id="sbot-pnl">—</div>
    <div class="card-sub" id="sbot-trade">—</div>
  </div>
</div>

<!-- 합산 총손익 -->
<div class="card section" style="text-align:center;">
  <div class="card-title">당일 합산 손익</div>
  <div class="card-value" id="total-pnl" style="font-size:28px;">—</div>
  <div class="card-sub" id="total-sub">—</div>
</div>

<!-- 리스크 게이지 -->
<div class="card section">
  <div class="card-title">리스크 한도 <span id="risk-level-badge">—</span></div>
  <div style="display:flex; justify-content:space-between; margin-bottom:4px;">
    <span id="risk-loss">손실 —</span>
    <span id="risk-limit">한도 —</span>
  </div>
  <div class="gauge-wrap">
    <div class="gauge-bar" id="gauge-bar" style="width:0%; background:var(--green);"></div>
  </div>
  <div style="display:flex; justify-content:space-between; font-size:11px; color:var(--sub);">
    <span>0</span>
    <span id="gauge-warn">경고 —</span>
    <span id="gauge-limit-end">한도 —</span>
  </div>
</div>

<!-- 보유 포지션 -->
<div class="section">
  <div class="section-title">보유 포지션 <span id="pos-count" style="color:var(--blue);">0</span>개</div>
  <div class="card">
    <table class="pos-table">
      <thead>
        <tr>
          <th>봇</th><th>종목</th><th>수익률</th><th>손익</th><th>수량</th>
        </tr>
      </thead>
      <tbody id="pos-tbody">
        <tr><td colspan="5" style="text-align:center;color:var(--sub);padding:16px;">보유 없음</td></tr>
      </tbody>
    </table>
  </div>
</div>

<!-- 테마 TOP5 -->
<div class="section">
  <div class="section-title">🔥 테마 TOP5</div>
  <div class="card" id="theme-list">
    <div style="text-align:center;color:var(--sub);padding:16px;">로딩 중...</div>
  </div>
</div>

<!-- 긴급 제어 -->
<div class="section">
  <div class="section-title">긴급 제어</div>
  <button class="btn btn-red" onclick="pauseAll()">🚨 전봇 긴급중단</button>
  <button class="btn btn-green" onclick="resumeAll()">✅ 전봇 재개</button>
</div>

<!-- 한도 설정 -->
<div class="section">
  <div class="section-title">손실 한도 설정</div>
  <div class="card">
    <input class="limit-input" type="number" id="limit-input" placeholder="700000">
    <button class="btn btn-blue" onclick="setLimit()">한도 변경</button>
  </div>
</div>

<div class="update-time" id="update-time">—</div>
</details>
  </main>

  <!-- 우측 패널: 위=대장 할 일(개인·저장 X) / 아래=진행 중인 작업(00_협업판.md) -->
  <aside class="task-panel" aria-label="대장 할 일 및 진행 중인 작업">
    <div style="margin-bottom:16px;padding-bottom:14px;border-bottom:1px solid var(--border);">
      <div class="task-head">
        <h2>📋 대장 할 일 <span class="task-count" id="dtodo-cnt">0</span></h2>
        <a href="todo" style="font-size:11px;color:#93c5fd;text-decoration:none;">전체 보기 ↗</a>
      </div>
      <div class="task-pin-row">
        <input class="task-pin" id="dtodo-pin" type="password" autocomplete="off" placeholder="PIN (이 화면 안에서만 유지 · 저장 X)">
        <button class="task-btn-sm" type="button" onclick="loadDaejangTodos()">열기</button>
      </div>
      <div class="task-list" id="dtodo-list">
        <div class="task-msg">🔒 PIN을 넣으면 오늘·7일 이내 일정이 보여요.</div>
      </div>
      <div class="task-add">
        <input id="dtodo-title" type="text" placeholder="할 일 추가 (예: 시골집 자재 주문)" maxlength="160">
        <div class="task-add-row">
          <input id="dtodo-date" type="date" style="flex:1;min-width:110px;">
          <select id="dtodo-cat">
            <option>시골집</option><option>스마트팜</option><option>농사</option><option>계좌</option><option>가족</option><option>병원</option><option>기타</option>
          </select>
          <button class="task-btn-sm" type="button" style="background:#16653455;border-color:#22c55e80;color:#bbf7d0;" onclick="addDaejangTodo()">➕</button>
        </div>
      </div>
    </div>

    <div class="task-head">
      <h2>🛠️ 진행 중인 작업 <span class="task-count" id="task-active-cnt">0</span></h2>
      <button class="task-btn-sm" type="button" onclick="loadTasks()">새로고침</button>
    </div>
    <div class="task-pin-row">
      <input class="task-pin" id="task-pin" type="password" placeholder="PIN (회의실·리나와 동일)">
      <button class="task-btn-sm" type="button" onclick="saveTaskPin()">열기</button>
    </div>
    <div class="task-list" id="task-active-list">
      <div class="task-msg">🔒 PIN을 입력하면 진행 중인 작업이 표시돼요.</div>
    </div>
    <div class="task-add">
      <input id="task-new-title" type="text" placeholder="새 작업 제목 (예: 12-26 2차 평가 준비)" maxlength="140">
      <div class="task-add-row">
        <select id="task-new-owner">
          <option value="대장">대장</option>
          <option value="누리">누리</option>
          <option value="아라">아라</option>
          <option value="누리 + 아라">누리+아라</option>
        </select>
        <button class="task-btn-sm" type="button" style="flex:1;background:#2563eb30;border-color:#3b82f680;color:#bfdbfe;" onclick="addTask()">➕ 작업 추가</button>
      </div>
    </div>
    <details class="task-done-wrap" id="task-done-wrap">
      <summary>✅ 완료된 작업 (<span id="task-done-cnt">0</span>)</summary>
      <div class="task-list" id="task-done-list" style="margin-top:8px;"></div>
    </details>
  </aside>
</div>

<script>
function fmtWon(v) {
  if (v === null || v === undefined) return '—';
  const abs = Math.abs(v);
  const s = abs >= 10000 ? (abs/10000).toFixed(1)+'만원' : abs.toLocaleString()+'원';
  return (v >= 0 ? '+' : '-') + s;
}
function fmtPct(v) {
  if (!v && v !== 0) return '';
  return (v >= 0 ? '+' : '') + v.toFixed(1) + '%';
}

async function fetchData() {
  try {
    const [summary, positions, risk, themes] = await Promise.all([
      fetch('/api/summary').then(r=>r.json()),
      fetch('/api/positions').then(r=>r.json()),
      fetch('/api/risk').then(r=>r.json()),
      fetch('/api/themes').then(r=>r.json()),
    ]);
    updateSummary(summary);
    updatePositions(positions);
    updateRisk(risk);
    updateThemes(themes);
    document.getElementById('update-time').textContent =
      '업데이트: ' + new Date().toLocaleTimeString('ko-KR');
  } catch(e) { console.error(e); }
}

function updateSummary(data) {
  let total = 0;
  let totalTrades = 0, totalWins = 0;
  ['daybot','sbot'].forEach(bot => {   // ★ 12-06 cbot 접음
    const d = data[bot] || {};
    const pnl = d.pnl || 0;
    total += pnl;
    totalTrades += d.count || 0;
    totalWins += Math.round((d.win_rate||0)/100*(d.count||0));
    const el = document.getElementById(bot+'-pnl');
    el.textContent = fmtWon(pnl);
    el.className = 'card-value ' + (pnl >= 0 ? 'green' : 'red');
    document.getElementById(bot+'-trade').textContent =
      (d.count||0) + '건 ' + (d.win_rate||0).toFixed(0) + '%';
  });
  const tel = document.getElementById('total-pnl');
  tel.textContent = fmtWon(total);
  tel.className = 'card-value ' + (total >= 0 ? 'green' : 'red');
  const wr = totalTrades > 0 ? (totalWins/totalTrades*100).toFixed(0) : 0;
  document.getElementById('total-sub').textContent =
    '총 ' + totalTrades + '건 | 승률 ' + wr + '%';
  const kb = document.getElementById('kb-pnl');                 // ★ 12-31 홈 '봇 오늘' 칸
  if (kb) { kb.textContent = fmtWon(total); kb.className = 'k-v ' + (total > 0 ? 'up' : total < 0 ? 'dn' : '');
    document.getElementById('kb-sub').textContent = 'daybot·sbot 합산 · ' + totalTrades + '건 · 승률 ' + wr + '%'; }
}

function updatePositions(data) {
  const tbody = document.getElementById('pos-tbody');
  document.getElementById('pos-count').textContent = data.length;
  if (!data.length) {
    tbody.innerHTML = '<tr><td colspan="5" style="text-align:center;color:var(--sub);padding:16px;">보유 없음</td></tr>';
    return;
  }
  tbody.innerHTML = data.map(p => {
    const badge = {daybot:'badge-n',sbot:'badge-s',cbot:'badge-c'}[p.bot_type]||'badge-n';
    const pr = p.profit_rate || 0;
    const cls = pr >= 0 ? 'green' : 'red';
    return `<tr>
      <td><span class="badge ${badge}">${p.bot_type}</span></td>
      <td>${p.stock_name || p.code}<br><span style="font-size:11px;color:var(--sub)">${p.code}</span></td>
      <td class="${cls}">${fmtPct(pr)}</td>
      <td class="${cls}">${fmtWon(p.profit_krw)}</td>
      <td>${p.qty}</td>
    </tr>`;
  }).join('');
}

function updateRisk(data) {
  const level = data.risk_level || 'normal';
  const loss  = data.total_loss_krw || 0;
  const limit = data.daily_loss_limit || 700000;
  const warn  = data.warn_line || limit * 0.7;
  const ratio = Math.min(loss / limit * 100, 100);

  // 게이지 색상
  let color = 'var(--green)';
  if (ratio >= 100) color = 'var(--red)';
  else if (ratio >= 70) color = 'var(--yellow)';
  document.getElementById('gauge-bar').style.width = ratio + '%';
  document.getElementById('gauge-bar').style.background = color;

  // 리스크 점
  const dot = document.getElementById('risk-dot');
  dot.className = 'dot ' + (level==='danger'?'dot-red':level==='warning'?'dot-yellow':'dot-green');

  document.getElementById('risk-loss').textContent = '손실 ' + loss.toLocaleString() + '원';
  document.getElementById('risk-limit').textContent = '한도 ' + limit.toLocaleString() + '원';
  document.getElementById('gauge-warn').textContent = '경고 ' + warn.toLocaleString();
  document.getElementById('gauge-limit-end').textContent = '한도 ' + limit.toLocaleString();

  const badges = {normal:'🟢 정상', warning:'🟡 경고', danger:'🔴 위험'};
  document.getElementById('risk-level-badge').textContent = badges[level] || level;

  if (data.paused_all) {
    document.getElementById('risk-dot').className = 'dot dot-red';
  }
}

function updateThemes(data) {
  const el = document.getElementById('theme-list');
  if (!data.length) {
    el.innerHTML = '<div style="text-align:center;color:var(--sub);padding:16px;">데이터 없음</div>';
    return;
  }
  el.innerHTML = data.map(t => {
    const r = parseFloat(t.flu_rt || 0);
    const cls = r >= 0 ? 'green' : 'red';
    return `<div class="theme-row">
      <span class="theme-name">${t.theme_nm}</span>
      <span class="theme-rate ${cls}">${r>=0?'+':''}${r.toFixed(2)}%</span>
    </div>`;
  }).join('');
}

async function pauseAll() {
  if (!confirm('전봇을 긴급중단 하시겠습니까?')) return;
  const r = await fetch('/api/pause', {method:'POST'}).then(r=>r.json());
  alert(r.msg || '완료');
  fetchData();
}

async function resumeAll() {
  if (!confirm('전봇을 재개 하시겠습니까?')) return;
  const pin = prompt('PIN (리나 화면과 같은 번호)'); if (!pin) return;
  const r = await fetch('/api/resume', {method:'POST', headers: {'Content-Type':'application/json'}, body: JSON.stringify({pin})}).then(r=>r.json());
  alert(r.msg || '완료');
  fetchData();
}

async function setLimit() {
  const v = parseInt(document.getElementById('limit-input').value);
  if (!v || v < 10000) { alert('올바른 금액을 입력하세요 (최소 10,000원)'); return; }
  const pin = prompt('PIN (리나 화면과 같은 번호)'); if (!pin) return;
  const r = await fetch('/api/set_limit', {
    method: 'POST',
    headers: {'Content-Type':'application/json'},
    body: JSON.stringify({limit: v, pin})
  }).then(r=>r.json());
  alert(r.msg || '완료');
  fetchData();
}

// 초기 로드 + 5초 자동 갱신
fetchData();
setInterval(fetchData, 5000);

// ★ 12-21 진행 중인 작업 패널 (00_협업판.md 연동 · PIN 공유 dash_pin)
const _escT = s => String(s||'').replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
function _pillCls(st) {
  if (!st) return '';
  if (st.includes('합치기 대기')) return 'merge';
  if (st.includes('진행')) return 'ing';
  if (st.includes('대기')) return 'wait';
  if (st.includes('완료') || st.includes('끝') || st.includes('✅')) return 'ok';
  return '';
}
function saveTaskPin() {
  const pin = document.getElementById('task-pin').value.trim();
  if (pin) localStorage.setItem('dash_pin', pin);
  loadTasks();
}
function _renderTaskItem(t, isDone) {
  const pcls = _pillCls(t.status);
  const btn = isDone
    ? `<button class="task-act undo" type="button" onclick="toggleTask('${_escT(t.id)}', false)">↩️ 되돌리기</button>`
    : `<button class="task-act" type="button" onclick="toggleTask('${_escT(t.id)}', true)">✅ 완료</button>`;
  const meta = `<div class="task-meta">
    <span class="task-pill">#${_escT(t.id)}</span>
    ${t.owner ? `<span class="task-pill">${_escT(t.owner)}</span>` : ''}
    ${t.status ? `<span class="task-pill ${pcls}">${_escT(t.status)}</span>` : ''}
  </div>`;
  return `<div class="task-item ${isDone?'done':''}">
    <div class="task-top"><div class="task-title">${_escT(t.title)}</div>${btn}</div>
    ${meta}
  </div>`;
}
async function loadTasks() {
  const pinEl = document.getElementById('task-pin');
  const pin = (pinEl.value || '').trim();
  const actEl = document.getElementById('task-active-list');
  const doneEl = document.getElementById('task-done-list');
  if (!pin) {
    actEl.innerHTML = '<div class="task-msg">🔒 PIN을 입력하면 진행 중인 작업이 표시돼요.</div>';
    doneEl.innerHTML = '';
    document.getElementById('task-active-cnt').textContent = '0';
    document.getElementById('task-done-cnt').textContent = '0';
    return;
  }
  try {
    const r = await fetch('/api/tasks', {method:'POST', cache:'no-store',
      headers:{'Content-Type':'application/json'}, body: JSON.stringify({pin})}).then(x=>x.json());
    if (!r.ok) {
      actEl.innerHTML = `<div class="task-msg">${_escT(r.msg || '🔒 PIN이 틀렸어요.')}</div>`;
      return;
    }
    const act = r.active || [], done = r.done || [];
    document.getElementById('task-active-cnt').textContent = act.length;
    document.getElementById('task-done-cnt').textContent = done.length;
    actEl.innerHTML = act.length ? act.map(t => _renderTaskItem(t, false)).join('')
      : '<div class="task-msg">🎉 진행 중인 작업이 없어요!</div>';
    doneEl.innerHTML = done.length ? done.map(t => _renderTaskItem(t, true)).join('')
      : '<div class="task-msg">완료된 작업이 없어요.</div>';
  } catch (e) {
    actEl.innerHTML = '<div class="task-msg">⚠️ 작업 목록 불러오기 실패</div>';
  }
}
async function toggleTask(id, done) {
  const pin = (document.getElementById('task-pin').value || '').trim();
  if (!pin) { alert('먼저 PIN을 입력해 주세요'); return; }
  const r = await fetch('/api/tasks/toggle', {method:'POST',
    headers:{'Content-Type':'application/json'}, body: JSON.stringify({pin, id, done})}).then(x=>x.json());
  if (!r.ok) { alert(r.msg || '변경 실패'); return; }
  loadTasks();
}
async function addTask() {
  const pin = (document.getElementById('task-pin').value || '').trim();
  const titleEl = document.getElementById('task-new-title');
  const owner = document.getElementById('task-new-owner').value;
  const title = (titleEl.value || '').trim();
  if (!pin) { alert('먼저 PIN을 입력해 주세요'); return; }
  if (!title) { alert('작업 제목을 입력해 주세요'); titleEl.focus(); return; }
  const r = await fetch('/api/tasks/add', {method:'POST',
    headers:{'Content-Type':'application/json'}, body: JSON.stringify({pin, title, owner})}).then(x=>x.json());
  if (!r.ok) { alert(r.msg || '추가 실패'); return; }
  titleEl.value = '';
  loadTasks();
}
document.getElementById('task-pin').value = localStorage.getItem('dash_pin') || '';
document.getElementById('task-pin').addEventListener('change', saveTaskPin);
document.getElementById('task-new-title').addEventListener('keydown', e => { if (e.key === 'Enter') addTask(); });
loadTasks();

// ── 대장 개인 할 일 (이 화면 메모리 안에서만 PIN 유지 — localStorage 저장 X) ──
let _dtodoPin = '';
async function loadDaejangTodos() {
  const inp = (document.getElementById('dtodo-pin').value || '').trim();
  if (inp) _dtodoPin = inp;
  if (_dtodoPin && window.homePrivate) homePrivate(_dtodoPin);   // ★ 12-31 홈 '대장 키움' 칸(같은 PIN)
  const el = document.getElementById('dtodo-list');
  if (!_dtodoPin) { el.innerHTML = '<div class="task-msg">🔒 PIN을 입력해 주세요.</div>'; return; }
  try {
    const r = await fetch('/api/todo', {method:'POST', cache:'no-store',
      headers:{'Content-Type':'application/json'}, body:JSON.stringify({pin:_dtodoPin})}).then(x=>x.json());
    if (!r.ok) { el.innerHTML = `<div class="task-msg">${_escT(r.msg||'PIN이 틀렸어요.')}</div>`; _dtodoPin=''; return; }
    if (!document.getElementById('dtodo-date').value) document.getElementById('dtodo-date').value = r.today || '';
    const items = [
      ...(r.overdue||[]).map(x=>({...x,_cls:'overdue',_tag:'🚨'})),
      ...(r.today_items||[]).map(x=>({...x,_cls:'today',_tag:'🔥'})),
      ...(r.soon||[]).map(x=>({...x,_cls:'',_tag:'⏳'})),
    ];
    document.getElementById('dtodo-cnt').textContent = items.length;
    el.innerHTML = items.length ? items.map(t => `<div class="task-item" style="${t._cls==='overdue'?'border-color:#ef4444;background:#7f1d1d22;':(t._cls==='today'?'border-color:#facc15aa;':'')}">
      <div class="task-top"><div class="task-title">${t._tag} ${_escT(t.title)}</div><button class="task-act" type="button" onclick="doneDaejangTodo(${t.id})">✅</button></div>
      <div class="task-meta"><span class="task-pill" style="${t._cls==='overdue'?'color:#fca5a5;border-color:#7f1d1d;':''}">${_escT(t.due_date||'')}</span><span class="task-pill">${_escT(t.category||'기타')}</span></div>
    </div>`).join('') : '<div class="task-msg">🎉 오늘·7일 이내 할 일이 없어요.</div>';
  } catch (e) { el.innerHTML = '<div class="task-msg">⚠️ 할 일 불러오기 실패</div>'; }
}
async function addDaejangTodo() {
  const inp = (document.getElementById('dtodo-pin').value || '').trim();
  if (inp) _dtodoPin = inp;
  if (!_dtodoPin) { alert('먼저 위 대장 할 일 PIN을 입력해 주세요'); return; }
  const tEl = document.getElementById('dtodo-title');
  const title = (tEl.value || '').trim();
  if (!title) { alert('할 일 제목을 입력해 주세요'); tEl.focus(); return; }
  const r = await fetch('/api/todo/add', {method:'POST', headers:{'Content-Type':'application/json'},
    body:JSON.stringify({pin:_dtodoPin, title, due_date:document.getElementById('dtodo-date').value, category:document.getElementById('dtodo-cat').value})}).then(x=>x.json());
  if (!r.ok) { alert(r.msg||'추가 실패'); return; }
  tEl.value = '';
  loadDaejangTodos();
}
async function doneDaejangTodo(id) {
  if (!_dtodoPin) return;
  await fetch('/api/todo/toggle', {method:'POST', headers:{'Content-Type':'application/json'},
    body:JSON.stringify({pin:_dtodoPin, id, done:true})});
  loadDaejangTodos();
}
document.getElementById('dtodo-pin').addEventListener('keydown', e => { if (e.key === 'Enter') loadDaejangTodos(); });
document.getElementById('dtodo-title').addEventListener('keydown', e => { if (e.key === 'Enter') addDaejangTodo(); });
// ★ 12-31 홈 '대장 아침 한 장'
const _won = v => (v>0?'+':'') + Math.round(v).toLocaleString() + '원';
const _e = s => String(s ?? '').replace(/[&<>]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
const _pc = v => v==null ? '-' : `<span class="${v>0?'up':(v<0?'dn':'')}">${v>0?'+':''}${(+v).toFixed(1)}%</span>`;
document.querySelectorAll('a[data-vbt]').forEach(a=>{if(location.hostname)a.href=location.protocol+'//'+location.hostname+':5200/'});   // ★ 12-31 대장 '홈에도 VBT'
async function homeBoard() {
  try {
    const H = await fetch('/api/home', {cache:'no-store'}).then(r=>r.json());
    const W = H.weather || {};
    document.getElementById('kw-state').textContent = W.state || '—';
    if (W.score != null) {
      document.getElementById('kw-bar').style.width = Math.max(2, Math.min(100, W.score)) + '%';
      const d = W.prev != null ? W.score - W.prev : null;
      document.getElementById('kw-sub').innerHTML = `100점 <b>${(+W.score).toFixed(1)}</b>${d!=null?` (${d>=0?'▲':'▼'}${Math.abs(d).toFixed(1)})`:''} · 글로벌 ${(+W.global).toFixed(0)} · 국내 ${(+W.kr).toFixed(0)}`
        + (W.ai ? `<br>AI 검토: ${_e(W.ai)}` : '') + (W.date && W.date !== W.today ? ` · <span style="color:#facc15">${_e(W.date)} 판정</span>` : ` · ${_e(W.at)} 판정`);
    }
    const hot = H.hot || [];
    document.getElementById('h-hot').innerHTML = hot.length ? hot.map(r => `<div class="r"><span>${_e(r.card)} <b>${_e(r.name)}</b> ${_pc(r.flu)}</span><small>${_e(r.at||'')}</small></div>`).join('')
      : `<div class="r"><small>${_e(H.hot_note || '오늘 카드 아직 없음 — 장 열리면 09:05부터')}</small></div>`;
    const qa = H.qa || [];
    document.getElementById('h-qa').innerHTML = qa.length ? qa.map(r => `<div class="r"><span><b>${_e(r.name)}</b> <small>${_e(r.who)} ${r.days>=40?'40일↑':r.days+'일'}${r.both?' 🤝':''}</small></span><small>시총 ${r.pct}% · 그동안 ${r.run>0?'+':''}${r.run}%</small></div>`).join('')
      : '<div class="r"><small>조건 맞는 종목 없음</small></div>';
    const S = H.sys || {};
    document.getElementById('h-sys-at').textContent = (S.open_today === false ? '오늘 휴장 · ' : (S.live ? '장중 · ' : '장 밖 · ')) + (S.at || '');
    document.getElementById('h-sys').innerHTML = (S.items || []).map(x => {
      const cls = x.state==='✅'?'ok':(x.state==='⚠️'?'warn':(x.state==='🔴'?'bad':'rest'));
      return `<div class="chip ${cls}"><span class="t">${_e(x.last)}</span>${x.state} <b>${_e(x.name)}</b><div class="d">${_e(x.desc)}</div></div>`; }).join('');
  } catch (e) { document.getElementById('h-sys').textContent = '불러오기 실패'; }
}
window.homePrivate = async function(pin) {
  try {
    const r = await fetch('/api/home_private', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({pin})}).then(x=>x.json());
    if (!r.ok) return;
    const K = r.kiwoom || {};
    const el = document.getElementById('kk-last');
    el.textContent = K.last_pnl != null ? _won(K.last_pnl) : '—';
    el.className = 'k-v ' + ((K.last_pnl||0) >= 0 ? 'up' : 'dn');
    document.getElementById('kk-sub').innerHTML = `${_e((K.last_date||'').slice(5))} 실현 · <b>${_e((K.month||'').slice(5))}월 ${_won(K.month_pnl||0)}</b><br>플러스 날 ${K.plus_days||0}/${K.days||0}일`;
    document.querySelector('#k-kiwoom .k-lock').textContent = '🔓';
  } catch (e) {}
};
homeBoard(); setInterval(homeBoard, 60000);
</script>
</body>
</html>"""


# ============================================================
# API 엔드포인트
# ============================================================
@app.route("/")
def index():
    # ★ 12-21 대장: 홈은 상단 좁은 바 대신 좌측 큰 메뉴(회의실 포함) + 우측 진행 중인 작업 패널
    return render_template_string(HTML)


@app.route("/api/home")
def api_home():
    """★ 12-31 홈 '대장 아침 한 장' — 날씨·당일 부각 요약·조용한 매집 상위 3·지금 돌아가는 것(개인 정보 없음)."""
    import home_board
    import hot_pick
    import quiet_accum
    today = datetime.date.today().isoformat()
    out = {"weather": home_board.weather(today), "sys": home_board.status()}
    try:
        d = hot_pick.load_cards(today)
        C = d.get("cards") or {}
        names = {"stair_now": "① 계단", "sector_now": "② 섹터", "turn_now": "③ 거래", "high_now": "④ 눌림돌파",
                 "stair": "① 계단", "sector": "② 섹터", "turn": "③ 거래", "inv": "⑤ 외인·기관", "news": "⑥ 뉴스·공시"}
        keys = ["stair_now", "sector_now", "turn_now", "high_now"] if C.get("stair_now") else ["stair", "sector", "turn"]
        hot = []
        for k in keys + ["inv", "news"]:
            rows = (C.get(k) or {}).get("rows") or []
            if rows:
                hot.append({"card": names[k], "name": rows[0]["name"], "flu": rows[0].get("flu"), "at": (C.get(k) or {}).get("at")})
        out["hot"] = hot
        if not d.get("cards"):
            out["hot_note"] = "오늘은 휴장 — 1-4(월) 10:05부터" if not out["sys"].get("open_today") else "오늘 카드 아직 없음 — 장 열리면 09:05부터"
    except Exception as e:
        out["hot"], out["hot_err"] = [], str(e)[:100]
    try:
        out["qa"] = (quiet_accum.load().get("rows") or [])[:3]
    except Exception:
        out["qa"] = []
    r = jsonify(out)
    r.headers["Cache-Control"] = "no-store"
    return r


@app.route("/api/home_private", methods=["POST"])
def api_home_private():
    """★ 12-31 홈 '대장 키움' 칸 — 대장 실현손익(개인 정보라 PIN)."""
    import home_board
    if not _pin_ok(request.get_json(silent=True) or {}):
        return jsonify({"ok": False})
    return jsonify({"ok": True, "kiwoom": home_board.kiwoom()})


@app.route("/api/summary")
def api_summary():
    """당일 봇별 손익 요약"""
    return jsonify(get_today_summary())


_POS_Q = {"t": 0.0, "q": {}}
ACTIVE_BOTS = ("sbot", "daybot")


def positions_rows(master_rows: list, daybot_state: dict, q: dict, sbot_state: dict = None) -> list:
    """★ 12-09 대장 "보유 포지션 정리" — ① 은퇴 봇(nbot·sbo2·sbot2·cbot) 유령 줄 빼고 ② daybot은 상태 파일(30% 익절 뒤 수량)로
    ③ 지금 시세(q)로 현재가·손익 다시 계산(daybot 줄은 산 날 값 그대로 멈춰 있었음)."""
    det = ((sbot_state or {}).get("last_status") or {}).get("positions_detail") or {}
    if det:                                # sbot도 자기 상태 파일 기준(평단이 추매 뒤 바뀌면 master_positions는 하루 늦음)
        rows = [{"bot_type": "sbot", "code": c, "stock_name": p.get("name", c), "entry_price": p.get("entry_price"),
                 "qty": p.get("qty"), "buy_tag": p.get("buy_tag", ""), "stage": 0, "current_price": p.get("current")}
                for c, p in det.items()]
    else:
        rows = [dict(p) for p in master_rows if p.get("bot_type") == "sbot"]
    names = (daybot_state or {}).get("code_name_map", {}) or {}
    for code, p in ((daybot_state or {}).get("positions") or {}).items():
        rows.append({"bot_type": "daybot", "code": code, "stock_name": names.get(code, code), "entry_price": p.get("entry_price"),
                     "qty": p.get("qty"), "buy_tag": p.get("buy_tag", ""), "stage": p.get("stage") or 0,
                     "current_price": p.get("entry_price"), "buy_time": p.get("buy_time", "")})
    for r in rows:
        px = (q.get(r["code"]) or {}).get("price")
        if px:
            r["current_price"] = px
        ep, cp, qty = r.get("entry_price") or 0, r.get("current_price") or 0, r.get("qty") or 0
        r["profit_rate"] = round((cp / ep - 1) * 100, 2) if ep and cp else None
        r["profit_krw"] = round((cp - ep) * qty) if ep and cp else 0
    return rows


@app.route("/api/positions")
def api_positions():
    """보유중 포지션 — sbot(master_positions)·daybot(상태 파일) + 지금 시세(30초 캐시)."""
    import time as _t
    from common_utils import read_state
    ds = read_state(os.path.join(_BASE, "daybot_state.json"), default={})
    ss = read_state(os.path.join(_BASE, "sbot_state.json"), default={})
    rows = positions_rows(get_all_positions(), ds, {}, ss)
    now = _t.time()
    if now - _POS_Q["t"] > 30 and rows:
        try:
            from kis_api import KisAPI
            mk, _ = anchor_session(datetime.datetime.now().strftime("%H%M"))
            _POS_Q.update(t=now, q=multi_price(KisAPI.for_quotes(), sorted({r["code"] for r in rows}), mk) or {})
        except Exception:
            _POS_Q["t"] = now
    return jsonify(positions_rows(get_all_positions(), ds, _POS_Q["q"], ss))


@app.route("/api/risk")
def api_risk():
    """리스크 상태"""
    return jsonify(get_status())


@app.route("/api/themes")
def api_themes():
    """sector_monitor 테마 TOP5"""
    try:
        if not os.path.exists(SECTOR_DB):
            return jsonify([])
        conn = sqlite3.connect(SECTOR_DB, timeout=3)
        conn.execute("PRAGMA query_only=ON")
        rows = conn.execute("""
            SELECT theme_nm, flu_rt, trde_amt
            FROM sector_flow
            WHERE ts >= datetime('now', '-10 minutes', 'localtime')
            GROUP BY theme_nm
            ORDER BY CAST(flu_rt AS REAL) DESC
            LIMIT 5
        """).fetchall()
        conn.close()
        return jsonify([
            {"theme_nm": r[0], "flu_rt": r[1], "trde_amt": r[2]}
            for r in rows
        ])
    except Exception as e:
        return jsonify([])


@app.route("/api/pause", methods=["POST"])
def api_pause():
    ok = pause_all("대시보드")
    return jsonify({"ok": ok, "msg": "🚨 전봇 긴급중단 완료"})


def _pin_ok(data) -> bool:
    """★ 12-09 아라 대시보드 지도 메모 2: 재개·한도 변경은 PIN 없이 됐음(/lina 매도는 PIN) → 같은 DASHBOARD_PIN.
    긴급중단은 막는 쪽이라 PIN 없이 그대로(급할 때 바로)."""
    import hmac
    want = os.getenv("DASHBOARD_PIN", "")
    return bool(want) and hmac.compare_digest(str((data or {}).get("pin") or ""), want)


@app.route("/api/resume", methods=["POST"])
def api_resume():
    if not _pin_ok(request.get_json(silent=True)):
        return jsonify({"ok": False, "msg": "❌ PIN이 틀렸거나 없어요"})
    ok = resume_all()
    return jsonify({"ok": ok, "msg": "✅ 전봇 재개 완료"})


@app.route("/api/set_limit", methods=["POST"])
def api_set_limit():
    data  = request.get_json(silent=True) or {}
    if not _pin_ok(data):
        return jsonify({"ok": False, "msg": "❌ PIN이 틀렸거나 없어요"})
    limit = int(data.get("limit", 700000))
    ok    = set_daily_loss_limit(limit)
    return jsonify({"ok": ok, "msg": f"✅ 한도 {limit:,}원 설정 완료"})


@app.route("/care")
def care_page():
    """★ 12-17 대장 '🛡️ KIWOOM CARE' — 리나 등록 + 보유 점검 한 화면(① 실시간 관리 · ② 평가·대응), 열 때마다 PIN. 손님 :5100엔 없음."""
    import kiwoom_care_view
    import bot_overview
    from flask import make_response
    r = make_response(kiwoom_care_view.HTML.replace("<body>", "<body>" + bot_overview.NAV, 1))
    r.headers["Cache-Control"] = "no-store"
    return r


@app.route("/lina")
@app.route("/holdings")
def care_old_pages():
    """★ 12-17 예전 리나 화면·보유 점검은 KIWOOM CARE로 합침."""
    from flask import redirect
    return redirect("care")


@app.route("/api/care", methods=["POST"])
def api_care():
    """PIN 필수 — 리나 등록(실시간) + 평가(누리·아라) + 정리 기록. 평가 줄은 종목코드로 리나 줄에 붙임."""
    import lina_watch_view
    import holdings_review
    data = request.get_json(silent=True) or {}
    if not _pin_ok(data):
        return jsonify({"ok": False, "msg": "❌ PIN이 틀렸거나 없어요"})
    try:
        lina = lina_watch_view.build()
        rv = holdings_review.items()
        by = {r["code"]: r for r in rv}
        for x in lina.get("rows") or []:
            r = by.get(x.get("code"))
            if r:
                x["review"] = {k: r.get(k) for k in ("nuri_tag", "ara_tag", "split", "credit")}
        try:                                           # ★ 2027-01-02 🔥 보유 과열(hold_overheat — 리나 21:05, 최근 3일 안 것만)
            import hold_overheat
            oh = hold_overheat.latest()
            fresh = lambda d: d and (datetime.date.today() - datetime.date.fromisoformat(d)).days <= 3
            for x in lina.get("rows") or []:
                o = oh.get(x.get("code"))
                if o and fresh(o[2]):
                    x["overheat"] = {"stage": o[0], "why": o[1], "date": o[2]}
        except Exception:
            pass
        try:                                           # ★ 2027-01-02 📝 매수 메모(buy_notes — 대장이 적는 왜 샀나·어디까지)
            import buy_notes
            buy_notes.attach(lina.get("rows") or [])
        except Exception:
            pass
        done = sorted([d for d in holdings_review.items(include_done=True) if d.get("done_at")], key=lambda d: d["done_at"], reverse=True)
        return jsonify({"ok": True, "lina": lina, "review": rv, "done": done})
    except Exception as e:
        return jsonify({"ok": False, "msg": str(e)[:200]})


@app.route("/api/care/note", methods=["POST"])
def api_care_note():
    """★ 2027-01-02 📝 매수 메모 저장 — PIN 필수(대장 개인 메모, git 밖 DB)."""
    import buy_notes
    data = request.get_json(silent=True) or {}
    if not _pin_ok(data):
        return jsonify({"ok": False, "pin": False, "msg": "❌ PIN이 틀렸거나 없어요"})
    try:
        return jsonify(buy_notes.save(data.get("code"), data.get("reg_at"), data.get("name"),
                                      data.get("why"), data.get("target"), data.get("exit")))
    except Exception as e:
        return jsonify({"ok": False, "msg": str(e)[:200]})


@app.route("/api/lina", methods=["GET", "POST"])
def api_lina():
    """★ 12-17 PIN 없이는 안 줌(KIWOOM CARE — 대장 보유 정보)."""
    import lina_watch_view
    if not _pin_ok(request.get_json(silent=True) or {}):
        return jsonify({"ok": False, "msg": "❌ PIN 필요 — KIWOOM CARE(/care)에서 보세요"}), 403
    return jsonify(lina_watch_view.build())


@app.route("/api/lina/act", methods=["POST"])
def api_lina_act():
    """리나 등록종목 [전량 매도]/[해제만] — PIN 필요(2026-10-20)"""
    import lina_watch_view
    d = request.get_json(silent=True) or {}
    return jsonify(lina_watch_view.act(str(d.get("key", "")), str(d.get("action", "")), str(d.get("pin", ""))))


@app.route("/feed")
def feed_page():
    """키키·리나·산야 메시지 모아보기(2026-10-20)"""
    import discord_feed
    import bot_overview
    return discord_feed.HTML.replace("<body>", "<body>" + bot_overview.NAV, 1)


@app.route("/bots")
def bots_page():
    """🧭 봇 지도 + 변경 이력(2026-10-22, 12-09 지도와 합침)"""
    import bot_overview
    from flask import make_response
    r = make_response(bot_overview.page())
    r.headers["Cache-Control"] = "no-store"
    return r


@app.route("/api/bots")
def api_bots():
    import bot_overview
    return jsonify(bot_overview.build())


@app.route("/engines")
def engines_page():
    """엔진 대항전 바로 보기(2026-10-24)"""
    import bot_overview
    return bot_overview.engines_html()


@app.route("/api/engines")
def api_engines():
    """엔진 대항전 — p=day|week|month (2026-10-24)"""
    import engine_board
    return jsonify(engine_board.board(request.args.get("p", "week")))


@app.route("/api/tunnel")
def api_tunnel():
    """★ 12-31 대항전 '🚇 터널' 탭 — 매수 터널 실제·👻 그림자 판정과 그 뒤 성적 (p=day|week|all, 읽기 전용)."""
    import tunnel_board
    r = jsonify(tunnel_board.board(request.args.get("p", "all")))
    r.headers["Cache-Control"] = "no-store"
    return r


@app.route("/weather")
def weather_page():
    """자금시장 날씨판(키키 관제)·분야 날씨·이벤트(2026-11-17)"""
    import weather_view
    import bot_overview
    return weather_view.HTML.replace("<body>", "<body>" + bot_overview.NAV, 1)


@app.route("/api/weather")
def api_weather():
    import weather_view
    return jsonify(weather_view.build())


@app.route("/map")
def map_page():
    """우리 섹터맵 — 한투 관심그룹 히트맵(2026-11-24)"""
    import heatmap_view
    import bot_overview
    from flask import make_response
    r = make_response(heatmap_view.HTML.replace("<body>", "<body>" + bot_overview.NAV, 1))
    r.headers["Cache-Control"] = "no-store"
    return r


@app.route("/api/map")
def api_map():
    import kr_heatmap
    r = jsonify(kr_heatmap.build())
    r.headers["Cache-Control"] = "no-store"          # ★ 11-25 폰 브라우저가 어제 데이터를 붙잡던 문제
    return r


@app.route("/picks")
def picks_page():
    """오늘의 후보 — 고무공·반도체·방패, 리나 09:10 계산(2026-11-26)"""
    import picks_view
    import bot_overview
    import fv_card
    from flask import make_response
    r = make_response(fv_card.inject(picks_view.HTML).replace("<body>", "<body>" + bot_overview.NAV, 1))   # ★ 12-15 💎·📒 한 줄
    r.headers["Cache-Control"] = "no-store"
    return r


@app.route("/api/picks")
def api_picks():
    import morning_picks
    r = jsonify(morning_picks.load())
    r.headers["Cache-Control"] = "no-store"
    return r


@app.route("/api/quiet_accum")
def api_quiet_accum():
    """★ 12-29 🧲 조용한 매집(기관·외인 연속 순매수) — kiwoom_flow.db 읽기 전용, 날짜가 같으면 캐시."""
    import quiet_accum
    r = jsonify(quiet_accum.load())
    r.headers["Cache-Control"] = "no-store"
    return r


@app.route("/api/hot_picks")
def api_hot_picks():
    """★ 12-29 ⚡ 당일 부각(대장 키움 단타용) — 섹터 수집기 스레드가 hot_pick.db에 남긴 카드. 오늘 것 없으면 마지막 날."""
    import hot_pick
    today = datetime.date.today().isoformat()
    d = hot_pick.load_cards(today)
    if not d.get("cards"):
        d = hot_pick.load_cards()
    r = jsonify(d)
    r.headers["Cache-Control"] = "no-store"
    return r


_ANCHOR_LIVE = {"t": 0.0, "data": None}


def multi_price(api, codes: list, mk: str) -> dict:
    """★ 12-15 프리장·애프터(NX)에 NXT 없는 종목은 시세 0 → 그 종목만 KRX(정규장 종가)로 채움."""
    q = api.get_multi_price(codes, pause=0.2, market=mk) if codes else {}
    if mk == "NX":
        miss = [c for c in codes if not (q.get(c) or {}).get("price")]
        if miss:
            q.update({c: v for c, v in api.get_multi_price(miss, pause=0.2, market="J").items() if (v or {}).get("price")})
    return q


def anchor_session(hhmm: str) -> tuple:
    """(한투 시장 구분, 설명) — 프리장·애프터는 NXT 시세, 정규장은 KRX."""
    if "0800" <= hhmm < "0900":
        return "NX", "프리장(NXT)"
    if "0900" <= hhmm < "1530":
        return "J", "정규장"
    if "1530" <= hhmm < "2000":
        return "NX", "애프터(NXT)"
    return "J", "마감 기준"


@app.route("/api/anchor_live")
def api_anchor_live():
    """★ 12-06 대장 — ⚓ 닻 카드의 한국 묶음 '지금 등락'(프리장 선취매·아직 안 오른 녀석 찾기용). 60초 캐시, 시세 전용 키."""
    import time as _t
    now = _t.time()
    if _ANCHOR_LIVE["data"] is None or now - _ANCHOR_LIVE["t"] > 60:
        import us_pairs
        from kis_api import KisAPI
        mk, label = anchor_session(datetime.datetime.now().strftime("%H%M"))
        try:
            q = multi_price(KisAPI.for_quotes(), us_pairs.anchor_codes(), mk)
            data = {"session": label, "at": datetime.datetime.now().strftime("%H:%M"),
                    "q": {c: {"chg": v.get("chg"), "price": v.get("price")} for c, v in q.items() if v.get("price")}}
        except Exception as e:
            data = {"session": label, "err": str(e)[:200], "q": {}}
        _ANCHOR_LIVE.update(t=now, data=data)
    r = jsonify(_ANCHOR_LIVE["data"])
    r.headers["Cache-Control"] = "no-store"
    return r


_PICKS_LIVE = {"t": 0.0, "data": None}


def picks_codes(d: dict) -> list:
    """🎯 후보 고무공·반도체·반작용 카드에 나온 종목 코드(좋은 목록·교체·지켜보기)."""
    out = [r.get("code") for r in (d.get("rubber") or [])]
    for k in ("semi", "counter"):
        s = d.get(k) or {}
        for part in ("good", "swap", "watch"):
            out += [r.get("code") for r in (s.get(part) or [])]
    out += [r.get("code") for r in ((d.get("prop") or {}).get("good") or [])]      # ★ 12-25 🏔️ 버팀목
    out += [r.get("code") for r in ((d.get("lowpbr2") or {}).get("good") or [])]   # ★ 12-25 💰 저PBR2
    return list(dict.fromkeys(c for c in out if c))


@app.route("/api/picks_live")
def api_picks_live():
    """★ 12-13 대장 '고무공·반도체·반작용만 현재가가 빠져 괴리감' — 세 카드 종목 지금 등락(닻 카드와 같은 방식: 프리장·애프터는 NXT,
    60초 캐시, 시세 전용 키). 카드 숫자(고점 대비·1개월 등)는 새벽 계산 그대로, 이름 옆 색 숫자만 지금 값."""
    import time as _t
    now = _t.time()
    if _PICKS_LIVE["data"] is None or now - _PICKS_LIVE["t"] > 60:
        import morning_picks
        from kis_api import KisAPI
        mk, label = anchor_session(datetime.datetime.now().strftime("%H%M"))
        try:
            codes = picks_codes(morning_picks.load())
            q = multi_price(KisAPI.for_quotes(), codes, mk)
            data = {"session": label, "at": datetime.datetime.now().strftime("%H:%M"),
                    "q": {c: {"chg": v.get("chg"), "price": v.get("price")} for c, v in q.items() if v.get("price")}}
        except Exception as e:
            data = {"session": label, "err": str(e)[:200], "q": {}}
        _PICKS_LIVE.update(t=now, data=data)
    r = jsonify(_PICKS_LIVE["data"])
    r.headers["Cache-Control"] = "no-store"
    return r


_PICKS_EXTRA = {"t": 0.0, "data": None}
FV_PUBLIC = ("date", "code", "name", "grp", "price", "op_base", "op_src", "op_yoy", "op_mult", "mult_basis", "fv_op", "bps",
             "roe_base", "fv_srim", "fv_cons", "cons_date", "debt_ratio", "gap_op", "gap_srim", "gap_cons", "gap_med", "grade", "flags",
             "rel_op", "rel_srim", "rel_cons", "cons_src")


def picks_extra_data(codes: list, today: str = None, ledger_db: str = None, fv_db: str = None) -> dict:
    """★ 12-15 대장 '오늘의 후보에 특징을 넣어 주면 신뢰성' — 후보 종목별 💎 적정주가(저장된 것) + 📒 최근 14일 특징주(최대 3개).
    손님 화면도 같은 함수 — 공개 정보만(우리 보유·등록·장부 출처 문구 없음)."""
    import fair_value
    today = today or datetime.date.today().isoformat()
    fv = fair_value.many(codes, today, fv_db) if codes else {}
    feats = {}
    if codes:
        try:
            import news_ledger
            c = sqlite3.connect(f"file:{ledger_db or news_ledger.DB_PATH}?mode=ro", uri=True, timeout=5)
            since = (datetime.date.fromisoformat(today) - datetime.timedelta(days=14)).isoformat()
            q = ",".join("?" * len(codes))
            for d, code, reason in c.execute(f"SELECT date, code, reason FROM manual_feature WHERE code IN ({q}) AND date >= ? "
                                             f"ORDER BY date DESC, row_no", list(codes) + [since]):
                lst = feats.setdefault(code, [])
                if len(lst) < 3:
                    lst.append({"date": d, "head": (reason or "").split("▷")[0].strip()[:80], "reason": (reason or "")[:900]})
            c.close()
        except Exception as e:
            print(f"⚠️ [후보 특징주] {e}")
    out = {}
    try:
        import stock_report
    except Exception:
        stock_report = None
    for code in codes:
        x = {}
        if code in fv:
            x["fv"] = {k: fv[code].get(k) for k in FV_PUBLIC}
        if stock_report:
            try:                                       # ★ 12-15 🧾 평가서(증권사 공개 평가 + 우리 눈금 — 손님 화면에도 같은 것)
                rep = stock_report.build(code, fv.get(code), day=today)
                if rep["good"] or rep["warn"] or rep.get("bv", {}).get("n"):
                    x["rep"] = rep
            except Exception as e:
                print(f"⚠️ [평가서] {code}: {e}")
        if code in feats:
            x["feat"] = feats[code]
        if x:
            out[code] = x
    return out


@app.route("/api/picks_extra")
def api_picks_extra():
    """🎯 후보 종목 줄 아래 '💎 딱지 + 📒 특징주 한 줄' — 5분 캐시(손님 화면도 이 함수를 빌려 씀)."""
    import time as _t
    now = _t.time()
    if _PICKS_EXTRA["data"] is None or now - _PICKS_EXTRA["t"] > 300:
        try:
            import morning_picks
            data = {"d": picks_extra_data(picks_codes(morning_picks.load()))}
        except Exception as e:
            data = {"d": {}, "err": str(e)[:200]}
        _PICKS_EXTRA.update(t=now, data=data)
    r = jsonify(_PICKS_EXTRA["data"])
    r.headers["Cache-Control"] = "no-store"
    return r


_MKCARD_LIVE = {"t": 0.0, "data": None}


def mkcard_rows(picks: list, q: dict) -> list:
    """★ 12-09 매경 추천 카드 + 지금 시세 → 매수가 대비·목표/손절까지 남은 폭·도달 표시."""
    out = []
    for p in picks:
        r = dict(p)
        px = (q.get(p.get("code")) or {}).get("price")
        r["price"], r["chg"] = px, (q.get(p.get("code")) or {}).get("chg")
        b, t, s = p.get("buy"), p.get("target"), p.get("stop")
        r["vs_buy"] = round((px / b - 1) * 100, 1) if px and b else None
        r["to_target"] = round((t / px - 1) * 100, 1) if px and t else None
        r["hit"] = "🎯 목표 도달" if px and t and px >= t else ("🛑 손절선 아래" if px and s and px <= s else "")
        out.append(r)
    return out


@app.route("/api/mk_cards")
def api_mk_cards():
    """★ 12-09 🎯 후보 '📺 유튜브 카드' — 매경·MTN 화면 추천 카드(intelligence/mk_cards.db) 최근 10방송일 3번 이상(12-16~, 전 2번) + 지금 시세. 2분 캐시."""
    import time as _t
    now = _t.time()
    if _MKCARD_LIVE["data"] is None or now - _MKCARD_LIVE["t"] > 120:
        import mk_cards
        from kis_api import KisAPI
        mk, label = anchor_session(datetime.datetime.now().strftime("%H%M"))
        picks = mk_cards.repeated()          # ★ 12-09 "2회 이상만" → 12-16 3회 이상(mk_cards.REPEAT_MIN)
        try:
            codes = sorted({p["code"] for p in picks if p.get("code")})
            q = multi_price(KisAPI.for_quotes(), codes, mk)
            data = {"rows": mkcard_rows(picks, q), "session": label, "at": datetime.datetime.now().strftime("%H:%M")}
        except Exception as e:
            data = {"rows": mkcard_rows(picks, {}), "session": label, "err": str(e)[:200]}
        _MKCARD_LIVE.update(t=now, data=data)
    r = jsonify(_MKCARD_LIVE["data"])
    r.headers["Cache-Control"] = "no-store"
    return r


_LOWPBR_LIVE = {"t": 0.0, "data": None}


HOT_5D = 15.0      # ★ 12-08 대장 '5일 정도' — 최근 5거래일 이만큼 넘게 오르면 🔥(이미 달린 종목, 오리온홀딩스 3일 +22%)


def _close_5d(names: list) -> dict:
    """{종목명: 5거래일 전 종가} — 리나 일봉(kr_stock_daily_data)에서. 하루 한 번 캐시."""
    import sqlite3 as _sq
    today = datetime.date.today().isoformat()
    if _C5.get("day") == today:
        return _C5["data"]
    out = {}
    try:
        c = _sq.connect(f"file:{os.path.join(_BASE, 'lina_bot', 'kr_theme_finance.db')}?mode=ro", uri=True, timeout=5)
        ds = [r[0] for r in c.execute("SELECT DISTINCT date FROM kr_stock_daily_data WHERE date < ? ORDER BY date DESC LIMIT 5", (today,))]
        if len(ds) == 5:
            q = ",".join("?" * len(names))
            out = {n: p for n, p in c.execute(f"SELECT stock_name, close_price FROM kr_stock_daily_data WHERE date=? "
                                               f"AND stock_name IN ({q})", [ds[-1]] + list(names)) if p}
        c.close()
    except Exception as e:
        print(f"⚠️ [저PBR 카드] 5일 전 종가 읽기 실패: {e}")
    _C5.update(day=today, data=out)
    return out


_C5 = {"day": "", "data": {}}


def _lp_row(code, name, pbr, mcap, price, chg, hi, fin, c5: dict = None) -> dict:
    import semi_pick
    h, f = hi.get(code), fin.get(code) or {}
    dd = ((price / max(h, price) - 1) * 100) if h else None
    has_cons = f.get("op_diff") is not None
    return {"code": code, "name": name, "pbr": pbr, "mcap": mcap, "chg": chg,
            "hold": any(k in (name or "") for k in ("홀딩스", "지주")) or name in HOLDCO_NAMES,
            "dd": dd, "bucket": semi_pick.bucket(dd),
            # ★ 12-08 아라 1: 증권사 추정치(컨센서스)가 없으면 '감소'(📉)가 아니라 '모름'(None → 화면 ❓) — 통과는 안 시킴
            "grow": semi_pick.grow_ok(f) if has_cons else (True if semi_pick.grow_alt(f) else None),
            "grow_src": "추정" if has_cons else ("실적" if semi_pick.grow_alt(f) else ""),   # ★ 12-08 추정치 없으면 실적(최근 4분기·분기 전년비)
            "op_diff": f.get("op_diff") if has_cons else f.get("ttm_diff"), "q_yoy": f.get("q_yoy"), "q_label": f.get("q_label"),
            "r5": ((price / c5[name] - 1) * 100) if c5 and c5.get(name) else None}


def lowpbr_rows(rows: list, q: dict, top: int = 15, hi: dict = None, fin: dict = None, prev: dict = None,
                codes_ready: bool = None, c5: dict = None) -> dict:
    """★ 12-08 대장 '저PBR만 따로 모아 오늘의 후보에' — 질 좋은 저PBR 목록(low_pbr_watch) × 지금 등락 → 오른 순.
    ★ 12-08 대장 '김태성 방식 가미' — 6개월 고점 대비(dd)·버킷(💎 -50%↓ 👀 -30~-50% 🌱)·올해 영업이익 증가(grow)를 붙임."""
    import semi_pick
    hi, fin = hi or {}, fin or {}
    out, byc = [], {}
    for code, name, pbr, mcap in rows:
        v = q.get(code) or {}
        if not v.get("price"):
            # ★ 12-08 아라 3-2: 프리장·애프터엔 NXT 없는 종목(36개)이 0원이라 빠졌음 → 등락 순위엔 빼되,
            #   김태성 목록(고점·실적 기준)엔 전 거래일 종가로 넣음
            if prev and prev.get(code):
                byc[code] = _lp_row(code, name, pbr, mcap, prev[code], None, hi, fin, c5)
            continue
        out.append(_lp_row(code, name, pbr, mcap, v["price"], v.get("chg"), hi, fin, c5))
    out.sort(key=lambda r: -(r["chg"] or 0))
    n = len(out)
    pool = out + list(byc.values())
    kim = sorted([r for r in pool if r["grow"] and r["dd"] is not None and r["dd"] <= semi_pick.WATCH_DD], key=lambda r: r["dd"])
    nocons = sum(1 for r in pool if r["grow"] is None)
    return {"kim": kim[:15], "kim_ready": bool(hi and fin) if codes_ready is None else codes_ready, "nocons": nocons,
            "n": n, "total": len(rows), "up": sum(1 for r in out if (r["chg"] or 0) > 0),
            "avg": (sum((r["chg"] or 0) for r in out) / n) if n else None, "top": out[:top],
            "hold_avg": (lambda h: sum(r["chg"] or 0 for r in h) / len(h) if h else None)([r for r in out if r["hold"]])}


HOLDCO_NAMES = {"SK", "LG", "GS", "한화", "CJ", "LS", "HD현대", "HDC", "효성", "두산", "코오롱", "DL", "OCI", "SK스퀘어", "삼성물산", "대덕", "영풍", "HS효성", "롯데지주"}


_LOWPBR_KIM = {"day": "", "busy": False}


def _lowpbr_kim(codes: list) -> tuple:
    """김태성 기준 재료(6개월 수정주가 고점·네이버 재무) — semi_pick 하루 캐시 파일에서 읽고, 오늘 것이 없으면
    뒤에서 한 번 채움(175종목 첫 계산 2~3분 — 그동안 카드는 등락만)."""
    import json as _j
    import threading as _th
    import semi_pick
    today = datetime.date.today().isoformat()

    def _read(path):
        try:
            with open(path, encoding="utf-8") as f:
                d = _j.load(f)
            if path == semi_pick.FIN_CACHE and d.get("v") != semi_pick.FIN_VER:
                return {}
            return d.get("data", {}) if d.get("date") == today else {}
        except (OSError, ValueError):
            return {}
    hi, fin = _read(semi_pick.HIGH_CACHE), _read(semi_pick.FIN_CACHE)
    missing = [c for c in codes if c not in hi or c not in fin]
    # ★ 12-08 아라 3-1: 하루 1회 잠금을 시작할 때 걸어 실패해도·월요일 목록이 바뀌어도 다시 안 채웠음 → 바쁘지 않으면 빠진 게 있을 때마다
    #   (단, 연속 실패로 네이버를 두드리지 않게 5분 간격)
    import time as _tm
    if missing and not _LOWPBR_KIM["busy"] and _tm.time() - _LOWPBR_KIM.get("tried", 0) > 300:
        _LOWPBR_KIM.update(busy=True, tried=_tm.time())

        def fill():
            try:
                semi_pick.highs_adj(missing)
                semi_pick.financials(missing)
            except Exception as e:
                print(f"⚠️ [저PBR 카드] 김태성 재료 채우기 실패: {e}")
            finally:
                _LOWPBR_KIM["busy"] = False
                _LOWPBR_LIVE["t"] = 0          # 다 채우면 다음 요청에 바로 반영
        _th.Thread(target=fill, daemon=True).start()
    return {c: h for c, h in hi.items() if h}, fin, not missing


@app.route("/api/lowpbr_live")
def api_lowpbr_live():
    """★ 12-08 🎯 오늘의 후보 '💰 저PBR' 카드 — 이틀째(12-07~08) 지주사·저PBR로 돈이 도는 흐름(대장 추정: 주가 누르기 방지).
    질 좋은 저PBR 목록(intelligence/low_pbr_watch, 매주 갱신)의 지금 등락. 2분 캐시, 시세 전용 키."""
    import time as _t
    now = _t.time()
    if _LOWPBR_LIVE["data"] is None or now - _LOWPBR_LIVE["t"] > 120:
        import low_pbr_watch
        from kis_api import KisAPI
        mk, label = anchor_session(datetime.datetime.now().strftime("%H%M"))
        try:
            rows = low_pbr_watch.current()
            codes = [r[0] for r in rows]
            q = multi_price(KisAPI.for_quotes(), codes, mk)
            hi, fin, ready = _lowpbr_kim(codes)
            data = dict(lowpbr_rows(rows, q, hi=hi, fin=fin, prev=low_pbr_watch.last_close(), codes_ready=ready,
                                    c5=_close_5d([r[1] for r in rows])), hot=HOT_5D,
                        session=label, at=datetime.datetime.now().strftime("%H:%M"))
        except Exception as e:
            data = {"session": label, "err": str(e)[:200], "top": []}
        _LOWPBR_LIVE.update(t=now, data=data)
    r = jsonify(_LOWPBR_LIVE["data"])
    r.headers["Cache-Control"] = "no-store"
    return r


@app.route("/botmap")
def botmap_page():
    """★ 12-08 🧭 봇 지도 → 12-09 /bots 첫 탭으로 합침(예전 주소는 그리로 보냄)."""
    from flask import redirect
    return redirect("bots")


@app.route("/stocknews")
def stocknews_page():
    """★ 12-13 대장 '오늘은 종목' — 종목 뉴스 이력·키워드 검색·강세+뉴스(대장 엑셀 두 개를 화면으로)"""
    import stocknews_view
    import bot_overview
    import fv_card
    from flask import make_response
    html = stocknews_view.HTML.replace("</style>", fv_card.CSS + "</style>", 1).replace(
        "</body>", "<script>" + fv_card.FV_JS + fv_card.REP_JS + "</script></body>", 1)   # ★ 12-15 💎 3눈금 · 🧾 평가서
    r = make_response(html.replace("<body>", "<body>" + bot_overview.NAV, 1))
    r.headers["Cache-Control"] = "no-store"
    return r


@app.route("/api/stocknews/<kind>")
def api_stocknews(kind):
    import news_ledger
    q = (request.args.get("q") or "").strip()[:40]
    try:
        if kind == "stock":
            m = news_ledger.resolve(q)
            code, name = m[0] if m else ("", "")
            d = {"matches": m, "code": code, "name": name, "items": news_ledger.history(code, name) if name else [],
                 "status": news_ledger.status(code)}
            if code:
                try:                                   # ★ 12-15 💎 적정주가 3눈금(오늘 계산이 없으면 지금 계산해 저장)
                    import fair_value
                    d["fv"] = fair_value.one(code)
                except Exception as e:
                    d["fv_err"] = str(e)[:120]
                try:                                   # ★ 12-15 🧾 종목 객관 평가서(증권사 평가 × 우리 3눈금)
                    import stock_report
                    d["report"] = stock_report.build(code, d.get("fv"))
                except Exception as e:
                    d["report_err"] = str(e)[:120]
        elif kind == "keyword":
            d = {"items": news_ledger.keyword(q)}
        elif kind == "movers":
            d = news_ledger.movers(sort=request.args.get("sort", "up") if request.args.get("sort") in ("up", "down", "value") else "up")
        else:
            d = {"error": "없는 화면"}
    except Exception as e:
        d = {"error": str(e)[:200], "items": [], "rows": []}
    r = jsonify(d)
    r.headers["Cache-Control"] = "no-store"
    return r


@app.route("/calendar")
def calendar_page():
    """이벤트 달력 — 1년치 이벤트 + 미리 사기 창(2026-11-28)"""
    import calendar_view
    import bot_overview
    from flask import make_response
    r = make_response(calendar_view.HTML.replace("<body>", "<body>" + bot_overview.NAV, 1))
    r.headers["Cache-Control"] = "no-store"
    return r


@app.route("/api/calendar")
def api_calendar():
    import event_hub
    d = event_hub.calendar_data()
    try:                                     # ★ 12-12 월별 단골 테마 2026판(방향타 — 매매 신호 아님)
        import season_themes
        d["season"] = {m: season_themes.month_2026(m) for m in range(1, 13)}
    except Exception as e:
        d["season"] = {}
        print(f"⚠️ [달력] 월별 테마 실패: {e}")
    r = jsonify(d)
    r.headers["Cache-Control"] = "no-store"
    return r


@app.route("/paste")
def paste_page():
    """★ 12-15 대장 '세이브 마감·특징주를 대시보드에 붙여 넣을 공간' — 대장 대시보드에만(손님 :5100엔 없음)"""
    import paste_view
    import bot_overview
    from flask import make_response
    r = make_response(paste_view.HTML.replace("<body>", "<body>" + bot_overview.NAV, 1))
    r.headers["Cache-Control"] = "no-store"
    return r


@app.route("/meeting")
def meeting_page():
    """★ 12-17 대장·누리·아라 💬 삼자 회의실 — 대장 대시보드에만(손님 :5100엔 없음)"""
    import meeting_room
    import bot_overview
    from flask import make_response
    r = make_response(meeting_room.HTML.replace("<body>", "<body>" + bot_overview.NAV, 1))
    r.headers["Cache-Control"] = "no-store"
    return r


@app.route("/theme")
def theme_page():
    """★ 12-22 🧭 오늘의 테마 — 시장 정보만(PIN 없음 · 손님 :5100엔 없음)."""
    import theme_view
    import bot_overview
    from flask import make_response
    r = make_response(theme_view.HTML.replace("<body>", "<body>" + bot_overview.NAV, 1))
    r.headers["Cache-Control"] = "no-store"
    return r


@app.route("/api/theme_today")
def api_theme_today():
    """★ 12-22 오늘의 테마 JSON (PIN 없음 · 보유 정보 없음)."""
    import theme_view
    day = (request.args.get("day") or "").strip()[:10] or None
    try:
        d = theme_view.get_theme_today(day=day, limit=20)
    except Exception as e:
        d = {"ok": False, "msg": str(e)[:200], "rows": []}
    r = jsonify(d)
    r.headers["Cache-Control"] = "no-store"
    return r


# ============================================================
# 대장 개인 생활 코너: /todo · /money · /farm · /smartfarm · /sugar (PIN 필수 · 손님 :5100 없음)
# ============================================================
def _life_pin_ok(data: dict = None) -> bool:
    d = data or {}
    if not d.get("pin"):
        hdr_pin = (request.headers.get("X-Dash-Pin") or "").strip()
        if hdr_pin:
            d = dict(d, pin=hdr_pin)
    return _pin_ok(d)


# ★ 12-31 대장 대시보드 개편: 메뉴 '🏡 생활'(할 일·가계부·혈당) · '🌾 농업'(농사·스마트팜)으로 묶고 안에서 고름
_LIFE_TABS = {"life": [("todo", "📋 할 일", "TODO_HTML"), ("money", "💰 가계부", "MONEY_HTML"), ("sugar", "🩸 혈당", "SUGAR_HTML")],
              "agri": [("farm", "🌱 농사", "FARM_HTML"), ("smartfarm", "🏠 스마트팜", "SMARTFARM_HTML")]}


def _life_page(html: str, group: str = None, tab: str = None):
    import bot_overview
    from flask import make_response
    sub = ""
    if group:
        sub = '<div class="subtab">' + "".join(
            f'<a href="{group}?t={k}"{" class=\"on\"" if k == tab else ""}>{label}</a>' for k, label, _h in _LIFE_TABS[group]) + "</div>"
        sub += f"<script>try{{localStorage.setItem('{group}_tab','{tab}')}}catch(e){{}}</script>"
    r = make_response(html.replace("<body>", "<body>" + bot_overview.NAV + sub, 1))
    r.headers["Cache-Control"] = "no-store"
    return r


def _life_group(group: str, tab: str = None):
    import life_view
    tabs = _LIFE_TABS[group]
    if not tab:                                     # 메뉴 눌러 들어오면 마지막에 본 칸(없으면 첫 칸)
        keys = [k for k, _l, _h in tabs]
        return (f"<script>let t='{keys[0]}';try{{const v=localStorage.getItem('{group}_tab');if({keys!r}.includes(v))t=v}}catch(e){{}}"
                f"location.replace('{group}?t='+t)</script>")
    hit = next((x for x in tabs if x[0] == tab), tabs[0])
    return _life_page(getattr(life_view, hit[2]), group, hit[0])


@app.route("/life")
def life_group_page():
    return _life_group("life", request.args.get("t"))


@app.route("/agri")
def agri_group_page():
    return _life_group("agri", request.args.get("t"))


@app.route("/todo")
def todo_page():
    return _life_group("life", "todo")


@app.route("/money")
def money_page():
    return _life_group("life", "money")


@app.route("/farm")
def farm_page():
    return _life_group("agri", "farm")


@app.route("/smartfarm")
def smartfarm_page():
    return _life_group("agri", "smartfarm")


@app.route("/sugar")
def sugar_page():
    return _life_group("life", "sugar")


@app.route("/api/sugar", methods=["POST"])
def api_sugar():
    """★ 12-25 대장 🩸 혈당 — 식전·밤 하루 두 번 기록 + 그래프(PIN)."""
    import life_store
    data = request.get_json(silent=True) or {}
    if not _life_pin_ok(data):
        return jsonify({"ok": False, "msg": "❌ PIN이 틀렸거나 없어요"}), 401
    r = jsonify(life_store.glucose_summary(days=data.get("days", 30)))
    r.headers["Cache-Control"] = "no-store"
    return r


@app.route("/api/sugar/add", methods=["POST"])
def api_sugar_add():
    import life_store
    data = request.get_json(silent=True) or {}
    if not _life_pin_ok(data):
        return jsonify({"ok": False, "msg": "❌ PIN이 틀렸거나 없어요"}), 401
    return jsonify(life_store.add_glucose(data.get("date", ""), data.get("slot", ""), data.get("value"), data.get("memo", "")))


@app.route("/api/sugar/del", methods=["POST"])
def api_sugar_del():
    import life_store
    data = request.get_json(silent=True) or {}
    if not _life_pin_ok(data):
        return jsonify({"ok": False, "msg": "❌ PIN이 틀렸거나 없어요"}), 401
    return jsonify(life_store.delete_glucose(data.get("id")))


@app.route("/api/pin_check", methods=["POST"])
def api_pin_check():
    data = request.get_json(silent=True) or {}
    if not _life_pin_ok(data):
        return jsonify({"ok": False, "msg": "❌ PIN이 틀렸거나 없어요"}), 401
    return jsonify({"ok": True})


@app.route("/api/todo", methods=["POST"])
def api_todo():
    import life_store
    data = request.get_json(silent=True) or {}
    if not _life_pin_ok(data):
        return jsonify({"ok": False, "msg": "❌ PIN이 틀렸거나 없어요"}), 401
    r = jsonify(life_store.list_todos())
    r.headers["Cache-Control"] = "no-store"
    return r


@app.route("/api/todo/add", methods=["POST"])
def api_todo_add():
    import life_store
    data = request.get_json(silent=True) or {}
    if not _life_pin_ok(data):
        return jsonify({"ok": False, "msg": "❌ PIN이 틀렸거나 없어요"}), 401
    return jsonify(life_store.add_todo(
        title=data.get("title", ""), due_date=data.get("due_date", ""),
        due_time=data.get("due_time", ""), category=data.get("category", "기타"),
        note=data.get("note", ""),
    ))


@app.route("/api/todo/toggle", methods=["POST"])
def api_todo_toggle():
    import life_store
    data = request.get_json(silent=True) or {}
    if not _life_pin_ok(data):
        return jsonify({"ok": False, "msg": "❌ PIN이 틀렸거나 없어요"}), 401
    return jsonify(life_store.toggle_todo(data.get("id"), bool(data.get("done", True))))


@app.route("/api/todo/update", methods=["POST"])
def api_todo_update():
    import life_store
    data = request.get_json(silent=True) or {}
    if not _life_pin_ok(data):
        return jsonify({"ok": False, "msg": "❌ PIN이 틀렸거나 없어요"}), 401
    return jsonify(life_store.update_todo(
        data.get("id"), title=data.get("title"), due_date=data.get("due_date"),
        due_time=data.get("due_time"), category=data.get("category"), note=data.get("note"),
    ))


@app.route("/api/todo/delete", methods=["POST"])
def api_todo_delete():
    import life_store
    data = request.get_json(silent=True) or {}
    if not _life_pin_ok(data):
        return jsonify({"ok": False, "msg": "❌ PIN이 틀렸거나 없어요"}), 401
    return jsonify(life_store.delete_todo(data.get("id")))


@app.route("/api/money", methods=["POST"])
def api_money():
    import life_store
    data = request.get_json(silent=True) or {}
    if not _life_pin_ok(data):
        return jsonify({"ok": False, "msg": "❌ PIN이 틀렸거나 없어요"}), 401
    r = jsonify(life_store.money_summary(
        month=data.get("month"), include_deleted=bool(data.get("include_deleted", False))
    ))
    r.headers["Cache-Control"] = "no-store"
    return r


@app.route("/api/money/add", methods=["POST"])
def api_money_add():
    import life_store
    data = request.get_json(silent=True) or {}
    if not _life_pin_ok(data):
        return jsonify({"ok": False, "msg": "❌ PIN이 틀렸거나 없어요"}), 401
    return jsonify(life_store.add_ledger(
        date=data.get("date", ""), kind=data.get("kind", "출금"), amount=data.get("amount"),
        account=data.get("account", ""), category=data.get("category", "기타"), memo=data.get("memo", ""),
        to_account=data.get("to_account", ""),
    ))


@app.route("/api/money/update", methods=["POST"])
def api_money_update():
    import life_store
    data = request.get_json(silent=True) or {}
    if not _life_pin_ok(data):
        return jsonify({"ok": False, "msg": "❌ PIN이 틀렸거나 없어요"}), 401
    return jsonify(life_store.update_ledger(
        data.get("id"), date=data.get("date"), kind=data.get("kind"), amount=data.get("amount"),
        account=data.get("account"), category=data.get("category"), memo=data.get("memo"),
        to_account=data.get("to_account"),
    ))


@app.route("/api/money/delete", methods=["POST"])
def api_money_delete():
    import life_store
    data = request.get_json(silent=True) or {}
    if not _life_pin_ok(data):
        return jsonify({"ok": False, "msg": "❌ PIN이 틀렸거나 없어요"}), 401
    return jsonify(life_store.soft_delete_ledger(data.get("id"), restore=bool(data.get("restore", False))))


@app.route("/api/money/fixed/<act>", methods=["POST"])
def api_money_fixed(act):
    """★ 12-27 고정 지출: add · update · del · pay (PIN)."""
    import life_store
    data = request.get_json(silent=True) or {}
    if not _life_pin_ok(data):
        return jsonify({"ok": False, "msg": "❌ PIN이 틀렸거나 없어요"}), 401
    f = {k: data.get(k) for k in ("name", "amount", "account", "day", "category", "kind", "to_account", "memo", "variable")}
    if act == "add":
        return jsonify(life_store.add_fixed(**{k: v for k, v in f.items() if v is not None}))
    if act == "update":
        kw = {k: v for k, v in f.items() if k in data}
        return jsonify(life_store.update_fixed(data.get("id"), **kw))
    if act == "del":
        return jsonify(life_store.delete_fixed(data.get("id")))
    if act in ("skip", "unskip"):
        return jsonify(life_store.skip_fixed(data.get("id"), month=data.get("month"), undo=(act == "unskip")))
    if act == "pay":
        return jsonify(life_store.pay_fixed(data.get("id"), amount=data.get("amount"), date=data.get("date", ""),
                                            account=data.get("account", "")))
    return jsonify({"ok": False, "msg": "알 수 없는 동작"}), 400


@app.route("/api/money/goal/add", methods=["POST"])
def api_money_goal_add():
    import life_store
    data = request.get_json(silent=True) or {}
    if not _life_pin_ok(data):
        return jsonify({"ok": False, "msg": "❌ PIN이 틀렸거나 없어요"}), 401
    return jsonify(life_store.add_goal(
        name=data.get("name", ""), target_amount=data.get("target_amount"),
        match_category=data.get("match_category", ""), memo=data.get("memo", ""),
    ))


@app.route("/api/money/goal/delete", methods=["POST"])
def api_money_goal_delete():
    import life_store
    data = request.get_json(silent=True) or {}
    if not _life_pin_ok(data):
        return jsonify({"ok": False, "msg": "❌ PIN이 틀렸거나 없어요"}), 401
    return jsonify(life_store.delete_goal(data.get("id")))


@app.route("/api/farm/overview", methods=["POST"])
def api_farm_overview():
    import life_store
    data = request.get_json(silent=True) or {}
    if not _life_pin_ok(data):
        return jsonify({"ok": False, "msg": "❌ PIN이 틀렸거나 없어요"}), 401
    r = jsonify(life_store.farm_overview(
        year=data.get("year"), crop=data.get("crop", ""),
        plot_id=data.get("plot_id"), tag=data.get("tag", ""),
    ))
    r.headers["Cache-Control"] = "no-store"
    return r


@app.route("/api/farm/plot/add", methods=["POST"])
def api_farm_plot_add():
    import life_store
    data = request.get_json(silent=True) or {}
    if not _life_pin_ok(data):
        return jsonify({"ok": False, "msg": "❌ PIN이 틀렸거나 없어요"}), 401
    return jsonify(life_store.add_plot(
        name=data.get("name", ""), area_py=data.get("area_py", 0),
        crop=data.get("crop", ""), year=data.get("year"), note=data.get("note", ""),
    ))


@app.route("/api/farm/log/add", methods=["POST"])
def api_farm_log_add():
    import life_store
    data = request.get_json(silent=True) or {}
    if not _life_pin_ok(data):
        return jsonify({"ok": False, "msg": "❌ PIN이 틀렸거나 없어요"}), 401
    return jsonify(life_store.add_farm_log(
        date=data.get("date", ""), work=data.get("work", ""), plot_id=data.get("plot_id"),
        crop=data.get("crop", ""), stage=data.get("stage", ""), material=data.get("material", ""),
        qty=data.get("qty"), unit=data.get("unit", ""), cost=data.get("cost", 0),
        weather=data.get("weather", ""), note=data.get("note", ""),
        link_money=bool(data.get("link_money", False)), money_account=data.get("money_account", "현대카드"),
        link_todo=bool(data.get("link_todo", False)),
    ))


@app.route("/api/farm/log/delete", methods=["POST"])
def api_farm_log_delete():
    import life_store
    data = request.get_json(silent=True) or {}
    if not _life_pin_ok(data):
        return jsonify({"ok": False, "msg": "❌ PIN이 틀렸거나 없어요"}), 401
    return jsonify(life_store.delete_farm_log(data.get("id")))


@app.route("/api/farm/sale/add", methods=["POST"])
def api_farm_sale_add():
    import life_store
    data = request.get_json(silent=True) or {}
    if not _life_pin_ok(data):
        return jsonify({"ok": False, "msg": "❌ PIN이 틀렸거나 없어요"}), 401
    return jsonify(life_store.add_farm_sale(
        date=data.get("date", ""), crop=data.get("crop", ""), amount=data.get("amount"),
        qty=data.get("qty"), unit=data.get("unit", "kg"), plot_id=data.get("plot_id"),
        buyer=data.get("buyer", ""), note=data.get("note", ""),
        link_money=bool(data.get("link_money", False)), money_account=data.get("money_account", "현금"),
    ))


@app.route("/api/farm/photo/upload", methods=["POST"])
def api_farm_photo_upload():
    import life_store
    if not _life_pin_ok({"pin": request.form.get("pin", "")}):
        return jsonify({"ok": False, "msg": "❌ PIN이 틀렸거나 없어요"}), 401
    f = request.files.get("file")
    if not f:
        return jsonify({"ok": False, "msg": "파일이 없어요."}), 400
    raw = f.read(life_store.MAX_PHOTO_BYTES + 1)
    return jsonify(life_store.save_farm_photo(
        raw, date=request.form.get("date", ""), log_id=request.form.get("log_id"),
        plot_id=request.form.get("plot_id"), tag=request.form.get("tag", "생육 상태"),
        caption=request.form.get("caption", ""),
    ))


@app.route("/api/farm/photo/<int:photo_id>", methods=["POST"])
def api_farm_photo_get(photo_id):
    import life_store
    from flask import send_file
    data = request.get_json(silent=True) or {}
    if not _life_pin_ok(data):
        return jsonify({"ok": False, "msg": "❌ PIN이 틀렸거나 없어요"}), 401
    found = life_store.get_farm_photo_file(photo_id, thumb=bool(data.get("thumb", False)))
    if not found:
        return jsonify({"ok": False, "msg": "사진을 찾지 못했어요."}), 404
    r = send_file(found[0], mimetype=found[1])
    r.headers["Cache-Control"] = "no-store"
    return r


@app.route("/api/meeting", methods=["POST"])
def api_meeting():
    """★ 12-17 누리: 읽기도 PIN(회의에 보유 종목 이야기가 들어갈 수 있음)."""
    import meeting_room
    data = request.get_json(silent=True) or {}
    if not _pin_ok(data):
        return jsonify({"ok": False, "pin": False, "msg": "❌ PIN을 넣어 주세요"})
    try:
        limit = int(data.get("limit", 30))
    except (TypeError, ValueError):
        limit = 30
    r = jsonify(meeting_room.read_room(limit=limit))
    r.headers["Cache-Control"] = "no-store"
    return r


@app.route("/api/meeting/post", methods=["POST"])
def api_meeting_post():
    import meeting_room
    data = request.get_json(silent=True) or {}
    if not _pin_ok(data):
        return jsonify({"ok": False, "msg": "❌ PIN이 틀렸거나 없어요"})
    return jsonify(meeting_room.append_message(
        who=str(data.get("who") or "대장"),
        body=str(data.get("body") or ""),
        to=str(data.get("to") or ""),
    ))


@app.route("/api/meeting/clear", methods=["POST"])
def api_meeting_clear():
    """★ 12-18 대장: 주제 마무리 시 archive/에 백업 후 회의실 비우기 (PIN 필수)."""
    import meeting_room
    data = request.get_json(silent=True) or {}
    if not _pin_ok(data):
        return jsonify({"ok": False, "msg": "❌ PIN이 틀렸거나 없어요"})
    return jsonify(meeting_room.clear_room())


@app.route("/api/tasks", methods=["POST"])
def api_tasks():
    """★ 12-21 홈 우측 '진행 중인 작업' 조회 (00_협업판.md 연동 · PIN 필수)."""
    import work_board
    data = request.get_json(silent=True) or {}
    if not _pin_ok(data):
        return jsonify({"ok": False, "pin": False, "msg": "❌ PIN을 넣어 주세요"})
    r = jsonify(work_board.list_tasks())
    r.headers["Cache-Control"] = "no-store"
    return r


@app.route("/api/tasks/toggle", methods=["POST"])
def api_tasks_toggle():
    """★ 12-21 진행 중인 작업 완료/되돌리기 (PIN 필수)."""
    import work_board
    data = request.get_json(silent=True) or {}
    if not _pin_ok(data):
        return jsonify({"ok": False, "pin": False, "msg": "❌ PIN이 틀렸거나 없어요"})
    return jsonify(work_board.set_task_status(
        task_id=str(data.get("id") or ""),
        done=bool(data.get("done", True)),
    ))


@app.route("/api/tasks/add", methods=["POST"])
def api_tasks_add():
    """★ 12-21 진행 중인 작업 추가 (PIN 필수)."""
    import work_board
    data = request.get_json(silent=True) or {}
    if not _pin_ok(data):
        return jsonify({"ok": False, "pin": False, "msg": "❌ PIN이 틀렸거나 없어요"})
    return jsonify(work_board.add_task(
        title=str(data.get("title") or ""),
        owner=str(data.get("owner") or "대장"),
        note=str(data.get("note") or ""),
    ))


@app.route("/api/holdings_review", methods=["POST"])
@app.route("/api/holdings_review/<act>", methods=["POST"])
def api_holdings_review(act=None):
    """PIN 필수 — 목록(+지금 시세) · done(정리, 메모) · undo(되돌리기)."""
    import holdings_review
    data = request.get_json(silent=True) or {}
    if not _pin_ok(data):
        return jsonify({"ok": False, "msg": "❌ PIN이 틀렸거나 없어요"})
    try:
        if act == "done":
            return jsonify({"ok": holdings_review.done(str(data.get("code") or ""), str(data.get("note") or ""))})
        if act == "undo":
            return jsonify({"ok": holdings_review.undo(str(data.get("code") or ""))})
        if act:
            return jsonify({"ok": False, "msg": "없는 동작"})
        its = holdings_review.items()
        done = [d for d in holdings_review.items(include_done=True) if d.get("done_at")]
        done.sort(key=lambda d: d["done_at"], reverse=True)
        live_at = ""
        try:                                              # 지금 시세(프리·애프터는 NXT, 없으면 KRX)
            from kis_api import KisAPI
            mk, _label = anchor_session(datetime.datetime.now().strftime("%H%M"))
            q = multi_price(KisAPI.for_quotes(), [i["code"] for i in its], mk)
            for i in its:
                p = (q.get(i["code"]) or {}).get("price")
                if p:
                    i["live"] = p
            live_at = datetime.datetime.now().strftime("%H:%M") if any(i.get("live") for i in its) else ""
        except Exception:
            pass
        return jsonify({"ok": True, "items": its, "done": done, "live_at": live_at})
    except Exception as e:
        return jsonify({"ok": False, "msg": str(e)[:200]})


@app.route("/api/paste/<kind>/<step>", methods=["POST"])
def api_paste(kind, step):
    """특징주(features)·마감 리포트(close) — preview는 자르기만, save는 PIN 맞을 때만 저장."""
    import paste_ingest
    data = request.get_json(silent=True) or {}
    text = str(data.get("text") or "")[:400000]
    try:
        if kind == "features" and step == "fromhtml":     # ★ 12-16 한투 HTS HTML 파일 → 글(저장 아님, PIN 없음)
            out = []                                          # 파일마다 자기 날짜(파일 이름) — 여러 날짜 한꺼번에 올려도 날짜별로 저장
            for f in (data.get("files") or [])[:60]:
                name = str(f.get("name") or "")
                t = paste_ingest.html_to_text(str(f.get("html") or "")[:3000000])
                if t:
                    out.append({"name": name, "date": paste_ingest.date_from_filename(name) or "", "text": t})
            dates = sorted({f["date"] for f in out if f["date"]})
            return jsonify({"files": out, "text": "\n\n".join(f["text"] for f in out),
                            "date": dates[0] if dates else "", "dates": dates})
        if step == "save" and not _pin_ok(data):
            return jsonify({"ok": False, "msg": "❌ PIN이 틀렸거나 없어요"})
        if kind == "features":
            date = str(data.get("date") or datetime.date.today().isoformat())
            rows = paste_ingest.parse_features(text)
            if step == "preview":
                have = set()
                try:
                    c = sqlite3.connect(f"file:{paste_ingest.LEDGER_DB}?mode=ro", uri=True, timeout=5)
                    have = {r[0] for r in c.execute("SELECT code FROM manual_feature WHERE date=?", (date,))}
                    c.close()
                except Exception:
                    pass
                out = [{**r, "dup": r["code"] in have} for r in rows]
                th = paste_ingest.parse_theme_trend(text)      # ★ 12-21 테마동향(왜 올랐나·떨어졌나)도 같이 알아봄
                sc = paste_ingest.parse_schedule(text, date)   # ★ 12-23 이슈&테마 스케줄(→ 📅 달력)도
                return jsonify({"rows": out, "dup": sum(1 for r in out if r["dup"]),
                                "schedule": [{"date": x["date"], "n": len(x["items"]),
                                              "items": [f"[{i['kind']}] {i['title']}" for i in x["items"]]} for x in sc],
                                "themes": [{"session": t["session"], "strong": len(t["strong"]), "weak": len(t["weak"]),
                                            "issues": [f"{'🔺' if i['direction'] == '상승' else '🔻'} {i['theme']} — {i['head']}" for i in t["issues"]]}
                                           for t in th]})
            via = "한투" if data.get("via") == "한투" else "키움"
            res = paste_ingest.save_features(rows, date, via=via) if rows else {"saved": 0, "skipped": 0, "names": []}
            th = paste_ingest.parse_theme_trend(text)
            if th:
                res.update(paste_ingest.save_theme_trend(th, date, via=via))
            sc = paste_ingest.parse_schedule(text, date)
            if sc:
                res.update(paste_ingest.save_schedule(sc))
            return jsonify({"ok": True, **res})
        if kind == "close":
            guessed = paste_ingest.guess_close_date(text)
            try:
                day = datetime.date.fromisoformat(str(data.get("date") or ""))
            except ValueError:
                day = None
            if step == "preview":
                d = guessed or day or paste_ingest.default_close_date(text)
                how = "본문 날짜" if guessed else ("직접 고른 날짜" if day else "어젯밤 미국 장(주말 건너뜀)")
                return jsonify({"date": d.isoformat(), "how": how, "guessed": bool(guessed), "chars": len(text.strip()),
                                "exists": [os.path.basename(p) for p in paste_ingest.close_exists(d)]})
            day = day or guessed or paste_ingest.default_close_date(text)
            return jsonify(paste_ingest.save_close(text, day, overwrite=bool(data.get("overwrite"))))
        return jsonify({"error": "없는 칸"})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)[:200]})


@app.route("/api/feed")
def api_feed():
    import discord_feed
    return jsonify(discord_feed.build())


@app.route("/api/performance")
def api_performance():
    """30일 성과"""
    return jsonify(get_performance(days=30))


# ============================================================
# 실행
# ============================================================
if __name__ == "__main__":
    print("🌐 영암9 대시보드 시작")
    try:                                   # ★ 12-09 손님(큰형님) 화면 :5100 — 후보만, 대장 보유 뺌, IP 허용 목록(interface/guest_dashboard.py)
        import guest_dashboard
        guest_dashboard.start(handlers={"anchor": api_anchor_live, "lowpbr": api_lowpbr_live, "mk": api_mk_cards,
                                        "picks": api_picks_live, "extra": api_picks_extra})   # ★ 12-15 💎·📒        # ★ 12-13 손님 화면도 세 카드 지금 등락
    except Exception as _e:
        print(f"⚠️ 손님 화면 못 띄움: {_e}")
    print(f"   접속: http://0.0.0.0:5000")
    print(f"   모바일: http://서버IP:5000")
    app.run(host="0.0.0.0", port=5000, debug=False)
