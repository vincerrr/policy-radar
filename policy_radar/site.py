# -*- coding: utf-8 -*-
"""把归档渲染成一个自包含的静态网页（数据内联，file:// 可开）。

用法：
    python -m policy_radar.site            # 生成 site/index.html
    python -m policy_radar.site --days 30
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

from . import config, store
from .interpret import BRIEF_VERSION

sys.stdout.reconfigure(encoding="utf-8")

OUT = config.ROOT / "site" / "index.html"

HTML = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<title>政策雷达 · Policy Radar</title>
<style>
:root{
  --bg:#F8FAFC;
  --surface:#FFFFFF;
  --surface-subtle:#F1F5F9;
  --surface-hover:#F8FAFC;
  --ink:#0F172A;
  --text:#0F172A;
  --text-body:#334155;
  --muted:#475569;
  --muted-soft:#64748B;
  --border:#E2E8F0;
  --border-strong:#CBD5E1;
  --link:#1E3A8A;
  --link-hover:#1D4ED8;
  --ring:#1E3A8A;

  --hero-bg:#0F172A;
  --hero-fg:#F8FAFC;
  --hero-muted:#CBD5E1;
  --hero-accent:#D97706;

  --s-bg:#FEF2F2;
  --s-fg:#B91C1C;
  --s-border:#FECACA;
  --s-rail:#DC2626;

  --a-bg:#FFFBEB;
  --a-fg:#92400E;
  --a-border:#FDE68A;
  --a-rail:#D97706;

  --b-bg:#F1F5F9;
  --b-fg:#475569;
  --b-border:#E2E8F0;

  --mark-bg:#FEF08A;
  --mark-fg:#0F172A;

  --shadow-sm:0 1px 2px rgba(15,23,42,.05);
  --shadow-md:0 6px 20px rgba(15,23,42,.07);
  --radius-sm:8px;
  --radius-md:12px;
  --radius-lg:16px;
  --font-sans:"PingFang SC","Hiragino Sans GB","Microsoft YaHei UI","Segoe UI",system-ui,-apple-system,sans-serif;
  --font-serif:"Songti SC","STSong","Noto Serif CJK SC",Georgia,serif;
  --font-mono:ui-monospace,"Cascadia Code","SFMono-Regular",Consolas,monospace;
}

[data-theme="dark"]{
  --bg:#020617;
  --surface:#0F172A;
  --surface-subtle:#1E293B;
  --surface-hover:#162033;
  --ink:#F8FAFC;
  --text:#F8FAFC;
  --text-body:#CBD5E1;
  --muted:#94A3B8;
  --muted-soft:#94A3B8;
  --border:#1E293B;
  --border-strong:#334155;
  --link:#93C5FD;
  --link-hover:#BFDBFE;
  --ring:#60A5FA;

  --hero-bg:#111C35;
  --hero-fg:#F8FAFC;
  --hero-muted:#CBD5E1;
  --hero-accent:#F59E0B;

  --s-bg:rgba(220,38,38,.16);
  --s-fg:#FCA5A5;
  --s-border:rgba(248,113,113,.3);
  --s-rail:#EF4444;

  --a-bg:rgba(217,119,6,.16);
  --a-fg:#FCD34D;
  --a-border:rgba(251,191,36,.3);
  --a-rail:#F59E0B;

  --b-bg:#1E293B;
  --b-fg:#CBD5E1;
  --b-border:#334155;

  --mark-bg:rgba(250,204,21,.28);
  --mark-fg:#FEF9C3;

  --shadow-sm:0 1px 2px rgba(0,0,0,.35);
  --shadow-md:0 8px 24px rgba(0,0,0,.45);
}

*{box-sizing:border-box}
html{scroll-behavior:smooth;scroll-padding-top:96px}
body{
  margin:0;
  background:var(--bg);
  color:var(--text);
  font:15.5px/1.75 var(--font-sans);
  overflow-x:clip;
  -webkit-font-smoothing:antialiased;
  text-rendering:optimizeLegibility;
}
button,input,select{font-family:inherit}
.sr-only{
  position:absolute;width:1px;height:1px;padding:0;margin:-1px;
  overflow:hidden;clip:rect(0,0,0,0);white-space:nowrap;border:0;
}
:focus-visible{
  outline:2px solid var(--ring);
  outline-offset:2px;
}

/* Layout shell */
.shell{
  max-width:1140px;
  margin:0 auto;
  padding:24px 20px 80px;
  display:grid;
  grid-template-columns:248px minmax(0,780px);
  gap:28px;
  align-items:start;
}
.toc{
  position:sticky;
  top:20px;
  padding-top:4px;
  max-height:calc(100vh - 36px);
  overflow-y:auto;
}
.toc-section{margin-top:16px}
.toc-title{
  font-size:11px;
  font-weight:700;
  letter-spacing:.08em;
  text-transform:uppercase;
  color:var(--muted-soft);
  margin:0 0 10px 10px;
}
.toc-list{
  list-style:none;
  margin:0;
  padding:0;
  display:flex;
  flex-direction:column;
  gap:2px;
}
.toc-link{
  display:flex;
  align-items:center;
  justify-content:space-between;
  gap:8px;
  padding:7px 10px;
  border-radius:var(--radius-sm);
  color:var(--muted);
  text-decoration:none;
  font-size:13px;
  font-variant-numeric:tabular-nums;
  border-left:2px solid transparent;
  transition:background .15s,color .15s,border-color .15s;
}
.toc-link:hover{
  background:var(--surface-subtle);
  color:var(--text);
}
.toc-link.active{
  background:var(--surface);
  color:var(--text);
  font-weight:600;
  border-left-color:var(--link);
  box-shadow:var(--shadow-sm);
}
.toc-count{
  font-family:var(--font-mono);
  font-size:11.5px;
  color:var(--muted-soft);
}
.toc-dot{
  width:6px;height:6px;border-radius:50%;
  background:var(--s-rail);
  display:inline-block;
  margin-right:4px;
  vertical-align:1px;
}

.main-col{min-width:0}

/* Masthead */
.masthead{
  display:flex;
  align-items:flex-start;
  justify-content:space-between;
  gap:16px;
  padding-bottom:18px;
  border-bottom:1px solid var(--border);
}
.brand{display:flex;align-items:center;gap:12px}
.brand-mark{
  width:40px;height:40px;
  border-radius:10px;
  background:var(--hero-bg);
  color:var(--hero-fg);
  display:inline-flex;
  align-items:center;
  justify-content:center;
  flex-shrink:0;
  border:1px solid var(--border);
}
.brand h1{
  font-size:22px;
  font-weight:750;
  margin:0;
  line-height:1.25;
  letter-spacing:-.015em;
  display:flex;
  align-items:baseline;
  gap:8px;
  flex-wrap:wrap;
}
.brand-en{
  font-family:var(--font-mono);
  font-size:11px;
  font-weight:600;
  letter-spacing:.1em;
  color:var(--muted-soft);
  text-transform:uppercase;
}
.sub{
  color:var(--muted);
  font-size:13px;
  margin-top:4px;
  font-variant-numeric:tabular-nums;
}
.theme-btn{
  display:inline-flex;
  align-items:center;
  gap:6px;
  height:38px;
  padding:0 12px;
  border-radius:var(--radius-sm);
  border:1px solid var(--border);
  background:var(--surface);
  color:var(--text);
  font-size:13px;
  font-weight:500;
  cursor:pointer;
  flex-shrink:0;
  transition:background .15s,border-color .15s;
}
.theme-btn:hover{
  background:var(--surface-subtle);
  border-color:var(--border-strong);
}

/* View switcher */
.view-bar{
  display:flex;
  align-items:center;
  justify-content:space-between;
  gap:10px;
  margin-top:16px;
  flex-wrap:wrap;
}
.view-tabs{
  display:flex;
  align-items:center;
  gap:8px;
}
.cal-toggle-btn{
  display:none;
  align-items:center;
  gap:6px;
  height:38px;
  padding:0 13px;
  border-radius:var(--radius-sm);
  border:1px solid var(--border);
  background:var(--surface);
  color:var(--text);
  font-size:13px;
  font-weight:600;
  cursor:pointer;
  margin-left:auto;
  transition:background .15s,border-color .15s,color .15s;
}
.cal-toggle-btn:hover{
  background:var(--surface-subtle);
  border-color:var(--border-strong);
}
.cal-toggle-btn.on{
  border-color:var(--link);
  color:var(--link);
  background:var(--surface);
  box-shadow:0 0 0 1px var(--link);
}
.cal-toggle-btn[hidden],#calSidebar[hidden],.toc-section[hidden]{display:none!important}
.cal-drawer{
  margin-top:12px;
  max-width:340px;
}
.cal-drawer[hidden]{display:none}

/* Calendar card */
.cal-card{
  background:var(--surface);
  border:1px solid var(--border);
  border-radius:var(--radius-md);
  padding:12px;
  box-shadow:var(--shadow-sm);
}
.cal-head{
  display:flex;
  align-items:center;
  justify-content:space-between;
  gap:6px;
  margin-bottom:10px;
}
.cal-head-left{
  display:flex;
  align-items:center;
  gap:4px;
}
.cal-month{
  font-size:13.5px;
  font-weight:700;
  color:var(--text);
  font-variant-numeric:tabular-nums;
  white-space:nowrap;
}
.cal-nav-group{
  display:flex;
  align-items:center;
  gap:4px;
}
.cal-nav{
  width:26px;
  height:26px;
  border-radius:6px;
  border:1px solid var(--border);
  background:var(--surface);
  color:var(--text);
  display:inline-flex;
  align-items:center;
  justify-content:center;
  cursor:pointer;
  padding:0;
  transition:background .15s,border-color .15s,opacity .15s;
}
.cal-nav:hover:not(:disabled){
  background:var(--surface-subtle);
  border-color:var(--border-strong);
}
.cal-nav:disabled{
  opacity:.32;
  cursor:default;
}
.cal-latest{
  border:0;
  background:var(--surface-subtle);
  color:var(--link);
  font-size:11px;
  font-weight:650;
  padding:2px 6px;
  border-radius:5px;
  cursor:pointer;
  transition:background .15s;
}
.cal-latest:hover{background:var(--border)}
.cal-weekdays{
  display:grid;
  grid-template-columns:repeat(7,1fr);
  gap:2px;
  margin-bottom:4px;
  text-align:center;
  font-size:11px;
  font-weight:600;
  color:var(--muted-soft);
}
.cal-grid{
  display:grid;
  grid-template-columns:repeat(7,1fr);
  gap:2px;
}
.cal-day{
  height:31px;
  border-radius:7px;
  border:1px solid transparent;
  background:transparent;
  color:var(--muted-soft);
  font-size:12px;
  font-family:var(--font-mono);
  font-variant-numeric:tabular-nums;
  display:flex;
  flex-direction:column;
  align-items:center;
  justify-content:center;
  gap:2px;
  padding:0;
  line-height:1;
}
.cal-day.cal-pad{pointer-events:none}
.cal-day.no-data{
  opacity:.36;
  cursor:default;
}
.cal-day.has-data{
  color:var(--text);
  font-weight:600;
  cursor:pointer;
  transition:background .12s,border-color .12s,color .12s;
}
.cal-day.has-data:hover{
  background:var(--surface-subtle);
  border-color:var(--border-strong);
}
.cal-day.is-today{
  border-color:var(--link);
}
.cal-day.is-selected{
  background:var(--hero-bg);
  color:var(--hero-fg);
  border-color:var(--hero-bg);
  font-weight:700;
}
[data-theme="dark"] .cal-day.is-selected{
  background:var(--link);
  color:#020617;
  border-color:var(--link);
}
.cal-dot{
  width:4px;
  height:4px;
  border-radius:50%;
  flex-shrink:0;
}
.cal-dot-s{background:var(--s-rail)}
.cal-dot-a{background:var(--a-rail)}
.cal-dot-b{background:var(--muted-soft)}
.cal-dot-news{background:var(--link)}
.cal-day.is-selected .cal-dot{background:#FFFFFF}
[data-theme="dark"] .cal-day.is-selected .cal-dot{background:#020617}
.cal-foot{
  display:flex;
  align-items:center;
  justify-content:space-between;
  gap:6px;
  margin-top:10px;
  padding-top:9px;
  border-top:1px solid var(--border);
  font-size:11px;
  color:var(--muted-soft);
}
.cal-legend{
  display:flex;
  align-items:center;
  gap:8px;
}
.cal-leg-item{
  display:inline-flex;
  align-items:center;
  gap:3px;
}
.cal-all-btn{
  border:0;
  background:transparent;
  color:var(--muted);
  font-size:11.5px;
  font-weight:600;
  padding:2px 6px;
  border-radius:5px;
  cursor:pointer;
  transition:background .12s,color .12s;
  white-space:nowrap;
}
.cal-all-btn:hover{
  background:var(--surface-subtle);
  color:var(--text);
}
.cal-all-btn.active{
  color:var(--link);
  background:var(--surface-subtle);
}
.result-actions{
  display:inline-flex;
  align-items:center;
  gap:4px;
}
.view-tab{
  display:inline-flex;
  align-items:center;
  gap:8px;
  height:38px;
  padding:0 15px;
  border-radius:var(--radius-sm);
  border:1px solid var(--border);
  background:var(--surface);
  color:var(--muted);
  font-size:13.5px;
  font-weight:650;
  line-height:1;
  cursor:pointer;
  transition:background .15s,color .15s,border-color .15s,box-shadow .15s;
}
.view-tab:hover{
  color:var(--text);
  border-color:var(--border-strong);
  background:var(--surface-subtle);
}
.view-tab.on{
  background:var(--hero-bg);
  color:var(--hero-fg);
  border-color:var(--hero-bg);
  box-shadow:var(--shadow-sm);
}
.view-tab .n{
  font-family:inherit;
  font-size:11.5px;
  font-variant-numeric:tabular-nums;
  display:inline-flex;
  align-items:center;
  justify-content:center;
  height:20px;
  padding:0 7px;
  line-height:1;
  border-radius:999px;
  background:rgba(148,163,184,.18);
  color:inherit;
}

/* KPI summary strip */
.stats{
  display:grid;
  grid-template-columns:repeat(4,minmax(0,1fr));
  gap:10px;
  margin:16px 0 18px;
}
.stat-card{
  text-align:left;
  background:var(--surface);
  border:1px solid var(--border);
  border-radius:var(--radius-md);
  padding:12px 14px;
  cursor:pointer;
  color:var(--text);
  box-shadow:var(--shadow-sm);
  transition:border-color .15s,background .15s,box-shadow .15s;
}
.stat-card:hover{
  border-color:var(--border-strong);
  background:var(--surface-hover);
}
.stat-card.on{
  border-color:var(--link);
  box-shadow:0 0 0 1px var(--link);
}
.stat-k{
  display:flex;
  align-items:center;
  gap:6px;
  font-size:12px;
  font-weight:600;
  color:var(--muted);
}
.stat-dot{width:7px;height:7px;border-radius:50%;flex-shrink:0}
.dot-all{background:var(--link)}
.dot-s{background:var(--s-rail)}
.dot-a{background:var(--a-rail)}
.dot-b{background:var(--muted-soft)}
.dot-growth{background:#10B981}
.dot-price{background:#3B82F6}
.dot-money{background:#8B5CF6}

/* Macro indicators */
.macro-cal-box{
  background:var(--surface);
  border:1px solid var(--border);
  border-radius:var(--radius-md);
  padding:14px 16px;
  margin:10px 0 22px;
  box-shadow:var(--shadow-sm);
}
.macro-cal-box > summary{
  list-style:none;
  cursor:pointer;
  display:flex;
  align-items:center;
  justify-content:space-between;
  gap:10px;
  font-size:14px;
  font-weight:700;
  color:var(--text);
}
.macro-cal-box > summary::-webkit-details-marker{display:none}
.macro-cal-box[open] > summary .caret{transform:rotate(90deg)}
.macro-cal-title{
  display:inline-flex;
  align-items:center;
  gap:7px;
}
.macro-cal-daily{
  margin:12px 0 14px;
  padding:9px 12px;
  border-radius:var(--radius-sm);
  background:var(--surface-subtle);
  border:1px solid var(--border);
  font-size:12.5px;
  color:var(--muted);
  display:flex;
  flex-wrap:wrap;
  align-items:center;
  gap:8px;
}
.macro-daily-pill{
  display:inline-flex;
  align-items:center;
  gap:5px;
  padding:2px 9px;
  border-radius:999px;
  background:var(--surface);
  border:1px solid var(--border);
  color:var(--text);
  font-size:12px;
  font-weight:600;
}
.macro-daily-dot{
  width:6px;height:6px;border-radius:50%;flex-shrink:0;
}
.macro-cal-months{
  display:grid;
  grid-template-columns:repeat(2,minmax(0,1fr));
  gap:18px;
}
.macro-cal-mtitle{
  font-size:13px;
  font-weight:700;
  color:var(--text);
  margin:0 0 8px;
}
.macro-cal-wd{
  display:grid;
  grid-template-columns:repeat(7,1fr);
  gap:3px;
  text-align:center;
  font-size:11px;
  color:var(--muted-soft);
  margin-bottom:4px;
}
.macro-cal-grid{
  display:grid;
  grid-template-columns:repeat(7,1fr);
  gap:3px;
}
.macro-cal-cell{
  min-height:54px;
  border-radius:6px;
  border:1px solid var(--border);
  background:var(--surface-subtle);
  padding:4px;
  display:flex;
  flex-direction:column;
  gap:2px;
  min-width:0;
}
.macro-cal-cell.pad{
  border-color:transparent;
  background:transparent;
}
.macro-cal-cell.has-ev{
  background:var(--a-bg);
  border-color:var(--a-border);
}
.macro-cal-cell.is-today{
  box-shadow:0 0 0 1.5px var(--link) inset;
}
.macro-cal-num{
  font-family:var(--font-mono);
  font-size:10.5px;
  font-weight:600;
  color:var(--muted);
  line-height:1.1;
}
.macro-cal-cell.is-today .macro-cal-num{color:var(--link);font-weight:700}
.macro-cal-cell.is-wknd .macro-cal-num{color:var(--muted-soft)}
.macro-cal-tag{
  display:block;
  font-size:9.5px;
  line-height:1.35;
  padding:1px 3px;
  border-radius:3px;
  color:#FFFFFF;
  white-space:nowrap;
  overflow:hidden;
  text-overflow:ellipsis;
  text-decoration:none;
  font-weight:600;
}
.macro-cal-tag:hover{opacity:.88}
.macro-cal-more{
  font-size:9.5px;
  color:var(--muted);
  padding-left:2px;
}
.macro-cal-note{
  margin:12px 0 0;
  font-size:11.5px;
  color:var(--muted-soft);
}

.macro-group{margin:24px 0 0}
.macro-group:first-child{margin-top:8px}
.macro-group-h{
  display:flex;
  align-items:center;
  gap:10px;
  margin:0 0 12px;
}
.macro-group-bar{
  width:4px;
  height:16px;
  border-radius:2px;
  flex-shrink:0;
}
.macro-group-title{
  font-size:14.5px;
  font-weight:700;
  color:var(--text);
  white-space:nowrap;
}
.macro-card{
  padding:18px 20px;
  margin:12px 0;
  scroll-margin-top:84px;
}
.macro-card-top{
  display:flex;
  align-items:flex-start;
  justify-content:space-between;
  gap:14px;
  flex-wrap:wrap;
  margin-bottom:12px;
}
.macro-head-left{min-width:0;flex:1}
.macro-title-row{
  display:flex;
  align-items:center;
  gap:8px;
  flex-wrap:wrap;
}
.macro-title-row h3{
  font-size:16.5px;
  font-weight:700;
  margin:0;
}
.macro-cat-pill{
  font-size:11px;
  font-weight:700;
  padding:2px 7px;
  border-radius:5px;
  white-space:nowrap;
}
.macro-period{
  display:flex;
  flex-wrap:wrap;
  align-items:center;
  gap:4px 8px;
  font-size:12.5px;
  color:var(--muted-soft);
  margin-top:6px;
  font-variant-numeric:tabular-nums;
}
.macro-period-sep{
  color:var(--border-strong);
}
.macro-upd{
  white-space:nowrap;
}
.macro-fresh-pill{
  background:#ECFDF5;
  color:#047857;
  border:1px solid #A7F3D0;
  font-size:11px;
  font-weight:650;
  padding:1px 6px;
  border-radius:999px;
  line-height:1.4;
  white-space:nowrap;
}
[data-theme="dark"] .macro-fresh-pill{
  background:rgba(16,185,129,.16);
  color:#6EE7B7;
  border-color:rgba(16,185,129,.35);
}
.macro-val-box{
  text-align:right;
  flex-shrink:0;
}
.macro-val{
  font-family:var(--font-mono);
  font-size:26px;
  font-weight:750;
  line-height:1.15;
  color:var(--text);
  font-variant-numeric:tabular-nums;
}
.macro-unit{
  font-family:var(--font-sans);
  font-size:13px;
  font-weight:600;
  color:var(--muted);
  margin-left:4px;
}
.macro-vtype{
  font-size:11.5px;
  color:var(--muted-soft);
  margin-top:2px;
}
.macro-sec{
  font-size:12.5px;
  color:var(--text-body);
  margin-top:3px;
  font-variant-numeric:tabular-nums;
}
.macro-delta{
  font-size:12.5px;
  font-weight:650;
  margin-top:3px;
  font-variant-numeric:tabular-nums;
}
.macro-delta.up{color:#DC2626}
.macro-delta.down{color:#059669}
.macro-delta.flat{color:var(--muted-soft)}
[data-theme="dark"] .macro-delta.up{color:#FCA5A5}
[data-theme="dark"] .macro-delta.down{color:#6EE7B7}

.macro-chart-wrap{
  position:relative;
  width:100%;
  margin:4px 0 12px;
  touch-action:pan-y;
}
.macro-legend{
  display:flex;
  align-items:center;
  justify-content:flex-end;
  gap:12px;
  font-size:11.5px;
  color:var(--muted);
  margin-bottom:4px;
}
.macro-leg-item{
  display:inline-flex;
  align-items:center;
  gap:5px;
}
.macro-leg-line{
  width:14px;
  height:2.5px;
  border-radius:2px;
  display:inline-block;
}
.macro-svg{
  width:100%;
  height:auto;
  display:block;
  overflow:visible;
}
.chart-tip{
  position:absolute;
  top:6px;
  pointer-events:none;
  background:var(--hero-bg);
  color:var(--hero-fg);
  border:1px solid rgba(148,163,184,.28);
  border-radius:8px;
  padding:6px 10px;
  font-size:12px;
  line-height:1.45;
  box-shadow:var(--shadow-md);
  white-space:nowrap;
  z-index:10;
  font-variant-numeric:tabular-nums;
}
.chart-tip[hidden]{display:none}
.chart-tip-date{
  font-family:var(--font-mono);
  font-size:11px;
  color:var(--hero-muted);
  margin-bottom:2px;
}
.chart-tip-row{
  display:flex;
  align-items:center;
  gap:6px;
  font-weight:600;
}
.chart-tip-dot{
  width:7px;height:7px;border-radius:50%;flex-shrink:0;
}

.macro-ai-box{
  background:var(--surface-subtle);
  border:1px solid var(--border);
  border-radius:var(--radius-sm);
  padding:12px 14px;
  margin-top:6px;
}
.macro-ai-kicker{
  display:inline-flex;
  align-items:center;
  gap:5px;
  font-size:11.5px;
  font-weight:700;
  color:var(--muted);
  margin-bottom:6px;
}
.macro-ai-box p{
  margin:0;
  font-size:14px;
  line-height:1.75;
  color:var(--text-body);
}
.macro-unavail{
  margin-top:26px;
  padding:14px 16px;
  border-radius:var(--radius-md);
  border:1px dashed var(--border-strong);
  background:var(--surface);
  font-size:12.5px;
  color:var(--muted);
}
.macro-unavail-title{
  font-weight:700;
  color:var(--text);
  margin-bottom:6px;
}
.macro-unavail ul{
  margin:0;
  padding-left:18px;
  display:flex;
  flex-direction:column;
  gap:3px;
}
.toc-macro-val{
  font-family:var(--font-mono);
  font-size:11px;
  color:var(--muted-soft);
  white-space:nowrap;
}
.toc-sep{
  height:1px;
  background:var(--border);
  margin:8px 6px;
}
.macro-mobile-nav{
  display:none;
  align-items:center;
  gap:6px;
  overflow-x:auto;
  -webkit-overflow-scrolling:touch;
  scrollbar-width:none;
  padding:2px 0 10px;
  margin:0 0 6px;
}
.macro-mobile-nav::-webkit-scrollbar{display:none}
.macro-mnav-pill{
  display:inline-flex;
  align-items:center;
  gap:5px;
  flex-shrink:0;
  padding:5px 10px;
  border-radius:999px;
  border:1px solid var(--border);
  background:var(--surface);
  color:var(--text);
  font-size:12px;
  font-weight:600;
  line-height:1.1;
  text-decoration:none;
  white-space:nowrap;
  box-shadow:var(--shadow-sm);
}
.macro-mnav-pill:hover{border-color:var(--border-strong);background:var(--surface-subtle)}
.macro-mnav-val{
  font-family:var(--font-mono);
  font-size:11px;
  color:var(--muted-soft);
  font-variant-numeric:tabular-nums;
}
@media(max-width:760px){
  .macro-cal-months{grid-template-columns:1fr}
  .macro-val-box{text-align:left}
}
.stat-v{
  font-family:var(--font-mono);
  font-size:22px;
  font-weight:700;
  line-height:1.25;
  margin-top:4px;
  font-variant-numeric:tabular-nums;
}

/* Executive headline */
.headline{
  background:var(--hero-bg);
  color:var(--hero-fg);
  border-radius:var(--radius-lg);
  padding:18px 20px;
  margin:0 0 18px;
  border:1px solid rgba(148,163,184,.18);
  border-left:4px solid var(--hero-accent);
  box-shadow:var(--shadow-md);
}
.headline-kicker{
  display:inline-flex;
  align-items:center;
  gap:6px;
  font-size:11.5px;
  font-weight:700;
  letter-spacing:.08em;
  color:var(--hero-accent);
  text-transform:uppercase;
  margin-bottom:8px;
}
.headline-basis{
  display:inline-flex;
  align-items:center;
  padding:1px 7px;
  border-radius:999px;
  border:1px solid rgba(203,213,225,.28);
  background:rgba(148,163,184,.14);
  color:var(--hero-muted);
  font-size:10.5px;
  font-weight:600;
  letter-spacing:.02em;
  text-transform:none;
}
.headline-text{
  font-family:var(--font-serif);
  font-size:18px;
  font-weight:700;
  line-height:1.55;
  margin:0;
}
.headline-why{
  margin:10px 0 0;
  font-size:13.5px;
  line-height:1.65;
  color:var(--hero-muted);
}

/* Sticky controls */
.controls{
  position:sticky;
  top:0;
  z-index:20;
  background:var(--bg);
  padding:12px 0;
  margin:0 0 8px;
  display:flex;
  flex-wrap:wrap;
  align-items:center;
  gap:8px;
  border-bottom:1px solid transparent;
  transition:border-color .15s,box-shadow .15s;
}
.controls.stuck{
  border-bottom-color:var(--border);
  box-shadow:0 6px 14px -10px rgba(15,23,42,.25);
}
.chips{
  display:flex;
  align-items:center;
  gap:6px;
  flex-wrap:wrap;
}
.chip{
  display:inline-flex;
  align-items:center;
  justify-content:center;
  gap:6px;
  height:36px;
  padding:0 12px;
  border-radius:999px;
  border:1px solid var(--border);
  background:var(--surface);
  color:var(--text);
  font-size:13.5px;
  font-weight:550;
  line-height:1;
  cursor:pointer;
  transition:background .15s,color .15s,border-color .15s;
}
.chip:hover{
  border-color:var(--border-strong);
  background:var(--surface-subtle);
}
.chip.on{
  background:var(--ink);
  color:var(--bg);
  border-color:var(--ink);
}
.chip .n{
  font-family:inherit;
  font-size:12px;
  line-height:1;
  opacity:.75;
  font-variant-numeric:tabular-nums;
}

.filter-right{
  display:flex;
  align-items:center;
  gap:8px;
  flex:1;
  min-width:220px;
}
.select-wrap{
  position:relative;
  flex-shrink:0;
  max-width:190px;
}
.src-select{
  -webkit-appearance:none;
  appearance:none;
  display:block;
  width:100%;
  height:36px;
  line-height:34px;
  padding:0 28px 0 11px;
  border-radius:var(--radius-sm);
  border:1px solid var(--border);
  background:var(--surface);
  color:var(--text);
  font-size:13px;
  white-space:nowrap;
  overflow:hidden;
  text-overflow:ellipsis;
  cursor:pointer;
  max-width:190px;
  transition:border-color .15s;
}
.src-select::-ms-expand{display:none}
.src-select::picker-icon{display:none}
.src-select:hover{border-color:var(--border-strong)}
.select-caret{
  position:absolute;
  right:9px;
  top:50%;
  transform:translateY(-50%);
  color:var(--muted-soft);
  pointer-events:none;
}

.search-wrap{
  position:relative;
  flex:1;
  min-width:140px;
}
.search-icon{
  position:absolute;
  left:11px;
  top:50%;
  transform:translateY(-50%);
  color:var(--muted-soft);
  pointer-events:none;
}
.search-input{
  width:100%;
  height:36px;
  line-height:1;
  padding:0 34px 0 34px;
  border-radius:var(--radius-sm);
  border:1px solid var(--border);
  background:var(--surface);
  color:var(--text);
  font-size:13.5px;
  transition:border-color .15s;
}
.search-input::placeholder{color:var(--muted-soft)}
.search-input:hover{border-color:var(--border-strong)}
.search-clear{
  position:absolute;
  right:6px;
  top:50%;
  transform:translateY(-50%);
  width:24px;height:24px;
  border:0;
  border-radius:6px;
  background:transparent;
  color:var(--muted);
  display:none;
  align-items:center;
  justify-content:center;
  cursor:pointer;
}
.search-clear.show{display:inline-flex}
.search-clear:hover{background:var(--surface-subtle);color:var(--text)}

.result-bar{
  font-size:12.5px;
  color:var(--muted);
  margin:4px 0 14px;
  display:flex;
  align-items:center;
  justify-content:space-between;
  gap:10px;
  min-height:20px;
}
.reset-link{
  border:0;background:transparent;padding:2px 6px;border-radius:6px;
  color:var(--link);font-size:12.5px;font-weight:600;cursor:pointer;
}
.reset-link:hover{background:var(--surface-subtle);text-decoration:underline}

/* Day sections */
.day{margin:28px 0 0}
.day:first-child{margin-top:8px}
.day-h{
  display:flex;
  align-items:center;
  gap:10px;
  margin:0 0 12px;
}
.day-label{
  font-size:13.5px;
  font-weight:700;
  color:var(--text);
  letter-spacing:.01em;
  font-variant-numeric:tabular-nums;
  white-space:nowrap;
}
.day-wd{
  color:var(--muted);
  font-weight:500;
  margin-left:4px;
}
.day-rule{
  flex:1;
  height:1px;
  background:var(--border);
}
.day-meta{
  font-family:var(--font-mono);
  font-size:12px;
  color:var(--muted-soft);
  white-space:nowrap;
}

/* Cards */
.card{
  background:var(--surface);
  border:1px solid var(--border);
  border-radius:var(--radius-md);
  padding:16px 18px;
  margin:10px 0;
  box-shadow:var(--shadow-sm);
  transition:border-color .18s,box-shadow .18s;
}
.card:hover{border-color:var(--border-strong)}
.card.grade-S{
  border-left:4px solid var(--s-rail);
  padding:18px 20px;
  box-shadow:var(--shadow-md);
}
.card.grade-A{
  border-left:3px solid var(--a-rail);
}
.card.grade-B{
  background:var(--surface-subtle);
  border-color:var(--border);
  padding:13px 16px;
  box-shadow:none;
}
.card.stock-cat-earnings{
  border-left:4px solid var(--s-rail);
  background:linear-gradient(90deg, var(--s-bg) 0%, var(--surface) 28%);
  box-shadow:var(--shadow-md);
}
.card.stock-cat-major{
  border-left:4px solid var(--a-rail);
  background:linear-gradient(90deg, var(--a-bg) 0%, var(--surface) 28%);
  box-shadow:var(--shadow-sm);
}
.card.stock-cat-regular{
  background:var(--surface-subtle);
  box-shadow:none;
  padding:13px 16px;
}
.card.stock-cat-news{
  border-left:3px solid var(--link);
}
.stock-card-top{
  display:flex;
  align-items:center;
  justify-content:space-between;
  gap:8px;
  flex-wrap:wrap;
  margin-bottom:8px;
}
.stock-pills{
  display:flex;
  align-items:center;
  gap:6px;
  flex-wrap:wrap;
}
.stock-pill{
  display:inline-flex;
  align-items:center;
  gap:5px;
  font-size:12px;
  font-weight:700;
  color:var(--text);
  background:var(--surface-subtle);
  border:1px solid var(--border-strong);
  border-radius:6px;
  padding:3px 8px;
  cursor:pointer;
  transition:border-color .15s,background .15s;
}
.stock-pill:hover{
  border-color:var(--link);
  background:var(--surface);
}
.stock-pill code{
  font-family:var(--font-mono);
  font-size:11px;
  color:var(--muted);
}
.cat-pill{
  display:inline-flex;
  align-items:center;
  gap:4px;
  font-size:11.5px;
  font-weight:700;
  padding:3px 8px;
  border-radius:6px;
  border:1px solid transparent;
}
.cat-earnings{background:var(--s-bg);color:var(--s-fg);border-color:var(--s-border)}
.cat-major{background:var(--a-bg);color:var(--a-fg);border-color:var(--a-border)}
.cat-regular{background:var(--b-bg);color:var(--b-fg);border-color:var(--b-border)}
.cat-news{background:rgba(30,58,138,.10);color:var(--link);border-color:rgba(30,58,138,.25)}
[data-theme="dark"] .cat-news{background:rgba(147,197,253,.14);border-color:rgba(147,197,253,.28)}
.pdf-tag{
  font-family:var(--font-mono);
  font-size:11px;
  font-weight:700;
  padding:2px 6px;
  border-radius:5px;
  color:var(--s-fg);
  background:var(--s-bg);
  border:1px solid var(--s-border);
}
.title-link{
  color:inherit;
  text-decoration:none;
}
.title-link:hover{
  color:var(--link);
  text-decoration:underline;
}
.toc-btn{
  width:100%;
  text-align:left;
  background:transparent;
  border:0;
  border-left:2px solid transparent;
  cursor:pointer;
  font:inherit;
}
.toc-stock-meta{
  display:flex;
  flex-direction:column;
  min-width:0;
}
.toc-stock-code{
  font-family:var(--font-mono);
  font-size:11px;
  color:var(--muted-soft);
}
.empty-cmd{
  display:inline-block;
  margin-top:12px;
  padding:8px 14px;
  border-radius:var(--radius-sm);
  background:var(--surface-subtle);
  border:1px solid var(--border);
  font-family:var(--font-mono);
  font-size:12.5px;
  color:var(--text);
}
.card h3{
  font-size:16px;
  margin:0;
  line-height:1.5;
  font-weight:650;
  color:var(--text);
}
.card.grade-S h3{
  font-size:17px;
  font-weight:700;
}
.card.grade-B h3{
  font-size:14.5px;
  font-weight:600;
  color:var(--text-body);
}

.badge{
  display:inline-flex;
  align-items:center;
  gap:4px;
  font-family:var(--font-mono);
  font-size:11px;
  font-weight:700;
  line-height:1;
  padding:4px 7px;
  border-radius:6px;
  margin-right:8px;
  vertical-align:1px;
  border:1px solid transparent;
}
.b-S{background:var(--s-bg);color:var(--s-fg);border-color:var(--s-border)}
.b-A{background:var(--a-bg);color:var(--a-fg);border-color:var(--a-border)}
.b-B{background:var(--b-bg);color:var(--b-fg);border-color:var(--b-border)}
.topic-pill{
  display:inline-flex;
  align-items:center;
  font-size:11px;
  font-weight:650;
  line-height:1;
  padding:4px 7px;
  border-radius:6px;
  margin-right:8px;
  vertical-align:1px;
  color:var(--link);
  background:rgba(30,58,138,.08);
  border:1px solid rgba(30,58,138,.20);
  white-space:nowrap;
}
[data-theme="dark"] .topic-pill{
  color:#93C5FD;
  background:rgba(147,197,253,.14);
  border-color:rgba(147,197,253,.28);
}
.grade-reason{
  margin:8px 0 2px;
  padding:6px 10px;
  font-size:13px;
  line-height:1.55;
  color:var(--text-body);
  background:var(--surface-subtle);
  border-left:2px solid var(--border-strong);
  border-radius:0 6px 6px 0;
}
.grade-reason-label{
  font-weight:700;
  color:var(--muted);
  margin-right:2px;
}
.card.grade-B .grade-reason{
  background:var(--surface);
}
.meta-tag{
  font-size:11px;
  padding:1px 6px;
  border-radius:4px;
  color:var(--muted);
  background:var(--surface-subtle);
  border:1px solid var(--border);
}

details.card summary{
  cursor:pointer;
  list-style:none;
  display:flex;
  align-items:flex-start;
  justify-content:space-between;
  gap:12px;
}
details.card summary::-webkit-details-marker{display:none}
.caret{
  color:var(--muted);
  flex-shrink:0;
  margin-top:3px;
  transition:transform .18s ease;
}
details.card[open] > summary .caret{transform:rotate(90deg)}

.section-bar{
  display:flex;
  align-items:center;
  justify-content:space-between;
  gap:10px;
  margin:14px 0 8px;
  padding-top:12px;
  border-top:1px dashed var(--border);
}
.kind{
  display:inline-flex;
  align-items:center;
  gap:5px;
  font-size:11.5px;
  font-weight:700;
  letter-spacing:.04em;
  color:var(--muted);
  background:var(--surface-subtle);
  border:1px solid var(--border);
  border-radius:6px;
  padding:2px 8px;
}
.kind-ai{
  color:var(--s-fg);
  background:var(--s-bg);
  border-color:var(--s-border);
}
.copy-btn{
  display:inline-flex;
  align-items:center;
  gap:5px;
  height:28px;
  padding:0 10px;
  border-radius:6px;
  border:1px solid var(--border);
  background:var(--surface);
  color:var(--muted);
  font-size:12px;
  font-weight:500;
  cursor:pointer;
  transition:background .15s,color .15s,border-color .15s;
}
.copy-btn:hover{
  background:var(--surface-subtle);
  color:var(--text);
  border-color:var(--border-strong);
}

.body{
  margin-top:10px;
  font-size:15px;
  line-height:1.8;
  color:var(--text-body);
}
.card.grade-B .body{
  font-size:14px;
  line-height:1.7;
  color:var(--muted);
}
.section-bar + .body{margin-top:6px}
.body p{margin:0 0 11px}
.body p:last-child{margin-bottom:0}

details.raw,details.more{margin-top:10px}
details.raw summary,details.more summary{
  display:inline-flex;
  align-items:center;
  gap:5px;
  cursor:pointer;
  color:var(--link);
  font-size:13px;
  font-weight:600;
  list-style:none;
  padding:4px 0;
}
details.raw summary::-webkit-details-marker,
details.more summary::-webkit-details-marker{display:none}
details.raw summary:hover,details.more summary:hover{color:var(--link-hover);text-decoration:underline}
.body-collapsible [hidden]{display:none}
.body-toggle{
  display:inline-flex;
  align-items:center;
  gap:4px;
  margin-top:8px;
  padding:4px 0;
  border:0;
  background:transparent;
  color:var(--link);
  font-size:13px;
  font-weight:600;
  line-height:1.4;
  cursor:pointer;
}
.body-toggle:hover{color:var(--link-hover);text-decoration:underline}
details.raw > .body{
  margin-top:8px;
  padding:12px 14px;
  background:var(--surface-subtle);
  border-radius:var(--radius-sm);
  border:1px solid var(--border);
  font-size:14px;
}

.meta{
  display:flex;
  align-items:center;
  flex-wrap:wrap;
  gap:6px 12px;
  color:var(--muted-soft);
  font-size:12.5px;
  margin-top:12px;
  padding-top:10px;
  border-top:1px solid var(--border);
  font-variant-numeric:tabular-nums;
}
.card.grade-B .meta{margin-top:10px;padding-top:8px}
.meta-src{
  font-weight:600;
  color:var(--muted);
}
.meta-doc{
  font-family:var(--font-mono);
  font-size:11.5px;
  padding:1px 6px;
  border-radius:5px;
  background:var(--surface-subtle);
  border:1px solid var(--border);
}
.meta a.src{
  margin-left:auto;
  display:inline-flex;
  align-items:center;
  gap:4px;
  color:var(--link);
  font-weight:600;
  text-decoration:none;
  white-space:nowrap;
}
.meta a.src:hover{color:var(--link-hover);text-decoration:underline}

mark{
  background:var(--mark-bg);
  color:var(--mark-fg);
  padding:0 2px;
  border-radius:3px;
}

.empty{
  background:var(--surface);
  border:1px dashed var(--border-strong);
  border-radius:var(--radius-md);
  color:var(--muted);
  text-align:center;
  padding:48px 20px;
  font-size:14.5px;
}
.foot{
  color:var(--muted-soft);
  font-size:12.5px;
  margin-top:42px;
  padding-top:18px;
  border-top:1px solid var(--border);
  text-align:center;
}

.top-btn{
  position:fixed;
  right:20px;
  bottom:20px;
  width:42px;
  height:42px;
  border-radius:50%;
  border:1px solid var(--border-strong);
  background:var(--surface);
  color:var(--text);
  box-shadow:var(--shadow-md);
  display:inline-flex;
  align-items:center;
  justify-content:center;
  cursor:pointer;
  opacity:0;
  pointer-events:none;
  transform:translateY(8px);
  transition:opacity .18s,transform .18s,background .15s;
  z-index:30;
}
.top-btn.show{opacity:1;pointer-events:auto;transform:translateY(0)}
.top-btn:hover{background:var(--surface-subtle)}

@media(max-width:1060px){
  .shell{
    grid-template-columns:minmax(0,1fr);
    max-width:800px;
  }
  .toc{display:none}
  .cal-toggle-btn{display:inline-flex}
  .macro-mobile-nav{display:flex}
}
@media(max-width:600px){
  .shell{padding:14px 12px 72px}
  .masthead{flex-direction:row;align-items:center;gap:10px;padding-bottom:12px}
  .brand{gap:9px;min-width:0}
  .brand-mark{width:34px;height:34px;border-radius:9px}
  .brand h1{font-size:18px;gap:6px}
  .sub{font-size:12px;margin-top:2px}
  .theme-btn{height:34px;padding:0 10px;font-size:12px}
  .view-bar{gap:8px;margin-top:12px}
  .view-tabs{
    width:100%;
    display:grid;
    grid-template-columns:repeat(3,minmax(0,1fr));
    gap:6px;
  }
  .view-tab{
    justify-content:center;
    height:36px;
    padding:0 6px;
    gap:4px;
    font-size:12.5px;
    white-space:nowrap;
  }
  .view-tab .n{height:18px;padding:0 5px;font-size:11px}
  .cal-toggle-btn{
    width:100%;
    justify-content:center;
    margin-left:0;
    height:36px;
    font-size:12.5px;
  }
  .cal-drawer{max-width:100%}
  .stats{grid-template-columns:repeat(2,minmax(0,1fr));gap:8px;margin:12px 0 14px}
  .stat-card{padding:10px 12px}
  .stat-v{font-size:19px}
  .controls{padding:8px 0;gap:6px}
  .chips{
    flex-wrap:nowrap;
    overflow-x:auto;
    -webkit-overflow-scrolling:touch;
    scrollbar-width:none;
    width:100%;
    padding-bottom:2px;
  }
  .chips::-webkit-scrollbar{display:none}
  .chip{flex-shrink:0;height:32px;padding:0 10px;font-size:12.5px}
  .filter-right{width:100%;min-width:0;gap:6px}
  .select-wrap,.src-select{max-width:126px;height:34px;line-height:32px;font-size:12.5px}
  .search-input{height:34px;font-size:13px}
  .result-bar{flex-wrap:wrap;gap:6px;font-size:12px}
  .card,.card.grade-S{padding:14px 15px}
  .card h3{font-size:15px}
  .card.grade-S h3{font-size:16px}
  .badge,.topic-pill{padding:3px 6px;margin-right:6px;font-size:10.5px}
  .grade-reason{font-size:12.5px;padding:6px 9px;margin:7px 0 2px}
  .headline{padding:14px 15px;margin-bottom:14px}
  .headline-text{font-size:16px}
  .macro-cal-box{padding:12px;margin:8px 0 18px}
  .macro-cal-cell{min-height:44px;padding:3px 2px}
  .macro-cal-num{font-size:10px}
  .macro-cal-tag{font-size:9px;padding:1px 2px;line-height:1.25}
  .macro-card{padding:14px;margin:10px 0}
  .macro-card-top{flex-direction:column;gap:8px;margin-bottom:10px}
  .macro-title-row h3{font-size:15.5px}
  .macro-period{font-size:11.5px;gap:3px 6px}
  .macro-val-box{
    width:100%;
    display:flex;
    flex-wrap:wrap;
    align-items:baseline;
    gap:4px 10px;
    text-align:left;
    padding:8px 10px;
    background:var(--surface-subtle);
    border-radius:var(--radius-sm);
  }
  .macro-val{font-size:22px}
  .macro-vtype,.macro-sec,.macro-delta{margin-top:0}
  .macro-ai-box{padding:10px 12px}
  .macro-ai-box p{font-size:13.5px;line-height:1.7}
  .chart-tip{max-width:calc(100% - 16px);white-space:normal;font-size:11.5px;padding:5px 8px}
}
@media(max-width:420px){
  .brand-en{display:none}
}
@media(prefers-reduced-motion:reduce){
  html{scroll-behavior:auto}
  *,*::before,*::after{transition-duration:.01ms!important;animation-duration:.01ms!important}
}
</style>
</head>
<body>
<div class="shell">
  <aside class="toc" aria-label="日历与导航">
    <div id="calSidebar" class="cal-card" aria-label="日期日历"></div>
    <div class="toc-section" id="tocSection">
      <div class="toc-title" id="tocTitle">日期目录</div>
      <ul class="toc-list" id="toc"></ul>
    </div>
  </aside>

  <div class="main-col">
    <header class="masthead">
      <div class="brand">
        <div class="brand-mark" aria-hidden="true">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
            <path d="M12 2a10 10 0 1 0 10 10"/>
            <path d="M12 6a6 6 0 1 0 6 6"/>
            <path d="M12 12l7-7"/>
            <circle cx="12" cy="12" r="2"/>
          </svg>
        </div>
        <div>
          <h1>政策雷达 <span class="brand-en">POLICY RADAR</span></h1>
          <div class="sub" id="sub"></div>
        </div>
      </div>
      <button type="button" class="theme-btn" id="themeBtn" aria-label="切换浅色或深色主题"></button>
    </header>

    <div class="view-bar">
      <nav class="view-tabs" id="viewTabs" aria-label="视图切换"></nav>
      <button type="button" class="cal-toggle-btn" id="calToggleBtn" aria-expanded="false" aria-controls="calDrawer"></button>
    </div>
    <div id="calDrawer" class="cal-drawer" hidden></div>

    <section class="stats" id="stats" aria-label="分级统计"></section>
    <div id="headlineBox"></div>

    <div class="controls" id="controls" role="region" aria-label="筛选与搜索">
      <div class="chips" id="chips" role="group" aria-label="按等级筛选"></div>
      <div class="filter-right">
        <label for="srcSel" class="sr-only">按信源筛选</label>
        <div class="select-wrap">
          <select id="srcSel" class="src-select" aria-label="按信源筛选">
            <option value="ALL">全部信源</option>
          </select>
          <svg class="select-caret" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
            <path d="m6 9 6 6 6-6"/>
          </svg>
        </div>
        <div class="search-wrap">
          <label for="q" class="sr-only">搜索标题、正文或信源</label>
          <svg class="search-icon" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
            <circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/>
          </svg>
          <input type="search" id="q" class="search-input" placeholder="搜索标题、正文…（按 / 聚焦）" autocomplete="off">
          <button type="button" id="qClear" class="search-clear" aria-label="清空搜索">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
              <path d="M18 6 6 18"/><path d="m6 6 12 12"/>
            </svg>
          </button>
        </div>
      </div>
    </div>

    <div class="result-bar" id="resultBar" aria-live="polite"></div>
    <main id="app"></main>
    <footer class="foot" id="foot"></footer>
  </div>
</div>

<button type="button" class="top-btn" id="topBtn" aria-label="返回顶部">
  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
    <path d="m18 15-6-6-6 6"/>
  </svg>
</button>

<script id="data" type="application/json">__DATA__</script>
<script>
(function(){
  var D = JSON.parse(document.getElementById('data').textContent);
  var stockData = D.stocks || {watchlist:[], items:[]};
  var macroData = D.macro || {generated_at:'', indicators:[], release_calendar:{months:[], daily_indicators:[]}, unavailable_notes:{}};
  var digestsMap = D.digests || {};
  var todayStr = (D.generated || '').slice(0, 10);
  var initView = location.hash === '#stocks' ? 'stocks' : (location.hash === '#macro' ? 'macro' : 'policy');
  var state = {
    view: initView,
    g:'ALL', src:'ALL', q:'',
    date: null,
    calMonth: '',
    calOpen: false,
    stockCode:'ALL', stockCat:'ALL', stockQ:'',
    macroCat:'ALL', macroFreq:'ALL', macroQ:''
  };
  var briefMap = {};
  var macroChartStore = {};

  var ICON_CAL = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect width="18" height="18" x="3" y="4" rx="2"/><path d="M16 2v4"/><path d="M8 2v4"/><path d="M3 10h18"/></svg>';
  var ICON_PREV = '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m15 18-6-6 6-6"/></svg>';
  var ICON_NEXT = '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m9 18 6-6-6-6"/></svg>';

  var ICON_CHEVRON = '<svg class="caret" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m9 18 6-6-6-6"/></svg>';
  var ICON_EXT = '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M15 3h6v6"/><path d="M10 14 21 3"/><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/></svg>';
  var ICON_COPY = '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect width="14" height="14" x="8" y="8" rx="2"/><path d="M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2"/></svg>';
  var ICON_DOC = '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M14.5 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7.5L14.5 2z"/><polyline points="14 2 14 8 20 8"/></svg>';
  var ICON_SPARK = '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 3l1.9 5.8L20 11l-6.1 2.2L12 19l-1.9-5.8L4 11l6.1-2.2z"/></svg>';
  var ICON_ALERT = '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 8v4"/><path d="M12 16h.01"/></svg>';
  var ICON_CHART = '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 3v18h18"/><path d="m19 9-5 5-4-4-3 3"/></svg>';
  var ICON_SUN = '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2v2"/><path d="M12 20v2"/><path d="m4.93 4.93 1.41 1.41"/><path d="m17.66 17.66 1.41 1.41"/><path d="M2 12h2"/><path d="M20 12h2"/><path d="m6.34 17.66-1.41 1.41"/><path d="m19.07 4.93-1.41 1.41"/></svg>';
  var ICON_MOON = '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z"/></svg>';

  function getSavedTheme(){
    try{ return localStorage.getItem('policy_radar_theme'); }catch(e){ return null; }
  }
  function setTheme(theme){
    document.documentElement.setAttribute('data-theme', theme);
    try{ localStorage.setItem('policy_radar_theme', theme); }catch(e){}
    var btn = document.getElementById('themeBtn');
    btn.innerHTML = (theme === 'dark' ? ICON_SUN + '<span>浅色</span>' : ICON_MOON + '<span>深色</span>');
    btn.setAttribute('aria-pressed', theme === 'dark' ? 'true' : 'false');
  }
  var initTheme = getSavedTheme() ||
    (window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
  setTheme(initTheme);

  function esc(s){
    return String(s==null?'':s).replace(/[&<>"']/g, function(c){
      return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c];
    });
  }
  function highlight(text, q){
    var s = String(text==null?'':text);
    if(!q) return esc(s);
    var low = s.toLowerCase(), ql = q.toLowerCase(), out = '', idx = 0, pos;
    while((pos = low.indexOf(ql, idx)) !== -1){
      out += esc(s.slice(idx, pos)) + '<mark>' + esc(s.slice(pos, pos + q.length)) + '</mark>';
      idx = pos + q.length;
    }
    return out + esc(s.slice(idx));
  }
  function paras(t, q){
    return String(t||'').split(/\n{2,}/).map(function(p){
      return p.trim();
    }).filter(Boolean).map(function(p){
      return '<p>'+highlight(p, q).replace(/\n/g,' ')+'</p>';
    }).join('');
  }
  function bodyBlock(it, q){
    var b = String(it.body||'').trim();
    var t = String(it.title||'').trim();
    if(t && b.indexOf('【'+t+'】') === 0){
      b = b.slice(t.length + 2).replace(/^[，。；、：\s]+/, '');
    } else if(t && b.indexOf(t) === 0){
      b = b.slice(t.length).replace(/^[，。；、：\s]+/, '');
    }
    if(!b) return '';
    if(b.length <= 320) return '<div class="body">'+paras(b, q)+'</div>';
    return '<div class="body-collapsible">'+
           '<div class="body body-preview">'+paras(b.slice(0,320)+'…', q)+'</div>'+
           '<div class="body body-full" hidden>'+paras(b, q)+'</div>'+
           '<button type="button" class="body-toggle" aria-expanded="false" data-len="'+b.length+'">展开全文（共 '+b.length+' 字）</button>'+
           '</div>';
  }
  function wd(d){
    var x = new Date(d+'T00:00:00');
    return ['周日','周一','周二','周三','周四','周五','周六'][x.getDay()] || '';
  }
  function mmdd(d){
    if(!d || d.length < 10) return '日期未知';
    return d.slice(5,7)+'月'+d.slice(8,10)+'日';
  }

  var srcSet = {};
  D.days.forEach(function(day){
    day.items.forEach(function(it){
      if(it.source) srcSet[it.source] = (srcSet[it.source] || 0) + 1;
      if(it.brief) briefMap[String(it.id)] = it.title + '\n\n' + it.brief;
    });
  });

  function computePolicyCounts(dateFilter){
    var c = {ALL:0, S:0, A:0, B:0};
    D.days.forEach(function(day){
      if(dateFilter && day.date !== dateFilter) return;
      day.items.forEach(function(it){
        c.ALL += 1;
        c[it.grade] = (c[it.grade] || 0) + 1;
      });
    });
    return c;
  }

  function buildDayIndex(){
    var map = {};
    if(state.view === 'policy'){
      D.days.forEach(function(day){
        if(!day.date || day.date.length < 10) return;
        var s = 0, a = 0, b = 0;
        day.items.forEach(function(it){
          if(it.grade === 'S') s += 1;
          else if(it.grade === 'A') a += 1;
          else b += 1;
        });
        var total = s + a + b;
        if(!total) return;
        map[day.date] = {
          count: total,
          dot: s ? 'cal-dot-s' : (a ? 'cal-dot-a' : 'cal-dot-b'),
          tip: day.date + '：' + total + ' 条' + (s ? '（S级 ' + s + '）' : (a ? '（A级 ' + a + '）' : ''))
        };
      });
    } else {
      (stockData.items || []).forEach(function(it){
        if(state.stockCode !== 'ALL' && it.code !== state.stockCode) return;
        var d = (it.published_at || '').slice(0, 10);
        if(!d || d.length < 10) return;
        if(!map[d]) map[d] = {count:0, imp:0};
        map[d].count += 1;
        if(it.is_important) map[d].imp += 1;
      });
      Object.keys(map).forEach(function(d){
        var e = map[d];
        e.dot = e.imp ? 'cal-dot-s' : 'cal-dot-news';
        e.tip = d + '：' + e.count + ' 条' + (e.imp ? '（重要 ' + e.imp + '）' : '');
      });
    }
    return map;
  }

  function shiftMonth(ym, delta){
    var y = parseInt(ym.slice(0,4), 10);
    var m = parseInt(ym.slice(5,7), 10) - 1 + delta;
    var dt = new Date(y, m, 1);
    return dt.getFullYear() + '-' + String(dt.getMonth() + 1).padStart(2, '0');
  }

  function renderCalendarHtml(dayMap, months){
    var maxM = months.length ? months[months.length - 1] : (todayStr ? todayStr.slice(0,7) : '2026-12');
    var minM = months.length ? months[0] : maxM;
    var ym = state.calMonth || maxM;
    if(ym < minM) ym = minM;
    if(ym > maxM) ym = maxM;
    state.calMonth = ym;

    var y = parseInt(ym.slice(0,4), 10);
    var m0 = parseInt(ym.slice(5,7), 10) - 1;
    var firstDow = (new Date(y, m0, 1).getDay() + 6) % 7;
    var daysInMonth = new Date(y, m0 + 1, 0).getDate();

    var prevDisabled = ym <= minM ? ' disabled' : '';
    var nextDisabled = ym >= maxM ? ' disabled' : '';
    var latestBtn = ym !== maxM ? '<button type="button" class="cal-latest" data-cal-action="latest">最新</button>' : '';

    var cells = '';
    for(var e = 0; e < firstDow; e++){
      cells += '<span class="cal-day cal-pad" aria-hidden="true"></span>';
    }
    for(var d = 1; d <= daysInMonth; d++){
      var ds = ym + '-' + String(d).padStart(2, '0');
      var info = dayMap[ds];
      var isToday = ds === todayStr;
      var isSel = ds === state.date;
      if(info){
        var cls = 'cal-day has-data' + (isToday ? ' is-today' : '') + (isSel ? ' is-selected' : '');
        cells += '<button type="button" class="'+cls+'" data-cal-date="'+ds+'" title="'+esc(info.tip)+'" aria-label="'+esc(info.tip)+'" aria-pressed="'+(isSel?'true':'false')+'">'+
                 '<span>'+d+'</span><span class="cal-dot '+info.dot+'" aria-hidden="true"></span></button>';
      } else {
        var ncls = 'cal-day no-data' + (isToday ? ' is-today' : '');
        cells += '<span class="'+ncls+'" aria-disabled="true"><span>'+d+'</span></span>';
      }
    }

    var legend = state.view === 'policy'
      ? '<span class="cal-leg-item"><span class="cal-dot cal-dot-s" aria-hidden="true"></span>S</span>'+
        '<span class="cal-leg-item"><span class="cal-dot cal-dot-a" aria-hidden="true"></span>A</span>'+
        '<span class="cal-leg-item"><span class="cal-dot cal-dot-b" aria-hidden="true"></span>B</span>'
      : '<span class="cal-leg-item"><span class="cal-dot cal-dot-s" aria-hidden="true"></span>重要</span>'+
        '<span class="cal-leg-item"><span class="cal-dot cal-dot-news" aria-hidden="true"></span>动态</span>';

    var allActive = !state.date ? ' active' : '';
    return '<div class="cal-head">'+
           '<div class="cal-head-left"><span class="cal-month">'+y+'年 '+(m0+1)+'月</span>'+latestBtn+'</div>'+
           '<div class="cal-nav-group">'+
           '<button type="button" class="cal-nav" data-cal-nav="-1" aria-label="上个月"'+prevDisabled+'>'+ICON_PREV+'</button>'+
           '<button type="button" class="cal-nav" data-cal-nav="1" aria-label="下个月"'+nextDisabled+'>'+ICON_NEXT+'</button>'+
           '</div></div>'+
           '<div class="cal-weekdays" aria-hidden="true"><span>一</span><span>二</span><span>三</span><span>四</span><span>五</span><span>六</span><span>日</span></div>'+
           '<div class="cal-grid" role="grid" aria-label="'+y+'年'+(m0+1)+'月日历">'+cells+'</div>'+
           '<div class="cal-foot"><div class="cal-legend">'+legend+'</div>'+
           '<button type="button" class="cal-all-btn'+allActive+'" data-cal-action="all">查看全部</button></div>';
  }

  function renderCalendars(dayMap){
    var dates = Object.keys(dayMap).sort();
    var monthSet = {};
    dates.forEach(function(d){ monthSet[d.slice(0,7)] = true; });
    if(todayStr && todayStr.length >= 7) monthSet[todayStr.slice(0,7)] = true;
    var months = Object.keys(monthSet).sort();

    if(!state.calMonth){
      state.calMonth = state.date ? state.date.slice(0,7) : (dates.length ? dates[dates.length - 1].slice(0,7) : (todayStr.slice(0,7) || '2026-12'));
    }

    var calHtml = renderCalendarHtml(dayMap, months);
    var sidebar = document.getElementById('calSidebar');
    if(sidebar) sidebar.innerHTML = calHtml;

    var drawer = document.getElementById('calDrawer');
    if(drawer){
      drawer.innerHTML = '<div class="cal-card">'+calHtml+'</div>';
      drawer.hidden = !state.calOpen;
    }

    var toggleBtn = document.getElementById('calToggleBtn');
    if(toggleBtn){
      var label = state.date ? mmdd(state.date) : '按日历查看';
      toggleBtn.innerHTML = ICON_CAL + '<span>' + esc(label) + '</span>';
      toggleBtn.classList.toggle('on', !!state.date || state.calOpen);
      toggleBtn.setAttribute('aria-expanded', state.calOpen ? 'true' : 'false');
    }
  }

  var srcSel = document.getElementById('srcSel');
  var qInput = document.getElementById('q');

  function rebuildSelectOptions(){
    srcSel.innerHTML = '';
    if(state.view === 'policy'){
      var allOpt = document.createElement('option');
      allOpt.value = 'ALL';
      allOpt.textContent = '全部信源';
      srcSel.appendChild(allOpt);
      Object.keys(srcSet).sort(function(a,b){ return srcSet[b]-srcSet[a]; }).forEach(function(name){
        var opt = document.createElement('option');
        opt.value = name;
        opt.textContent = name + ' (' + srcSet[name] + ')';
        srcSel.appendChild(opt);
      });
      srcSel.value = state.src;
      srcSel.setAttribute('aria-label', '按信源筛选');
    } else if(state.view === 'stocks'){
      var allSt = document.createElement('option');
      allSt.value = 'ALL';
      allSt.textContent = '全部自选 (' + (stockData.watchlist||[]).length + ')';
      srcSel.appendChild(allSt);
      (stockData.watchlist||[]).forEach(function(st){
        var opt = document.createElement('option');
        opt.value = st.code;
        opt.textContent = st.name + ' (' + st.code + ')';
        srcSel.appendChild(opt);
      });
      srcSel.value = state.stockCode;
      srcSel.setAttribute('aria-label', '按自选股筛选');
    } else if(state.view === 'macro'){
      [
        {v:'ALL', t:'全部频率'},
        {v:'monthly', t:'月度'},
        {v:'quarterly', t:'季度'},
        {v:'daily', t:'每日'}
      ].forEach(function(o){
        var opt = document.createElement('option');
        opt.value = o.v;
        opt.textContent = o.t;
        srcSel.appendChild(opt);
      });
      srcSel.value = state.macroFreq;
      srcSel.setAttribute('aria-label', '按频率筛选');
    }
  }

  function renderViewTabs(){
    var wlCount = (stockData.watchlist||[]).length;
    var mCount = (macroData.indicators||[]).length;
    var tabs = [
      {v:'policy', label:'宏观政策', count:D.total},
      {v:'stocks', label:'个股追踪', count:wlCount},
      {v:'macro',  label:'宏观指标', count:mCount}
    ];
    document.getElementById('viewTabs').innerHTML = tabs.map(function(t){
      var on = state.view === t.v ? ' on' : '';
      return '<button type="button" class="view-tab'+on+'" data-view="'+t.v+'" aria-pressed="'+(state.view===t.v)+'">'+
             '<span>'+t.label+'</span><span class="n">'+t.count+'</span></button>';
    }).join('');
  }

  function renderStatsAndChips(counts){
    var defs = [
      {g:'ALL', label:'全部条目', short:'全部', dot:'dot-all'},
      {g:'S',   label:'S 级 · 重点解读', short:'S 级', dot:'dot-s'},
      {g:'A',   label:'A 级 · 政策动态', short:'A 级', dot:'dot-a'},
      {g:'B',   label:'B 级 · 常规参考', short:'B 级', dot:'dot-b'}
    ];
    document.getElementById('stats').innerHTML = defs.map(function(x){
      var on = state.g === x.g ? ' on' : '';
      return '<button type="button" class="stat-card'+on+'" data-g="'+x.g+'" aria-pressed="'+(state.g===x.g)+'">'+
             '<div class="stat-k"><span class="stat-dot '+x.dot+'" aria-hidden="true"></span>'+x.label+'</div>'+
             '<div class="stat-v">'+(counts[x.g]||0)+'</div></button>';
    }).join('');

    document.getElementById('chips').innerHTML = defs.map(function(x){
      var on = state.g === x.g ? ' on' : '';
      return '<button type="button" class="chip'+on+'" data-g="'+x.g+'" aria-pressed="'+(state.g===x.g)+'">'+
             x.short+'<span class="n">'+(counts[x.g]||0)+'</span></button>';
    }).join('');
  }

  function renderHeadline(){
    var box = document.getElementById('headlineBox');
    if(state.view !== 'policy' || state.g !== 'ALL' || state.src !== 'ALL' || state.q.trim()){
      box.innerHTML = '';
      return;
    }
    var h = null, kicker = '核心判断';
    if(state.date){
      h = digestsMap[state.date] || null;
      kicker = mmdd(state.date) + ' 核心判断';
    } else {
      h = D.headline || null;
      if(D.headline_date) kicker = mmdd(D.headline_date) + ' 核心判断';
    }
    if(h && h.headline){
      var basisPill = h.basis === 'A'
        ? '<span class="headline-basis">A 级精选</span>'
        : '';
      box.innerHTML =
        '<section class="headline" aria-label="'+esc(kicker)+'">'+
        '<div class="headline-kicker">'+ICON_SPARK+'<span>'+esc(kicker)+'</span>'+basisPill+'</div>'+
        '<p class="headline-text">'+esc(h.headline)+'</p>'+
        (h.why ? '<p class="headline-why">'+esc(h.why)+'</p>' : '')+
        '</section>';
    } else {
      box.innerHTML = '';
    }
  }

  function renderStocks(){
    var wl = stockData.watchlist || [];
    var itemsAll = stockData.items || [];
    var byCode = {};
    wl.forEach(function(w){ byCode[w.code] = w; });

    var scoped = itemsAll.filter(function(it){
      if(state.stockCode !== 'ALL' && it.code !== state.stockCode) return false;
      if(state.date && (it.published_at || '').slice(0, 10) !== state.date) return false;
      return true;
    });
    var catCounts = {ALL:scoped.length, IMPORTANT:0, ANN:0, '业绩财报':0, '重大事项':0, '常规公告':0, '个股新闻':0};
    scoped.forEach(function(it){
      if(it.is_important) catCounts.IMPORTANT += 1;
      if(it.item_type === 'announcement') catCounts.ANN += 1;
      catCounts[it.category] = (catCounts[it.category] || 0) + 1;
    });

    var statDefs = [
      {cat:'ALL',       label:'自选动态',           v:catCounts.ALL,       dot:'dot-all'},
      {cat:'IMPORTANT', label:'业绩与重大事项',     v:catCounts.IMPORTANT, dot:'dot-s'},
      {cat:'ANN',       label:'法定公告（巨潮）',   v:catCounts.ANN,       dot:'dot-a'},
      {cat:'个股新闻',  label:'个股媒体新闻',       v:catCounts['个股新闻'], dot:'dot-b'}
    ];
    document.getElementById('stats').innerHTML = statDefs.map(function(x){
      var on = state.stockCat === x.cat ? ' on' : '';
      return '<button type="button" class="stat-card'+on+'" data-cat="'+x.cat+'" aria-pressed="'+(state.stockCat===x.cat)+'">'+
             '<div class="stat-k"><span class="stat-dot '+x.dot+'" aria-hidden="true"></span>'+x.label+'</div>'+
             '<div class="stat-v">'+(x.v||0)+'</div></button>';
    }).join('');

    var chipDefs = [
      {cat:'ALL',       label:'全部',     n:catCounts.ALL},
      {cat:'IMPORTANT', label:'重点标注', n:catCounts.IMPORTANT},
      {cat:'业绩财报',  label:'业绩财报', n:catCounts['业绩财报']},
      {cat:'重大事项',  label:'重大事项', n:catCounts['重大事项']},
      {cat:'常规公告',  label:'常规公告', n:catCounts['常规公告']},
      {cat:'个股新闻',  label:'个股新闻', n:catCounts['个股新闻']}
    ];
    document.getElementById('chips').innerHTML = chipDefs.map(function(x){
      var on = state.stockCat === x.cat ? ' on' : '';
      return '<button type="button" class="chip'+on+'" data-cat="'+x.cat+'" aria-pressed="'+(state.stockCat===x.cat)+'">'+
             x.label+'<span class="n">'+(x.n||0)+'</span></button>';
    }).join('');

    document.getElementById('headlineBox').innerHTML = '';
    document.getElementById('tocSection').hidden = false;
    document.getElementById('tocTitle').textContent = '自选股列表';

    var countByCode = {};
    itemsAll.forEach(function(it){ countByCode[it.code] = (countByCode[it.code] || 0) + 1; });
    var tocHtml = '<li><button type="button" class="toc-link toc-btn'+(state.stockCode==='ALL'?' active':'')+'" data-code="ALL">'+
                  '<span>全部自选</span><span class="toc-count">'+itemsAll.length+'</span></button></li>';
    wl.forEach(function(st){
      var active = state.stockCode === st.code ? ' active' : '';
      tocHtml += '<li><button type="button" class="toc-link toc-btn'+active+'" data-code="'+esc(st.code)+'">'+
                 '<span class="toc-stock-meta"><span>'+esc(st.name)+'</span><span class="toc-stock-code">'+esc(st.code+'.'+st.exchange)+'</span></span>'+
                 '<span class="toc-count">'+(countByCode[st.code]||0)+'</span></button></li>';
    });
    document.getElementById('toc').innerHTML = tocHtml;

    var qRaw = state.stockQ.trim();
    var q = qRaw.toLowerCase();
    var filteredItems = scoped.filter(function(it){
      if(state.stockCat === 'IMPORTANT' && !it.is_important) return false;
      else if(state.stockCat === 'ANN' && it.item_type !== 'announcement') return false;
      else if(state.stockCat !== 'ALL' && state.stockCat !== 'IMPORTANT' && state.stockCat !== 'ANN' && it.category !== state.stockCat) return false;
      if(!q) return true;
      var hay = (it.code+' '+(it.stock_name||'')+' '+it.title+' '+(it.summary||'')+' '+it.source_name+' '+it.category).toLowerCase();
      return hay.indexOf(q) >= 0;
    });

    var app = document.getElementById('app');
    if(!wl.length){
      app.innerHTML =
        '<div class="empty"><div>当前还没有添加自选股。请在终端运行下方命令添加关注的 A 股代码：</div>'+
        '<code class="empty-cmd">python -m policy_radar.stocks add 600519 300750</code></div>';
    } else if(!filteredItems.length){
      app.innerHTML = '<div class="empty">当前筛选条件下没有匹配的个股公告或新闻。</div>';
    } else {
      var groups = {}, orderDates = [];
      filteredItems.forEach(function(it){
        var d = (it.published_at || '').slice(0, 10) || '未知';
        if(!groups[d]){ groups[d] = []; orderDates.push(d); }
        groups[d].push(it);
      });
      var html = '';
      orderDates.forEach(function(d){
        var list = groups[d].slice().sort(function(a, b){
          if((b.published_at||'') !== (a.published_at||'')) return (b.published_at||'').localeCompare(a.published_at||'');
          return (b.is_important||0) - (a.is_important||0);
        });
        html += '<section class="day">';
        html += '<div class="day-h"><span class="day-label">'+esc(mmdd(d))+
                '<span class="day-wd">'+esc(wd(d))+'</span></span>'+
                '<span class="day-rule" aria-hidden="true"></span>'+
                '<span class="day-meta">'+list.length+' 条</span></div>';
        list.forEach(function(it){
          var catCls = it.category === '业绩财报' ? 'stock-cat-earnings' :
                       it.category === '重大事项' ? 'stock-cat-major' :
                       it.category === '个股新闻' ? 'stock-cat-news' : 'stock-cat-regular';
          var pillCls = it.category === '业绩财报' ? 'cat-earnings' :
                        it.category === '重大事项' ? 'cat-major' :
                        it.category === '个股新闻' ? 'cat-news' : 'cat-regular';
          var catIcon = it.category === '业绩财报' ? ICON_CHART :
                        it.category === '重大事项' ? ICON_ALERT : '';
          var stName = it.stock_name || (byCode[it.code] && byCode[it.code].name) || it.code;
          var url = esc(it.url);
          var pdfTag = it.item_type === 'announcement' ? '<span class="pdf-tag">PDF</span>' : '';
          var linkText = it.item_type === 'announcement' ? '查看公告 PDF' : '查看原文';
          var summaryHtml = it.summary ? '<div class="body"><p>'+highlight(it.summary, qRaw)+'</p></div>' : '';

          html += '<article class="card '+catCls+'">'+
                  '<div class="stock-card-top">'+
                  '<div class="stock-pills">'+
                  '<button type="button" class="stock-pill" data-code="'+esc(it.code)+'">'+highlight(stName, qRaw)+' <code>'+esc(it.code)+'</code></button>'+
                  '<span class="cat-pill '+pillCls+'">'+catIcon+esc(it.category)+'</span>'+
                  pdfTag+
                  '</div>'+
                  '</div>'+
                  '<h3><a class="title-link" href="'+url+'" target="_blank" rel="noopener">'+highlight(it.title, qRaw)+'</a></h3>'+
                  summaryHtml+
                  '<div class="meta">'+
                  '<span>'+esc(it.published_at||'')+'</span>'+
                  '<span class="meta-src">'+esc(it.source_name||'')+'</span>'+
                  '<a class="src" href="'+url+'" target="_blank" rel="noopener">'+linkText+' '+ICON_EXT+'</a>'+
                  '</div></article>';
        });
        html += '</section>';
      });
      app.innerHTML = html;
    }

    var otherFiltered = (state.stockCode !== 'ALL' || state.stockCat !== 'ALL' || !!qRaw);
    if(state.date){
      document.getElementById('resultBar').innerHTML =
        '<span>正在查看 <strong>'+esc(state.date)+'</strong>（'+esc(wd(state.date))+'）· 共 <strong>'+filteredItems.length+'</strong> 条动态</span>'+
        '<span class="result-actions"><button type="button" class="reset-link" id="clearDateBtn">查看全部日期</button>'+
        (otherFiltered ? '<button type="button" class="reset-link" id="resetBtn">重置筛选</button>' : '')+
        '</span>';
    } else {
      document.getElementById('resultBar').innerHTML = otherFiltered
        ? '<span>匹配到 <strong>'+filteredItems.length+'</strong> 条动态</span>'+
          '<button type="button" class="reset-link" id="resetBtn">重置筛选</button>'
        : '<span>已关注 '+wl.length+' 只股票 · 重点标注「业绩财报」与「重大事项」</span>';
    }

    document.getElementById('sub').textContent =
      '更新于 ' + D.generated + ' · 自选 ' + wl.length + ' 只 · 动态 ' + itemsAll.length + ' 条';
    document.getElementById('foot').textContent =
      '法定公告源自巨潮资讯 PDF · 个股新闻源自东方财富 · 纯规则重点标注 · 本地离线单文件';
    qInput.value = state.stockQ;
    qInput.placeholder = '搜索股票名称、代码、公告标题…（按 / 聚焦）';
    document.getElementById('qClear').classList.toggle('show', !!state.stockQ);
  }

  function fmtNum(v){
    var n = Number(v);
    if(!isFinite(n)) return '—';
    if(Math.abs(n) >= 1000) return n.toLocaleString('zh-CN', {maximumFractionDigits:2});
    if(Math.abs(n) >= 100) return n.toFixed(1);
    return n.toFixed(2);
  }

  function buildMacroChartSvg(ind){
    var hist = ind.history || [];
    if(hist.length < 2) return '';
    var compact = window.innerWidth <= 600;
    var W = compact ? 380 : 700, H = compact ? 185 : 200;
    var padL = compact ? 42 : 52, padR = compact ? 10 : 16, padT = 16, padB = 28;
    var tickFs = compact ? '11' : '10.5';
    var baseFs = compact ? '10.5' : '10';
    var plotW = W - padL - padR, plotH = H - padT - padB;
    var color = ind.category_color || '#3b82f6';
    var sec = (ind.secondary && ind.secondary.display === 'chart_line' && (ind.secondary.history || []).length)
      ? ind.secondary : null;
    var secColor = '#D97706';
    var secMap = {};
    if(sec){
      sec.history.forEach(function(p){ secMap[p.date] = Number(p.value); });
    }

    var vals = [];
    hist.forEach(function(p){ vals.push(Number(p.value)); });
    if(sec){
      hist.forEach(function(p){ if(p.date in secMap) vals.push(secMap[p.date]); });
    }
    if(ind.chart_baseline !== null && ind.chart_baseline !== undefined){
      vals.push(Number(ind.chart_baseline));
    }
    var minV = Math.min.apply(null, vals);
    var maxV = Math.max.apply(null, vals);
    var span = maxV - minV;
    if(span < 1e-6){ minV -= 1; maxV += 1; span = 2; }
    else { minV -= span * 0.12; maxV += span * 0.12; span = maxV - minV; }

    var n = hist.length;
    var xOf = function(i){ return padL + (i / (n - 1)) * plotW; };
    var yOf = function(v){ return padT + ((maxV - v) / span) * plotH; };

    var grid = '';
    for(var g = 0; g <= 3; g++){
      var gv = maxV - (span * g / 3);
      var gy = yOf(gv).toFixed(1);
      grid += '<line x1="'+padL+'" y1="'+gy+'" x2="'+(W-padR)+'" y2="'+gy+'" stroke="var(--border)" stroke-width="1"/>'+
              '<text x="'+(padL-8)+'" y="'+(parseFloat(gy)+3.5).toFixed(1)+'" text-anchor="end" font-size="'+tickFs+'" fill="var(--muted-soft)" font-family="var(--font-mono)">'+esc(fmtNum(gv))+'</text>';
    }

    var baseLine = '';
    if(ind.chart_baseline !== null && ind.chart_baseline !== undefined){
      var bv = Number(ind.chart_baseline);
      var by = yOf(bv).toFixed(1);
      var blabel = (ind.value_type === 'level_index' ? '荣枯线 ' : '基准 ') + bv;
      baseLine = '<line x1="'+padL+'" y1="'+by+'" x2="'+(W-padR)+'" y2="'+by+'" stroke="var(--muted-soft)" stroke-width="1" stroke-dasharray="4,4"/>'+
                 '<text x="'+(padL+4)+'" y="'+(parseFloat(by)-4).toFixed(1)+'" font-size="'+baseFs+'" fill="var(--muted-soft)">'+esc(blabel)+'</text>';
    }

    var tickCount = Math.min(n, compact ? 4 : 6);
    var xTicks = '';
    var seenIdx = {};
    for(var ti = 0; ti < tickCount; ti++){
      var idx = Math.round(ti * (n - 1) / Math.max(1, tickCount - 1));
      if(seenIdx[idx]) continue;
      seenIdx[idx] = true;
      var tx = xOf(idx).toFixed(1);
      var dLabel = hist[idx].date;
      if(dLabel.length === 10 && n > 20) dLabel = dLabel.slice(5);
      var anchor = idx === 0 ? 'start' : (idx === n - 1 ? 'end' : 'middle');
      xTicks += '<text x="'+tx+'" y="'+(H-7)+'" text-anchor="'+anchor+'" font-size="'+tickFs+'" fill="var(--muted-soft)" font-family="var(--font-mono)">'+esc(dLabel)+'</text>';
    }

    var mainPts = hist.map(function(p, i){
      return {x:xOf(i), y:yOf(Number(p.value)), date:p.date, v:Number(p.value), sv:(sec && p.date in secMap ? secMap[p.date] : null)};
    });
    var pathD = mainPts.map(function(pt, i){ return (i===0?'M':'L')+pt.x.toFixed(1)+','+pt.y.toFixed(1); }).join(' ');
    var areaD = pathD + ' L'+mainPts[mainPts.length-1].x.toFixed(1)+','+(padT+plotH).toFixed(1)+
                ' L'+mainPts[0].x.toFixed(1)+','+(padT+plotH).toFixed(1)+' Z';
    var gradId = 'mg-' + ind.slug.replace(/[^a-zA-Z0-9_]/g, '');

    var dots = '';
    if(n <= 40){
      dots = mainPts.map(function(pt){
        return '<circle cx="'+pt.x.toFixed(1)+'" cy="'+pt.y.toFixed(1)+'" r="2.6" fill="'+color+'" stroke="var(--surface)" stroke-width="1.2"/>';
      }).join('');
    } else {
      var last = mainPts[mainPts.length - 1];
      dots = '<circle cx="'+last.x.toFixed(1)+'" cy="'+last.y.toFixed(1)+'" r="3.2" fill="'+color+'" stroke="var(--surface)" stroke-width="1.4"/>';
    }

    var secPath = '';
    if(sec){
      var sSegs = [];
      var inPath = false;
      mainPts.forEach(function(pt){
        if(pt.sv === null){ inPath = false; return; }
        sSegs.push((inPath?'L':'M')+pt.x.toFixed(1)+','+yOf(pt.sv).toFixed(1));
        inPath = true;
      });
      if(sSegs.length){
        secPath = '<path d="'+sSegs.join(' ')+'" fill="none" stroke="'+secColor+'" stroke-width="1.8" stroke-dasharray="4,3"/>';
      }
    }

    var legend = '';
    if(sec){
      legend = '<div class="macro-legend">'+
               '<span class="macro-leg-item"><span class="macro-leg-line" style="background:'+color+'"></span>'+esc(ind.value_type_label||ind.short_name)+'</span>'+
               '<span class="macro-leg-item"><span class="macro-leg-line" style="background:'+secColor+'"></span>'+esc(sec.label||'辅助')+'</span>'+
               '</div>';
    }

    macroChartStore[ind.slug] = {
      pts: mainPts,
      color: color,
      unit: ind.unit || '',
      label: ind.value_type_label || ind.short_name,
      secColor: secColor,
      secLabel: sec ? (sec.label || '辅助') : '',
      secUnit: sec ? (sec.unit || '') : '',
      W: W, H: H, padL: padL, padR: padR, padT: padT, padB: padB,
      yOf: yOf
    };

    return '<div class="macro-chart-wrap" data-chart="'+esc(ind.slug)+'">'+
           legend+
           '<svg class="macro-svg" viewBox="0 0 '+W+' '+H+'" role="img" aria-label="'+esc(ind.name)+' 趋势图">'+
           '<defs><linearGradient id="'+gradId+'" x1="0" y1="0" x2="0" y2="1">'+
           '<stop offset="0%" stop-color="'+color+'" stop-opacity="0.22"/>'+
           '<stop offset="100%" stop-color="'+color+'" stop-opacity="0"/>'+
           '</linearGradient></defs>'+
           grid + baseLine + xTicks +
           '<path d="'+areaD+'" fill="url(#'+gradId+')"/>'+
           '<path d="'+pathD+'" fill="none" stroke="'+color+'" stroke-width="2.2" stroke-linejoin="round" stroke-linecap="round"/>'+
           secPath + dots +
           '<line class="xhair" x1="0" y1="'+padT+'" x2="0" y2="'+(padT+plotH)+'" stroke="var(--muted-soft)" stroke-width="1" stroke-dasharray="3,3" visibility="hidden"/>'+
           '<circle class="hdot-main" cx="0" cy="0" r="4.5" fill="'+color+'" stroke="var(--surface)" stroke-width="2" visibility="hidden"/>'+
           '<circle class="hdot-sec" cx="0" cy="0" r="4" fill="'+secColor+'" stroke="var(--surface)" stroke-width="2" visibility="hidden"/>'+
           '</svg>'+
           '<div class="chart-tip" hidden></div>'+
           '</div>';
  }

  function renderMacroReleaseCalendar(){
    var cal = macroData.release_calendar || {};
    var months = cal.months || [];
    if(!months.length) return '';
    var dailies = cal.daily_indicators || [];
    var dailyHtml = '';
    if(dailies.length){
      dailyHtml = '<div class="macro-cal-daily"><strong>日频指标：</strong>' +
        dailies.map(function(d){
          return '<span class="macro-daily-pill"><span class="macro-daily-dot" style="background:'+esc(d.category_color||'#8b5cf6')+'"></span>'+
                 esc(d.short_name)+' 每个工作日更新</span>';
        }).join('') + '</div>';
    }
    var monthsHtml = months.map(function(m){
      var wds = (m.weekday_headers || ['一','二','三','四','五','六','日']).map(function(w){
        return '<span>'+esc(w)+'</span>';
      }).join('');
      var cells = '';
      (m.weeks || []).forEach(function(wk){
        wk.forEach(function(c){
          if(c.empty){
            cells += '<div class="macro-cal-cell pad" aria-hidden="true"></div>';
            return;
          }
          var evs = c.indicators || [];
          var vis = c.visible_indicators || evs.slice(0, 3);
          var more = c.more_count || Math.max(0, evs.length - vis.length);
          var cls = 'macro-cal-cell' + (evs.length?' has-ev':'') + (c.is_today?' is-today':'') + (c.is_weekend?' is-wknd':'');
          var tags = vis.map(function(ev){
            return '<a class="macro-cal-tag" href="#macro-'+esc(ev.slug)+'" style="background:'+esc(ev.category_color||'#64748b')+'" title="'+esc(ev.name)+'">'+esc(ev.short_name)+'</a>';
          }).join('');
          if(more > 0) tags += '<span class="macro-cal-more">+'+more+'</span>';
          cells += '<div class="'+cls+'"><span class="macro-cal-num">'+c.day+'</span>'+tags+'</div>';
        });
      });
      return '<div><div class="macro-cal-mtitle">'+esc(m.title)+'</div>'+
             '<div class="macro-cal-wd" aria-hidden="true">'+wds+'</div>'+
             '<div class="macro-cal-grid">'+cells+'</div></div>';
    }).join('');
    var openAttr = window.innerWidth > 640 ? ' open' : '';
    return '<details class="macro-cal-box"'+openAttr+'><summary>'+
           '<span class="macro-cal-title">'+ICON_CAL+'<span>宏观数据发布日历（估算）</span></span>'+
           ICON_CHEVRON+'</summary>'+
           dailyHtml +
           '<div class="macro-cal-months">'+monthsHtml+'</div>'+
           '<p class="macro-cal-note">* 日期根据历史发布规律估算，实际发布时间可能因节假日或官方调整而变化；点击指标标签可直接跳至对应卡片。</p>'+
           '</details>';
  }

  function renderMacro(){
    macroChartStore = {};
    var inds = macroData.indicators || [];
    var catOrder = ['增长', '物价', '货币', '就业'];
    var catCounts = {ALL:inds.length};
    inds.forEach(function(it){
      catCounts[it.category] = (catCounts[it.category] || 0) + 1;
    });

    var statDefs = [
      {cat:'ALL',  label:'全部指标', v:catCounts.ALL,      dot:'dot-all'},
      {cat:'增长', label:'增长篇',   v:catCounts['增长']||0, dot:'dot-growth'},
      {cat:'物价', label:'物价篇',   v:catCounts['物价']||0, dot:'dot-price'},
      {cat:'货币', label:'货币篇',   v:catCounts['货币']||0, dot:'dot-money'}
    ];
    document.getElementById('stats').innerHTML = statDefs.map(function(x){
      var on = state.macroCat === x.cat ? ' on' : '';
      return '<button type="button" class="stat-card'+on+'" data-mcat="'+x.cat+'" aria-pressed="'+(state.macroCat===x.cat)+'">'+
             '<div class="stat-k"><span class="stat-dot '+x.dot+'" aria-hidden="true"></span>'+x.label+'</div>'+
             '<div class="stat-v">'+x.v+'</div></button>';
    }).join('');

    var chipDefs = [
      {cat:'ALL',  label:'全部', n:catCounts.ALL},
      {cat:'增长', label:'增长', n:catCounts['增长']||0},
      {cat:'物价', label:'物价', n:catCounts['物价']||0},
      {cat:'货币', label:'货币', n:catCounts['货币']||0}
    ];
    document.getElementById('chips').innerHTML = chipDefs.map(function(x){
      var on = state.macroCat === x.cat ? ' on' : '';
      return '<button type="button" class="chip'+on+'" data-mcat="'+x.cat+'" aria-pressed="'+(state.macroCat===x.cat)+'">'+
             x.label+'<span class="n">'+x.n+'</span></button>';
    }).join('');

    document.getElementById('headlineBox').innerHTML = '';
    document.getElementById('tocSection').hidden = false;
    document.getElementById('tocTitle').textContent = '指标目录';

    var tocHtml = '<li><button type="button" class="toc-link toc-btn'+(state.macroCat==='ALL'?' active':'')+'" data-mcat="ALL">'+
                  '<span>全部指标</span><span class="toc-count">'+inds.length+'</span></button></li>';
    catOrder.forEach(function(cat){
      if(!catCounts[cat]) return;
      var active = state.macroCat === cat ? ' active' : '';
      tocHtml += '<li><button type="button" class="toc-link toc-btn'+active+'" data-mcat="'+cat+'">'+
                 '<span>'+cat+'篇</span><span class="toc-count">'+catCounts[cat]+'</span></button></li>';
    });
    if(inds.length){
      tocHtml += '<li class="toc-sep" aria-hidden="true"></li>';
      inds.forEach(function(it){
        var shortV = it.latest_value_display && it.latest_value_display !== '—' ? it.latest_value_display : '';
        tocHtml += '<li><a class="toc-link" href="#macro-'+esc(it.slug)+'">'+
                   '<span>'+esc(it.short_name)+'</span>'+
                   '<span class="toc-macro-val">'+esc(shortV)+'</span></a></li>';
      });
    }
    document.getElementById('toc').innerHTML = tocHtml;

    var qRaw = state.macroQ.trim();
    var q = qRaw.toLowerCase();
    var filtered = inds.filter(function(it){
      if(state.macroCat !== 'ALL' && it.category !== state.macroCat) return false;
      if(state.macroFreq !== 'ALL' && it.frequency !== state.macroFreq) return false;
      if(!q) return true;
      var hay = (it.name+' '+it.short_name+' '+it.category+' '+it.source_name+' '+(it.analysis_text||'')).toLowerCase();
      return hay.indexOf(q) >= 0;
    });

    var app = document.getElementById('app');
    if(!inds.length){
      app.innerHTML =
        '<div class="empty"><div>当前还没有同步宏观经济指标数据。请在终端运行下方命令：</div>'+
        '<code class="empty-cmd">python -m policy_radar.macro</code></div>';
    } else {
      var html = '';
      if(filtered.length){
        html += '<nav class="macro-mobile-nav" aria-label="指标快捷跳转">' +
          filtered.map(function(it){
            var shortV = it.latest_value_display && it.latest_value_display !== '—' ? it.latest_value_display : '';
            return '<a class="macro-mnav-pill" href="#macro-'+esc(it.slug)+'">'+
                   '<span>'+esc(it.short_name)+'</span>'+
                   (shortV ? '<span class="macro-mnav-val">'+esc(shortV)+'</span>' : '')+
                   '</a>';
          }).join('') + '</nav>';
      }
      if(!qRaw && state.macroFreq === 'ALL' && state.macroCat === 'ALL'){
        html += renderMacroReleaseCalendar();
      }
      if(!filtered.length){
        html += '<div class="empty">当前筛选条件下没有匹配的宏观经济指标。</div>';
      } else {
        var buckets = {};
        filtered.forEach(function(it){
          if(!buckets[it.category]) buckets[it.category] = [];
          buckets[it.category].push(it);
        });
        catOrder.concat(Object.keys(buckets).filter(function(c){ return catOrder.indexOf(c) < 0; })).forEach(function(cat){
          var list = buckets[cat];
          if(!list || !list.length) return;
          var barColor = list[0].category_color || '#3b82f6';
          html += '<section class="macro-group">'+
                  '<div class="macro-group-h">'+
                  '<span class="macro-group-bar" style="background:'+esc(barColor)+'" aria-hidden="true"></span>'+
                  '<span class="macro-group-title">'+esc(cat)+'篇</span>'+
                  '<span class="day-rule" aria-hidden="true"></span>'+
                  '<span class="day-meta">'+list.length+' 项</span></div>';
          var macroGenDate = String(macroData.generated_at || D.generated || '').slice(0, 10);
          list.forEach(function(it){
            var cColor = it.category_color || '#3b82f6';
            var updDate = it.updated_date || String(it.latest_release_date || '').slice(0, 10) || String(it.latest_created_at || '').slice(0, 10);
            var isFresh = !!(updDate && macroGenDate && updDate === macroGenDate);
            var updHtml = '<span class="macro-upd">更新日期：' + esc(updDate || '—') + '</span>' +
                          (isFresh ? '<span class="macro-fresh-pill">今日更新</span>' : '');
            var dDir = it.delta_dir || 'flat';
            var deltaHtml = it.delta_display
              ? '<div class="macro-delta '+esc(dDir)+'">'+esc(it.delta_arrow)+' '+esc(it.delta_display)+' 较上期</div>'
              : '';
            var secHtml = it.secondary_text
              ? '<div class="macro-sec">'+esc(it.secondary_text)+'</div>'
              : '';
            var chartHtml = buildMacroChartSvg(it);
            var aiHtml = it.analysis_text
              ? '<div class="macro-ai-box"><div class="macro-ai-kicker">'+ICON_SPARK+'<span>AI 指标解读</span></div>'+
                '<p>'+highlight(it.analysis_text, qRaw)+'</p></div>'
              : '';
            html += '<article class="card macro-card" id="macro-'+esc(it.slug)+'">'+
                    '<div class="macro-card-top">'+
                    '<div class="macro-head-left">'+
                    '<div class="macro-title-row"><h3>'+highlight(it.name, qRaw)+'</h3>'+
                    '<span class="macro-cat-pill" style="background:'+esc(cColor)+'1A;color:'+esc(cColor)+';border:1px solid '+esc(cColor)+'40">'+esc(it.category)+'</span></div>'+
                    '<div class="macro-period"><span>数据期：'+esc(it.latest_date||'—')+'</span>'+
                    '<span class="macro-period-sep" aria-hidden="true">·</span>'+
                    '<span>频率：'+esc(it.frequency_zh||'')+'</span>'+
                    '<span class="macro-period-sep" aria-hidden="true">·</span>'+
                    updHtml+'</div>'+
                    '</div>'+
                    '<div class="macro-val-box">'+
                    '<div class="macro-val">'+esc(it.latest_value_display||'—')+'<span class="macro-unit">'+esc(it.unit||'')+'</span></div>'+
                    '<div class="macro-vtype">'+esc(it.value_type_label||'')+'</div>'+
                    secHtml + deltaHtml +
                    '</div></div>'+
                    chartHtml + aiHtml +
                    '<div class="meta"><span class="meta-src">数据来源：'+esc(it.source_name||'')+'</span>'+
                    '<a class="src" href="'+esc(it.source_url||'#')+'" target="_blank" rel="noopener">查看官方页面 '+ICON_EXT+'</a>'+
                    '</div></article>';
          });
          html += '</section>';
        });
      }

      var unavail = macroData.unavailable_notes || {};
      var uKeys = Object.keys(unavail);
      if(uKeys.length && !qRaw && state.macroCat === 'ALL' && state.macroFreq === 'ALL'){
        html += '<div class="macro-unavail"><div class="macro-unavail-title">暂不可用指标说明</div><ul>' +
                uKeys.map(function(k){ return '<li>'+esc(unavail[k])+'</li>'; }).join('') +
                '</ul></div>';
      }
      app.innerHTML = html;
    }

    var isFiltered = (state.macroCat !== 'ALL' || state.macroFreq !== 'ALL' || !!qRaw);
    document.getElementById('resultBar').innerHTML = isFiltered
      ? '<span>匹配到 <strong>'+filtered.length+'</strong> 项指标</span>'+
        '<button type="button" class="reset-link" id="resetBtn">重置筛选</button>'
      : '<span>覆盖 '+inds.length+' 项中国核心宏观指标 · 离线 SVG 交互趋势图（悬停可查看数值）</span>';

    document.getElementById('sub').textContent =
      '更新于 ' + (macroData.generated_at || D.generated) + ' · 宏观指标 ' + inds.length + ' 项';
    document.getElementById('foot').textContent =
      '数据源自 AKShare 官方渠道汇总 · 仅在指标发布新数据时调用大模型解读 · 本地离线单文件';
    qInput.value = state.macroQ;
    qInput.placeholder = '搜索指标名称、分类、解读…';
    document.getElementById('qClear').classList.toggle('show', !!state.macroQ);
  }

  function render(){
    renderViewTabs();
    rebuildSelectOptions();
    var isMacro = state.view === 'macro';
    var sidebarCal = document.getElementById('calSidebar');
    var toggleBtn = document.getElementById('calToggleBtn');
    var drawer = document.getElementById('calDrawer');
    if(sidebarCal) sidebarCal.hidden = isMacro;
    if(toggleBtn) toggleBtn.hidden = isMacro;
    if(drawer && isMacro) drawer.hidden = true;
    if(isMacro){
      renderMacro();
      return;
    }
    var dayMap = buildDayIndex();
    renderCalendars(dayMap);
    if(state.view === 'stocks'){
      renderStocks();
      return;
    }
    document.getElementById('tocSection').hidden = true;
    qInput.value = state.q;
    qInput.placeholder = '搜索标题、正文…（按 / 聚焦）';
    renderStatsAndChips(computePolicyCounts(state.date));
    renderHeadline();

    var app = document.getElementById('app');
    var qRaw = state.q.trim();
    var q = qRaw.toLowerCase();
    var html = '', total = 0, dayVisible = 0;

    D.days.forEach(function(day){
      if(state.date && day.date !== state.date) return;
      var items = day.items.filter(function(it){
        if(state.g !== 'ALL' && it.grade !== state.g) return false;
        if(state.src !== 'ALL' && it.source !== state.src) return false;
        if(!q) return true;
        var hay = (it.title+' '+it.source+' '+(it.topic||'')+' '+(it.reason||'')+' '+(it.doc_no||'')+' '+(it.brief||'')+' '+(it.body||'')).toLowerCase();
        return hay.indexOf(q) >= 0;
      });
      if(!items.length) return;
      total += items.length;
      dayVisible += 1;

      var secId = 'day-' + day.date.replace(/[^0-9a-zA-Z]/g, '');
      html += '<section class="day" id="'+secId+'">';
      html += '<div class="day-h"><span class="day-label">'+esc(mmdd(day.date))+
              '<span class="day-wd">'+esc(wd(day.date))+'</span></span>'+
              '<span class="day-rule" aria-hidden="true"></span>'+
              '<span class="day-meta">'+items.length+' 条</span></div>';

      items.forEach(function(it){
        var cls = 'card grade-' + esc(it.grade);
        var badge = '<span class="badge b-'+esc(it.grade)+'">'+esc(it.grade)+' 级</span>';
        var topicBadge = (it.topic && it.topic !== '其他')
          ? '<span class="topic-pill">'+esc(it.topic)+'</span>'
          : '';
        var reasonHtml = (it.grade !== 'S' && it.reason)
          ? '<div class="grade-reason"><span class="grade-reason-label">摘要：</span>'+highlight(it.reason, qRaw)+'</div>'
          : '';
        var tagChip = it.source_tags
          ? '<span class="meta-tag">'+esc(String(it.source_tags).split(',').join(' · '))+'</span>'
          : '';
        var url = esc(it.url);
        var meta = '<div class="meta">'+
                   '<span>'+esc(it.published_at||'')+'</span>'+
                   '<span class="meta-src">'+esc(it.source)+'</span>'+
                   tagChip+
                   (it.doc_no ? '<span class="meta-doc">'+esc(it.doc_no)+'</span>' : '')+
                   '<a class="src" href="'+url+'" target="_blank" rel="noopener">打开原文 '+ICON_EXT+'</a>'+
                   '</div>';

        if(it.grade === 'S' && it.brief){
          var raw = String(it.body||'').trim();
          var rawBlock = raw
            ? '<details class="raw"><summary>'+ICON_DOC+' 查看原文（'+raw.length+' 字）</summary>'+
              '<div class="body">'+paras(raw, qRaw)+'</div></details>'
            : '';
          html += '<details class="'+cls+'" open><summary><h3>'+badge+topicBadge+highlight(it.title, qRaw)+'</h3>'+ICON_CHEVRON+'</summary>'+
                  '<div class="section-bar">'+
                  '<span class="kind kind-ai">'+ICON_SPARK+' AI 政策解读</span>'+
                  '<button type="button" class="copy-btn" data-copy="'+esc(it.id)+'">'+ICON_COPY+'<span>复制解读</span></button>'+
                  '</div>'+
                  '<div class="body">'+paras(it.brief, qRaw)+'</div>'+
                  rawBlock + meta + '</details>';
        } else {
          var label = it.trust === 'media' ? '媒体快讯' : '官方原文';
          var bodyHtml = bodyBlock(it, qRaw);
          html += '<article class="'+cls+'"><h3>'+badge+topicBadge+highlight(it.title, qRaw)+'</h3>'+
                  reasonHtml+
                  (bodyHtml ? '<div class="section-bar"><span class="kind">'+label+'</span></div>' + bodyHtml : '')+
                  meta+'</article>';
        }
      });
      html += '</section>';
    });

    app.innerHTML = html || '<div class="empty">当前筛选条件下没有匹配的政策条目。</div>';

    var otherFiltered = (state.g !== 'ALL' || state.src !== 'ALL' || !!qRaw);
    if(state.date){
      document.getElementById('resultBar').innerHTML =
        '<span>正在查看 <strong>'+esc(state.date)+'</strong>（'+esc(wd(state.date))+'）· 共 <strong>'+total+'</strong> 条</span>'+
        '<span class="result-actions"><button type="button" class="reset-link" id="clearDateBtn">查看全部日期</button>'+
        (otherFiltered ? '<button type="button" class="reset-link" id="resetBtn">重置筛选</button>' : '')+
        '</span>';
    } else {
      document.getElementById('resultBar').innerHTML = otherFiltered
        ? '<span>匹配到 <strong>'+total+'</strong> 条（共 '+dayVisible+' 天）</span>'+
          '<button type="button" class="reset-link" id="resetBtn">重置筛选</button>'
        : '<span>按发布日期倒序展示 · 窗口 '+D.days_count+' 天共 '+D.total+' 条</span>';
    }

    document.getElementById('sub').textContent =
      '更新于 ' + D.generated + ' · 共 ' + D.total + ' 条 · 回看 ' + D.days_count + ' 天';
    document.getElementById('foot').textContent =
      'S 级展示 AI 政策解读与原文对照 · A/B 级展示快讯与原文摘要 · 本地离线单文件';
    document.getElementById('qClear').classList.toggle('show', !!state.q);
  }

  function updateActiveToc(){
    var links = document.querySelectorAll('.toc-link[data-sec]');
    if(!links.length) return;
    var activeId = links[0].getAttribute('data-sec');
    for(var i=0;i<links.length;i++){
      var sec = document.getElementById(links[i].getAttribute('data-sec'));
      if(sec && sec.getBoundingClientRect().top <= 130){
        activeId = links[i].getAttribute('data-sec');
      }
    }
    links.forEach(function(a){
      a.classList.toggle('active', a.getAttribute('data-sec') === activeId);
    });
  }

  document.getElementById('themeBtn').addEventListener('click', function(){
    var cur = document.documentElement.getAttribute('data-theme');
    setTheme(cur === 'dark' ? 'light' : 'dark');
  });

  function onCalendarClick(e){
    var dateBtn = e.target.closest('[data-cal-date]');
    if(dateBtn){
      var d = dateBtn.getAttribute('data-cal-date');
      state.date = (state.date === d ? null : d);
      if(state.date && window.innerWidth <= 1060){
        state.calOpen = false;
      }
      render();
      if(window.scrollY > 240){
        window.scrollTo({top:0, behavior:'smooth'});
      }
      return;
    }
    var navBtn = e.target.closest('[data-cal-nav]');
    if(navBtn && !navBtn.disabled){
      var delta = parseInt(navBtn.getAttribute('data-cal-nav'), 10);
      state.calMonth = shiftMonth(state.calMonth || todayStr.slice(0,7), delta);
      renderCalendars(buildDayIndex());
      return;
    }
    var actBtn = e.target.closest('[data-cal-action]');
    if(actBtn){
      var act = actBtn.getAttribute('data-cal-action');
      if(act === 'all'){
        state.date = null;
        if(window.innerWidth <= 1060) state.calOpen = false;
        render();
      } else if(act === 'latest'){
        var dates = Object.keys(buildDayIndex()).sort();
        state.calMonth = dates.length ? dates[dates.length - 1].slice(0,7) : todayStr.slice(0,7);
        renderCalendars(buildDayIndex());
      }
    }
  }
  document.getElementById('calSidebar').addEventListener('click', onCalendarClick);
  document.getElementById('calDrawer').addEventListener('click', onCalendarClick);
  document.getElementById('calToggleBtn').addEventListener('click', function(){
    state.calOpen = !state.calOpen;
    renderCalendars(buildDayIndex());
  });

  document.getElementById('viewTabs').addEventListener('click', function(e){
    var btn = e.target.closest('[data-view]');
    if(!btn) return;
    var next = btn.getAttribute('data-view');
    if(next && next !== state.view){
      state.view = next;
      if(next === 'macro'){
        state.calOpen = false;
      } else {
        var targetMap = buildDayIndex();
        if(state.date && !targetMap[state.date]) state.date = null;
        var tDates = Object.keys(targetMap).sort();
        if(tDates.length){
          var minM = tDates[0].slice(0,7), maxM = tDates[tDates.length - 1].slice(0,7);
          if(!state.calMonth || state.calMonth < minM || state.calMonth > maxM){
            state.calMonth = state.date ? state.date.slice(0,7) : maxM;
          }
        }
      }
      try{ history.replaceState(null, '', '#' + next); }catch(err){}
      render();
    }
  });

  function onStatOrChipClick(e){
    if(state.view === 'macro'){
      var mb = e.target.closest('[data-mcat]');
      if(!mb) return;
      state.macroCat = mb.getAttribute('data-mcat');
      render();
      return;
    }
    if(state.view === 'stocks'){
      var cb = e.target.closest('[data-cat]');
      if(!cb) return;
      state.stockCat = cb.getAttribute('data-cat');
      render();
      return;
    }
    var b = e.target.closest('[data-g]');
    if(!b) return;
    state.g = b.getAttribute('data-g');
    render();
  }
  document.getElementById('stats').addEventListener('click', onStatOrChipClick);
  document.getElementById('chips').addEventListener('click', onStatOrChipClick);

  document.getElementById('toc').addEventListener('click', function(e){
    if(state.view === 'macro'){
      var mb = e.target.closest('[data-mcat]');
      if(!mb) return;
      state.macroCat = mb.getAttribute('data-mcat');
      render();
      return;
    }
    var btn = e.target.closest('[data-code]');
    if(!btn || state.view !== 'stocks') return;
    state.stockCode = btn.getAttribute('data-code');
    render();
  });

  srcSel.addEventListener('change', function(e){
    if(state.view === 'macro'){
      state.macroFreq = e.target.value;
    } else if(state.view === 'stocks'){
      state.stockCode = e.target.value;
    } else {
      state.src = e.target.value;
    }
    render();
  });

  qInput.addEventListener('input', function(e){
    if(state.view === 'macro'){
      state.macroQ = e.target.value;
    } else if(state.view === 'stocks'){
      state.stockQ = e.target.value;
    } else {
      state.q = e.target.value;
    }
    render();
  });
  document.getElementById('qClear').addEventListener('click', function(){
    if(state.view === 'macro'){
      state.macroQ = '';
    } else if(state.view === 'stocks'){
      state.stockQ = '';
    } else {
      state.q = '';
    }
    qInput.value = '';
    qInput.focus();
    render();
  });

  document.getElementById('resultBar').addEventListener('click', function(e){
    if(e.target && e.target.id === 'clearDateBtn'){
      state.date = null;
      render();
      return;
    }
    if(e.target && e.target.id === 'resetBtn'){
      state.date = null;
      if(state.view === 'macro'){
        state.macroCat = 'ALL';
        state.macroFreq = 'ALL';
        state.macroQ = '';
      } else if(state.view === 'stocks'){
        state.stockCode = 'ALL';
        state.stockCat = 'ALL';
        state.stockQ = '';
      } else {
        state.g = 'ALL';
        state.src = 'ALL';
        state.q = '';
      }
      qInput.value = '';
      srcSel.value = 'ALL';
      render();
    }
  });

  document.getElementById('app').addEventListener('click', function(e){
    var toggle = e.target.closest('.body-toggle');
    if(toggle){
      var box = toggle.closest('.body-collapsible');
      if(box){
        var preview = box.querySelector('.body-preview');
        var full = box.querySelector('.body-full');
        var expanded = toggle.getAttribute('aria-expanded') === 'true';
        var next = !expanded;
        if(preview) preview.hidden = next;
        if(full) full.hidden = !next;
        toggle.setAttribute('aria-expanded', next ? 'true' : 'false');
        var len = toggle.getAttribute('data-len') || '';
        toggle.textContent = next ? '收起全文' : ('展开全文（共 ' + len + ' 字）');
      }
      return;
    }
    var pill = e.target.closest('.stock-pill[data-code]');
    if(pill && state.view === 'stocks'){
      var code = pill.getAttribute('data-code');
      state.stockCode = (state.stockCode === code ? 'ALL' : code);
      render();
      return;
    }
    var btn = e.target.closest('.copy-btn');
    if(!btn) return;
    var text = briefMap[btn.getAttribute('data-copy')] || '';
    if(!text) return;
    var done = function(){
      var span = btn.querySelector('span');
      if(span){
        span.textContent = '已复制';
        setTimeout(function(){ span.textContent = '复制解读'; }, 1600);
      }
    };
    if(navigator.clipboard && navigator.clipboard.writeText){
      navigator.clipboard.writeText(text).then(done).catch(done);
    } else {
      var ta = document.createElement('textarea');
      ta.value = text;
      document.body.appendChild(ta);
      ta.select();
      try{ document.execCommand('copy'); }catch(err){}
      document.body.removeChild(ta);
      done();
    }
  });

  function handleChartPointer(e){
    var wrap = e.target.closest ? e.target.closest('.macro-chart-wrap[data-chart]') : null;
    if(!wrap) return;
    var cfg = macroChartStore[wrap.getAttribute('data-chart')];
    if(!cfg || !cfg.pts.length) return;
    var svg = wrap.querySelector('.macro-svg');
    if(!svg) return;
    var rect = svg.getBoundingClientRect();
    if(rect.width <= 0) return;
    var clientX = (e.touches && e.touches.length) ? e.touches[0].clientX : e.clientX;
    var relX = ((clientX - rect.left) / rect.width) * cfg.W;
    var best = cfg.pts[0], bestDist = Infinity;
    for(var i = 0; i < cfg.pts.length; i++){
      var dist = Math.abs(cfg.pts[i].x - relX);
      if(dist < bestDist){ bestDist = dist; best = cfg.pts[i]; }
    }
    var xhair = svg.querySelector('.xhair');
    var dm = svg.querySelector('.hdot-main');
    var ds = svg.querySelector('.hdot-sec');
    if(xhair){
      xhair.setAttribute('x1', best.x.toFixed(1));
      xhair.setAttribute('x2', best.x.toFixed(1));
      xhair.setAttribute('visibility', 'visible');
    }
    if(dm){
      dm.setAttribute('cx', best.x.toFixed(1));
      dm.setAttribute('cy', best.y.toFixed(1));
      dm.setAttribute('visibility', 'visible');
    }
    if(ds){
      if(best.sv !== null){
        ds.setAttribute('cx', best.x.toFixed(1));
        ds.setAttribute('cy', cfg.yOf(best.sv).toFixed(1));
        ds.setAttribute('visibility', 'visible');
      } else {
        ds.setAttribute('visibility', 'hidden');
      }
    }
    var tip = wrap.querySelector('.chart-tip');
    if(tip){
      var rows = '<div class="chart-tip-date">'+esc(best.date)+'</div>'+
                 '<div class="chart-tip-row"><span class="chart-tip-dot" style="background:'+esc(cfg.color)+'"></span>'+
                 esc(cfg.label)+'：'+esc(fmtNum(best.v))+' '+esc(cfg.unit)+'</div>';
      if(best.sv !== null){
        rows += '<div class="chart-tip-row"><span class="chart-tip-dot" style="background:'+esc(cfg.secColor)+'"></span>'+
                esc(cfg.secLabel)+'：'+esc(fmtNum(best.sv))+' '+esc(cfg.secUnit)+'</div>';
      }
      tip.innerHTML = rows;
      tip.hidden = false;
      var pct = best.x / cfg.W;
      if(pct > 0.62){
        tip.style.left = 'auto';
        tip.style.right = Math.max(8, (1 - pct) * rect.width + 12) + 'px';
      } else {
        tip.style.right = 'auto';
        tip.style.left = Math.max(8, pct * rect.width + 12) + 'px';
      }
    }
  }
  function clearChartHover(wrap){
    if(!wrap) return;
    var svg = wrap.querySelector('.macro-svg');
    if(svg){
      ['.xhair','.hdot-main','.hdot-sec'].forEach(function(sel){
        var el = svg.querySelector(sel);
        if(el) el.setAttribute('visibility', 'hidden');
      });
    }
    var tip = wrap.querySelector('.chart-tip');
    if(tip) tip.hidden = true;
  }
  var appEl = document.getElementById('app');
  appEl.addEventListener('mousemove', handleChartPointer);
  appEl.addEventListener('touchstart', handleChartPointer, {passive:true});
  appEl.addEventListener('touchmove', handleChartPointer, {passive:true});
  document.addEventListener('touchstart', function(e){
    if(e.target.closest && e.target.closest('.macro-chart-wrap[data-chart]')) return;
    var wraps = appEl.querySelectorAll('.macro-chart-wrap');
    for(var i = 0; i < wraps.length; i++) clearChartHover(wraps[i]);
  }, {passive:true});
  appEl.addEventListener('mouseleave', function(){
    var wraps = appEl.querySelectorAll('.macro-chart-wrap');
    for(var i = 0; i < wraps.length; i++) clearChartHover(wraps[i]);
  });
  appEl.addEventListener('mouseout', function(e){
    var wrap = e.target.closest ? e.target.closest('.macro-chart-wrap') : null;
    if(!wrap) return;
    var rel = e.relatedTarget;
    if(!rel || !wrap.contains(rel)) clearChartHover(wrap);
  });
  var lastCompact = window.innerWidth <= 600;
  var resizeTimer = null;
  window.addEventListener('resize', function(){
    if(resizeTimer) clearTimeout(resizeTimer);
    resizeTimer = setTimeout(function(){
      var nowCompact = window.innerWidth <= 600;
      if(nowCompact !== lastCompact){
        lastCompact = nowCompact;
        if(state.view === 'macro') renderMacro();
      }
    }, 150);
  });

  document.addEventListener('keydown', function(e){
    if(e.key === '/' && document.activeElement !== qInput &&
       !/INPUT|TEXTAREA|SELECT/.test((document.activeElement||{}).tagName||'')){
      e.preventDefault();
      qInput.focus();
    } else if(e.key === 'Escape' && document.activeElement === qInput){
      if(qInput.value){
        if(state.view === 'macro') state.macroQ = '';
        else if(state.view === 'stocks') state.stockQ = '';
        else state.q = '';
        qInput.value = '';
        render();
      } else {
        qInput.blur();
      }
    }
  });

  var controls = document.getElementById('controls');
  var topBtn = document.getElementById('topBtn');
  var ticking = false;
  window.addEventListener('scroll', function(){
    if(ticking) return;
    ticking = true;
    window.requestAnimationFrame(function(){
      var rect = controls.getBoundingClientRect();
      controls.classList.toggle('stuck', rect.top <= 1);
      topBtn.classList.toggle('show', window.scrollY > 360);
      updateActiveToc();
      ticking = false;
    });
  }, {passive:true});

  topBtn.addEventListener('click', function(){
    window.scrollTo({top:0, behavior:'smooth'});
  });

  render();
})();
</script>
</body>
</html>
"""


def build(days: int = 30) -> Path:
    conn = store.connect()
    today = date.today()
    cutoff = (today - timedelta(days=days)).isoformat()
    rows = store.items_between(conn, cutoff, today.isoformat())
    briefs = store.briefs_for(conn, BRIEF_VERSION)

    buckets: dict[str, list] = {}
    visible_count = 0
    for r in rows:
        grade_val = r["grade"] or "B"
        if grade_val == "D":
            continue
        visible_count += 1
        key = (r["published_at"] or "")[:10] or "未知"
        body = (r["body"] or "").strip()
        if len(body) > 4000:
            body = body[:4000] + "……（完整内容见原文）"
        buckets.setdefault(key, []).append({
            "id": r["id"],
            "title": r["title"],
            "url": r["url"],
            "source": r["source_name"],
            "published_at": r["published_at"],
            "doc_no": r["doc_no"],
            "grade": grade_val,
            "trust": r["trust"] or "official",
            "topic": (r["topic"] or "").strip(),
            "reason": (r["grade_reason"] or "").strip(),
            "source_tags": (r["source_tags"] or "").strip(),
            "importance": int(r["importance"] or 0),
            "body": body,
            "brief": briefs.get(r["id"], "") if grade_val == "S" else "",
        })

    out_days = []
    for key in sorted(buckets, reverse=True):
        items = buckets[key]
        order = {"S": 0, "A": 1, "B": 2}
        items.sort(key=lambda x: (order.get(x["grade"], 3), x["published_at"] or ""))
        out_days.append({"date": key, "items": items})

    stock_cutoff = (today - timedelta(days=max(days, 30))).isoformat()
    watchlist_rows = store.list_watchlist(conn, active_only=True)
    stock_rows = store.stock_items_between(conn, stock_cutoff, today.isoformat())

    from .macro import store as macro_store
    if config.MACRO_DB_PATH.exists():
        mconn = macro_store.connect()
        try:
            macro_snapshot = macro_store.export_snapshot(mconn)
        finally:
            mconn.close()
    else:
        macro_snapshot = macro_store.empty_snapshot()

    headline_date, latest_headline = store.get_latest_digest_entry(conn)
    data = {
        "generated": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "total": visible_count,
        "days_count": days,
        "headline": latest_headline,
        "headline_date": headline_date,
        "digests": store.digests_between(conn, cutoff, today.isoformat()),
        "days": out_days,
        "macro": macro_snapshot,
        "stocks": {
            "watchlist": [
                {
                    "code": w["code"],
                    "name": w["name"],
                    "exchange": w["exchange"],
                    "note": w["note"] or "",
                    "added_at": w["added_at"],
                }
                for w in watchlist_rows
            ],
            "items": [
                {
                    "id": s["id"],
                    "code": s["code"],
                    "stock_name": s["stock_name"],
                    "exchange": s["exchange"],
                    "item_type": s["item_type"],
                    "category": s["category"],
                    "is_important": bool(s["is_important"]),
                    "source_name": s["source_name"],
                    "title": s["title"],
                    "summary": s["summary"] or "",
                    "url": s["url"],
                    "published_at": s["published_at"] or "",
                }
                for s in stock_rows
            ],
        },
    }
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(HTML.replace("__DATA__", payload), encoding="utf-8")
    return OUT


def main() -> int:
    ap = argparse.ArgumentParser(description="政策雷达 · 生成静态网页")
    ap.add_argument("--days", type=int, default=30)
    args = ap.parse_args()
    path = build(args.days)
    print(f"已生成 {path}  （{path.stat().st_size // 1024} KB）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
