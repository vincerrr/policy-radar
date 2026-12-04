# -*- coding: utf-8 -*-
"""看最近入库条目的正文字质，重点检查三个新源。"""
from __future__ import annotations

import sys

sys.stdout.reconfigure(encoding="utf-8")

from policy_radar import store  # noqa: E402

conn = store.connect()
rows = conn.execute(
    "select * from news_items order by first_seen desc, id desc limit 30").fetchall()

for r in rows:
    body = (r["body"] or "").replace("\n", " ")
    print(f"[{r['grade'] or '—'}] {r['source_id']:<12} {len(body):>5}字  {r['title'][:30]}")
    print(f"      {body[:70]}")
