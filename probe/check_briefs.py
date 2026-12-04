# -*- coding: utf-8 -*-
"""验证 briefs_for 能不能读出已存的解读。"""
from __future__ import annotations

import sys

sys.stdout.reconfigure(encoding="utf-8")

from policy_radar import store  # noqa: E402
from policy_radar.interpret import BRIEF_VERSION, PROMPT_VERSION  # noqa: E402

conn = store.connect()
for ver in (PROMPT_VERSION, BRIEF_VERSION):
    d = store.briefs_for(conn, ver)
    print(f"{ver}: {len(d)} 条 → keys={list(d.keys())}")
    for k, v in d.items():
        print(f"   news_id={k} 长度={len(v)} 开头={v[:40]!r}")

rows = store.items_between(conn, "2026-10-10", "2026-10-23")
print("\n窗口内条目 id:", [(r["id"], r["grade"], r["title"][:16]) for r in rows])
