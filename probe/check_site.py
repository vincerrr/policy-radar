# -*- coding: utf-8 -*-
"""校验生成的网页：内联数据是否完整、结构是否符合预期。"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

html = Path("site/index.html").read_text(encoding="utf-8")
m = re.search(r'<script id="data" type="application/json">(.*?)</script>', html, re.S)
if not m:
    print("找不到内联数据")
    raise SystemExit(1)

raw = m.group(1).replace("<\\/", "</")
data = json.loads(raw)

print("生成时间:", data["generated"])
print("总数:", data["total"], "| 窗口:", data["days_count"], "天 | 天数分组:", len(data["days"]))
hl = data.get("headline") or {}
print("一句话判断:", hl.get("headline") or "（无）")
print("  补充:", (hl.get("why") or "（无）")[:60])
for day in data["days"]:
    print(f"\n{day['date']}  条目 {len(day['items'])}")
    for it in day["items"]:
        print(f"   [{it['grade']}] {it['title'][:34]:<36} brief={len(it['brief'] or '')}字")

print("\n关键元素检查:")
for token in ('class="headline"', 'b-S', 'b-A', 'b-B', '<details', 'type="search"'):
    print(f"  {'✓' if token in html else '✗'} {token}")
print(f"\n页面大小: {len(html) // 1024} KB")
