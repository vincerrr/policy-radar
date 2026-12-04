# -*- coding: utf-8 -*-
"""直接量 UCAP-CONTENT 容器：段落数、字数、开头文本。"""
from __future__ import annotations

import sys

import httpx
from lxml import html as LH

sys.stdout.reconfigure(encoding="utf-8")

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
URL = "https://www.gov.cn/zhengce/202610/content_7083930.htm"

t = httpx.get(URL, headers={"User-Agent": UA}, follow_redirects=True,
              timeout=30).content.decode("utf-8")
doc = LH.fromstring(t)

els = doc.xpath('//*[@id="UCAP-CONTENT"]')
print("命中元素数:", len(els))
for el in els:
    ps = el.xpath(".//p")
    txt = " ".join(el.text_content().split())
    print("  段落数:", len(ps), "字数:", len(txt))
    print("  开头:", txt[:200])
    print("  结尾:", txt[-120:])

body = doc.xpath("//body")
print("\nbody 数:", len(body))
if body:
    print("body 直接子元素:", [c.tag for c in body[0]][:12])
    print("body 字数:", len(" ".join(body[0].text_content().split())))

# 字符串层面统计段落，判断是页面本身短，还是解析丢了
import re
raw_ps = re.findall(r"<p[^>]*>(.*?)</p>", t, re.S)
print("\n原始 HTML 中 <p> 数:", len(raw_ps))
print("原始 <p> 总字符:", sum(len(re.sub(r'<[^>]+>', '', p)) for p in raw_ps))
