# -*- coding: utf-8 -*-
"""清理实测证明是噪音的源：发改委新闻发布、财政部财政新闻。

只删这两类 source_id 的条目，其它不动；原始快照保留。
"""
from __future__ import annotations

import sys

sys.stdout.reconfigure(encoding="utf-8")

from policy_radar import store  # noqa: E402

NOISE = ("ndrc_news", "mof_news")

conn = store.connect()
for sid in NOISE:
    n = conn.execute("select count(*) from news_items where source_id = ?",
                     (sid,)).fetchone()[0]
    print(f"{sid}: 待删 {n} 条")

conn.execute(
    f"delete from news_items where source_id in ({','.join('?' * len(NOISE))})", NOISE)
conn.commit()

left = conn.execute("select count(*) from news_items").fetchone()[0]
print(f"删除完成，剩 {left} 条")
for row in conn.execute(
        "select source_id, count(*) from news_items group by 1 order by 2 desc"):
    print(f"  {row[0]:<12} {row[1]}")
