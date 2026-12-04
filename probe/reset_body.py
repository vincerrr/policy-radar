# -*- coding: utf-8 -*-
"""测试用：把一条条目的正文清空，验证 daily 的补正文环节确实会被触发。"""
from __future__ import annotations

import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")

conn = sqlite3.connect("data/policy.db")
row = conn.execute("select id, title from news_items order by id desc limit 1").fetchone()
conn.execute("update news_items set body = null, attachments = null where id = ?", (row[0],))
conn.commit()
print("已清空:", row[0], row[1][:30])
