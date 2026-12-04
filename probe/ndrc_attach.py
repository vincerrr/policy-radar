# -*- coding: utf-8 -*-
"""核实发改委「令」页面是否把法规正文放在附件里。"""
from __future__ import annotations

import re
import sqlite3
import sys

import httpx
from lxml import html as LH

sys.stdout.reconfigure(encoding="utf-8")

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")

conn = sqlite3.connect("data/policy.db")
for row in conn.execute("select title,url,body from news_items where source_id='ndrc_rules'"):
    print("标题:", row[0])
    print("正文:", (row[2] or "")[:180].replace("\n", " "))
    print("-" * 60)

url = "https://www.ndrc.gov.cn/xxgk/zcfb/fzggwl/202610/t20261022_1408298.html"
t = httpx.get(url, headers={"User-Agent": UA}, follow_redirects=True,
              timeout=30).content.decode("utf-8", "replace")
doc = LH.fromstring(t)
print("页内 <p> 数:", len(doc.xpath("//p")))
print("附件链接:")
found = False
for a in doc.xpath("//a"):
    h = a.get("href") or ""
    if re.search(r"\.(pdf|docx?|zip|wps)$", h, re.I):
        found = True
        print("  ", a.text_content().strip()[:40], "->", h[:100])
if not found:
    print("  无")
print("\n正文容器 article_con:", len(" ".join(
    "".join(e.text_content().split()) for e in doc.xpath('//div[@class="article_con"]'))))
