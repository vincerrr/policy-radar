# -*- coding: utf-8 -*-
"""核验：解读里出现的引用式短语，是否真的在原文里。"""
from __future__ import annotations

import json
import re
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")

PHRASES = [
    "科技板", "加计扣除", "创新积分制", "国家创业投资引导基金",
    "负面清单", "沙盒监管", "研发准备金", "人工智能+", "投早、投小、投长期、投硬科技",
    "原则上由企业牵头", "先使用后付费",
]

conn = sqlite3.connect("data/policy.db")
row = conn.execute("select id, body from news_items where id = 1").fetchone()
body = re.sub(r"\s+", "", row[1] or "")

print("原文长度:", len(body))
print("-" * 60)
ok = miss = 0
for p in PHRASES:
    hit = re.sub(r"\s+", "", p) in body
    ok += hit
    miss += not hit
    print(f"{'✓' if hit else '✗ 原文没有'}  {p}")

print("-" * 60)
print(f"命中 {ok} / 缺失 {miss}")

# 同时看解读里 basis 字段的引号内文字
a = conn.execute("select output from analyses where news_id = 1").fetchone()
data = json.loads(a[0])
print("\n影响项 basis 中引号内的文字：")
for item in data.get("affected", []):
    for q in re.findall(r"[“\"]([^”\"]{6,})[”\"]", item.get("basis", "")):
        qq = re.sub(r"\s+", "", q)
        print(f"  {'✓' if qq in body else '✗'} {q[:46]}")
