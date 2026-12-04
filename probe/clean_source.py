# -*- coding: utf-8 -*-
"""清掉某个源的条目，用于改了过滤规则后重采。用法：python probe/clean_source.py wscn_live"""
from __future__ import annotations

import sys

sys.stdout.reconfigure(encoding="utf-8")

from policy_radar import store  # noqa: E402

sid = sys.argv[1]
conn = store.connect()
n = conn.execute("select count(*) from news_items where source_id = ?", (sid,)).fetchone()[0]
conn.execute("delete from news_items where source_id = ?", (sid,))
conn.commit()
print(f"已删除 {sid} 的 {n} 条，剩 {store.total_count(conn)} 条")
