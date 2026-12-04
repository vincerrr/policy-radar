# -*- coding: utf-8 -*-
"""当前状态快照：库里有什么、站点什么样。"""
from __future__ import annotations

import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

from policy_radar import store  # noqa: E402

conn = store.connect()
rows = store.items_between(conn, "2000-01-01", "2100-01-01")
print(f"条目总数: {len(rows)}")
print("分级:", dict(Counter(r["grade"] or "未分级" for r in rows)))
print("有正文:", sum(1 for r in rows if r["body"]), "/ 无正文:", sum(1 for r in rows if not r["body"]))

days = sorted({(r["published_at"] or "")[:10] for r in rows if r["published_at"]})
if days:
    print(f"日期跨度: {days[0]} → {days[-1]}（{len(days)} 天）")

print("\n解读记录:")
for row in conn.execute("select prompt_version, count(*) from analyses group by 1"):
    print(f"  {row[0]}: {row[1]} 条")

print("一句话判断:", conn.execute("select count(*) from daily_digests").fetchone()[0], "条")
print("原始快照:", conn.execute("select count(*) from raw_documents").fetchone()[0], "份")

site = Path("site/index.html")
if site.exists():
    kb = site.stat().st_size // 1024
    ts = datetime.fromtimestamp(site.stat().st_mtime).strftime("%m-%d %H:%M")
    print(f"\n网页: {kb} KB，更新于 {ts}")
else:
    print("\n网页: 未生成")

arch = Path("archive")
briefs = sorted(arch.glob("*/brief.md")) if arch.exists() else []
evts = sorted(arch.glob("*/evt/*.md")) if arch.exists() else []
print(f"归档: {len(briefs)} 份日报，{len(evts)} 份单条解读")
