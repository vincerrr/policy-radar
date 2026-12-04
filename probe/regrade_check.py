# -*- coding: utf-8 -*-
"""对比"库里已存的分级"与"当前规则算出的分级"，看改动影响了哪些条目。"""
from __future__ import annotations

import sys
from collections import Counter

sys.stdout.reconfigure(encoding="utf-8")

from policy_radar import store  # noqa: E402
from policy_radar.grade import grade  # noqa: E402

conn = store.connect()
rows = store.items_between(conn, "2000-01-01", "2100-01-01")
before = Counter(r["grade"] or "—" for r in rows)
after = Counter(grade(r) for r in rows)

print(f"条目总数 {len(rows)}")
print("库里已存:", dict(before))
print("现在规则:", dict(after))

changed = [(r, grade(r)) for r in rows if (r["grade"] or "") != grade(r)]
print(f"\n会变化的 {len(changed)} 条：")
for r, g in changed[:15]:
    print(f"  {r['grade'] or '—'} → {g}  [{r['source_id']}] {r['title'][:38]}")

if "--apply" in sys.argv:
    for r, g in changed:
        store.set_grade(conn, r["id"], g)
    print(f"\n已回写 {len(changed)} 条")
