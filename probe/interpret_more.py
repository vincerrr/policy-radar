# -*- coding: utf-8 -*-
"""给最近的 N 条还没有解读的 S 级补跑 brief（用于把网页填满）。"""
from __future__ import annotations

import sys

sys.stdout.reconfigure(encoding="utf-8")

from policy_radar import interpret, store  # noqa: E402

n = int(sys.argv[1]) if len(sys.argv) > 1 else 1
conn = store.connect()
briefs = store.briefs_for(conn, interpret.BRIEF_VERSION)
cfg = interpret.load_llm_config()

rows = conn.execute(
    "select * from news_items where grade = 'S' order by published_at desc").fetchall()

done = 0
for r in rows:
    if briefs.get(r["id"]):
        continue
    if len(r["body"] or "") < 200:
        print(f"skip（正文不足）: {r['title'][:30]}")
        continue
    res = interpret.run(conn, r, brief=True, cfg=cfg)
    st = res["stats"]
    print(f"✓ {r['published_at']} {r['title'][:30]:<32} {st['cited']}/{st['total']}")
    done += 1
    if done >= n:
        break

print(f"\n本次补跑 {done} 条")
