# -*- coding: utf-8 -*-
"""删掉最近 N 条 brief 解读，强制下次重跑（改了校验逻辑后用）。"""
from __future__ import annotations

import sys

sys.stdout.reconfigure(encoding="utf-8")

from policy_radar import store  # noqa: E402

n = int(sys.argv[1]) if len(sys.argv) > 1 else 1
conn = store.connect()
rows = conn.execute(
    "select id, news_id from analyses where prompt_version = 'policy-v1-brief' "
    "order by id desc limit ?", (n,)).fetchall()
for r in rows:
    conn.execute("delete from analyses where id = ?", (r["id"],))
conn.commit()
print(f"已删除 {len(rows)} 条 brief 解读，剩 "
      f"{conn.execute('select count(*) from analyses').fetchone()[0]} 条")
