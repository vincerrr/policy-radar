# -*- coding: utf-8 -*-
"""估算：给新闻类源加"政策关键词"过滤后，还能剩多少条。"""
from __future__ import annotations

import sys

sys.stdout.reconfigure(encoding="utf-8")

from policy_radar import store  # noqa: E402

WORDS = ("通知", "意见", "办法", "规定", "条例", "规划", "方案", "批复", "公告",
         "决定", "细则", "指引", "规则", "政策", "试点", "措施", "标准", "修订")

conn = store.connect()
for sid in ("pbc_news", "ndrc_news", "mof_news"):
    rows = conn.execute(
        "select title from news_items where source_id = ?", (sid,)).fetchall()
    kept = [r["title"] for r in rows if any(w in r["title"] for w in WORDS)]
    print(f"\n{sid}: {len(rows)} 条 → 过滤后 {len(kept)} 条")
    for t in kept:
        print(f"   ✓ {t[:52]}")
