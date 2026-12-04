# -*- coding: utf-8 -*-
"""看 analyses 表里存了哪些版本。"""
from __future__ import annotations

import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")

conn = sqlite3.connect("data/policy.db")
for row in conn.execute(
        "select id, news_id, prompt_version, confidence, citation_ok, citation_total, "
        "input_tokens, output_tokens, created_at from analyses order by id"):
    print(row)
