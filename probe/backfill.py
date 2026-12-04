# -*- coding: utf-8 -*-
"""回填历史条目并按天分级（不调模型），用于把网页填满。"""
from __future__ import annotations

import sys
from collections import defaultdict
from datetime import date, timedelta

sys.stdout.reconfigure(encoding="utf-8")

from policy_radar import daily, store  # noqa: E402
from policy_radar.grade import cap as grade_items  # noqa: E402

DAYS = 60
conn = store.connect()
today = date.today()
cutoff = (today - timedelta(days=DAYS)).isoformat()

daily.collect(conn, DAYS)

rows = store.items_between(conn, cutoff, today.isoformat())
by_day: dict[str, list] = defaultdict(list)
for r in rows:
    by_day[(r["published_at"] or "未知")[:10]].append(r)

n_s = n_all = 0
for day, items in sorted(by_day.items()):
    for it, g in grade_items(items):
        store.set_grade(conn, it["id"], g)
        n_all += 1
        n_s += g == "S"

print(f"\n回填完成：{n_all} 条，跨 {len(by_day)} 天，S 级 {n_s} 条")
