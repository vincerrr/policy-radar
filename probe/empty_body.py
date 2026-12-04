# -*- coding: utf-8 -*-
"""诊断：为什么有些条目正文是空的。"""
from __future__ import annotations

import sys

sys.stdout.reconfigure(encoding="utf-8")

from policy_radar import store  # noqa: E402

conn = store.connect()
rows = conn.execute("select * from news_items").fetchall()
empty = [r for r in rows if not (r["body"] or "").strip()]
print(f"总 {len(rows)} 条，空正文 {len(empty)} 条")
for r in empty[:12]:
    print(f"  id={r['id']:<4} {r['source_id']:<12} body_fetched_at={r['body_fetched_at']} "
          f"{(r['title'] or '')[:28]}")
    print(f"       {r['url'][:90]}")
