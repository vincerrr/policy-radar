# -*- coding: utf-8 -*-
"""估算：见闻直播拉 100 条，政策过滤后剩多少、都是什么。"""
from __future__ import annotations

import sys
from datetime import datetime

import httpx

sys.stdout.reconfigure(encoding="utf-8")

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")

# 机构词 + 动作词，两个都命中才算政策
ORG = ("国务院", "国常会", "部委", "央行", "人民银行", "证监会", "财政部", "发改委",
       "工信部", "商务部", "税务总局", "金融监管总局", "住建部", "市场监管总局",
       "外汇局", "统计局", "政治局", "中央经济工作会议")
ACT = ("印发", "发布", "出台", "通知", "意见", "办法", "规划", "方案", "批复",
       "公告", "决定", "规定", "条例", "细则", "指引", "试点", "降准", "降息",
       "关税", "补贴", "监管", "备案", "审批", "改革")


def hit(text: str) -> bool:
    return any(w in text for w in ORG) and any(w in text for w in ACT)


for channel in ("global-channel", "a-stock-channel"):
    url = (f"https://api-one.wallstcn.com/apiv1/content/lives"
           f"?channel={channel}&limit=100")
    r = httpx.get(url, headers={"User-Agent": UA}, timeout=25)
    items = r.json()["data"]["items"]
    times = [it.get("display_time") for it in items if it.get("display_time")]
    span = ""
    if times:
        lo = datetime.fromtimestamp(min(times)).strftime("%m-%d %H:%M")
        hi = datetime.fromtimestamp(max(times)).strftime("%m-%d %H:%M")
        span = f"{lo} → {hi}"

    print(f"\n=== {channel}  共 {len(items)} 条  跨度 {span}")
    picks = [it for it in items if hit(it.get("content_text") or "")]
    print(f"    机构+动作 双命中: {len(picks)} 条")
    for it in picks[:8]:
        t = datetime.fromtimestamp(it["display_time"]).strftime("%m-%d %H:%M")
        print(f"    · {t} {(it.get('content_text') or '')[:62]}")
