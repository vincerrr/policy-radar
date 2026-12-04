# -*- coding: utf-8 -*-
"""核对解读里的数字是否在原文出现。派生的数字（如 6%-4%=2）会命中不了，属正常。"""
from __future__ import annotations

import re
import sys

sys.stdout.reconfigure(encoding="utf-8")

from policy_radar import store  # noqa: E402
from policy_radar.interpret import BRIEF_VERSION  # noqa: E402

NUM = re.compile(r"\d+(?:\.\d+)?")

conn = store.connect()
rows = conn.execute(
    "select n.title, n.body, a.output from analyses a join news_items n on n.id = a.news_id "
    "where a.prompt_version = ? order by a.id desc limit 2", (BRIEF_VERSION,)).fetchall()

for title, body, output in rows:
    text = __import__("json").loads(output)["text"]
    hay = body or ""
    nums = sorted(set(NUM.findall(text)))
    missing = [n for n in nums if n not in hay]
    print("=" * 70)
    print(title[:50])
    print(f"  解读中数字 {len(nums)} 个，原文找不到 {len(missing)} 个")
    if missing:
        print(f"  未命中: {missing}")
        for n in missing:
            m = re.search(r".{0,12}" + re.escape(n) + r".{0,12}", text)
            print(f"    · {n} 出现在: …{m.group(0) if m else ''}…")
