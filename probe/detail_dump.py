# -*- coding: utf-8 -*-
"""直接看正文区域的原始 HTML：从标题出现的位置往后截一段。"""
from __future__ import annotations

import re
import sqlite3
import sys

import httpx
from lxml import html as LH

sys.stdout.reconfigure(encoding="utf-8")

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")


def decode(content: bytes) -> str:
    for enc in ("utf-8", "gb18030"):
        try:
            return content.decode(enc)
        except UnicodeDecodeError:
            continue
    return content.decode("utf-8", errors="replace")


conn = sqlite3.connect("data/policy.db")
conn.row_factory = sqlite3.Row
samples = conn.execute(
    "select source_id, title, url from news_items group by source_id"
).fetchall()

with httpx.Client(follow_redirects=True, timeout=30,
                  headers={"User-Agent": UA}) as c:
    for row in samples:
        print("=" * 76)
        print(row["source_id"], "|", row["title"][:36])
        text = decode(c.get(row["url"]).content)

        # 1) 列出所有带 id/class 的 div，看有没有"正文"味儿的命名
        doc = LH.fromstring(text)
        print("-- 可疑容器 --")
        for el in doc.iter("div", "article"):
            eid = el.get("id") or ""
            cls = el.get("class") or ""
            if re.search(r"content|article|zoom|text|body|detail|main|TRS", eid + cls, re.I):
                n = len(" ".join(el.text_content().split()))
                print(f"   <{el.tag} id='{eid}' class='{cls[:40]}'> 文本={n}")

        # 2) 标题之后 900 字符的原始 HTML
        key = row["title"][:14]
        idx = text.find(key)
        print(f"-- 标题位置 {idx} --")
        if idx > 0:
            seg = text[idx: idx + 900]
            seg = re.sub(r"\s+", " ", seg)
            print(seg)
