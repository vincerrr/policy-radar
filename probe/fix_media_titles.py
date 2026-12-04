# -*- coding: utf-8 -*-
"""把已入库的媒体标题按新规则（不截断）重写一遍。"""
from __future__ import annotations

import sys

sys.stdout.reconfigure(encoding="utf-8")

from policy_radar import store  # noqa: E402
from policy_radar.sources import WscnLive  # noqa: E402

conn = store.connect()
src = WscnLive()
rows = conn.execute(
    "select id, title, body from news_items where source_id = 'wscn_live'").fetchall()

changed = 0
for r in rows:
    new = src._title(r["body"] or r["title"])
    if new and new != r["title"]:
        conn.execute("update news_items set title = ? where id = ?", (new, r["id"]))
        changed += 1
conn.commit()

print(f"共 {len(rows)} 条，更新 {changed} 条")
for r in conn.execute(
        "select title, length(title) n from news_items where source_id='wscn_live' "
        "order by id desc limit 3"):
    print(f"  {r['n']}字: {r['title'][:70]}")
