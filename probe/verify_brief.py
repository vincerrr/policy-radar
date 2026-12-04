# -*- coding: utf-8 -*-
"""抽查 brief 里"没有加引号"的说法，是不是也在原文里。

自由文本没法逐条校验，只能抽查——这正是 brief 模式的代价。
"""
from __future__ import annotations

import re
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")

PHRASES = [
    "承诺即入制", "专利开放许可", "科技板", "科技保险", "概念验证中心",
    "创新联合体", "专精特新", "制造业单项冠军", "加计扣除",
    "视同利润加回", "自然科学基金", "民营企业开放试点",
]

conn = sqlite3.connect("data/policy.db")
body = re.sub(r"\s+", "", conn.execute(
    "select body from news_items where id = 1").fetchone()[0] or "")

hit = 0
for p in PHRASES:
    ok = p in body
    hit += ok
    print(f"{'✓' if ok else '✗ 原文没有'}  {p}")
print(f"\n命中 {hit}/{len(PHRASES)}")
