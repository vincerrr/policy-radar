# -*- coding: utf-8 -*-
"""看库里正文的实际质量：开头、结尾、段落数。"""
from __future__ import annotations

import json
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")

conn = sqlite3.connect("data/policy.db")
conn.row_factory = sqlite3.Row
for r in conn.execute(
        "select title, source_name, body, attachments from news_items "
        "order by length(body) desc"):
    body = r["body"] or ""
    paras = [p for p in body.split("\n\n") if p.strip()]
    print("=" * 72)
    print(f"{r['source_name']} | {r['title'][:40]}")
    print(f"  {len(body)} 字 / {len(paras)} 段")
    print("  开头:", body[:110].replace("\n", " "))
    print("  结尾:", body[-80:].replace("\n", " "))
    if r["attachments"]:
        print("  附件:", json.loads(r["attachments"]))
