# -*- coding: utf-8 -*-
"""定位问题：是解码错了，还是 lxml 解析截断了。"""
from __future__ import annotations

import sys

import httpx
from lxml import etree, html as LH

sys.stdout.reconfigure(encoding="utf-8")

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
URL = "https://www.gov.cn/zhengce/202610/content_7083930.htm"

raw = httpx.get(URL, headers={"User-Agent": UA}, follow_redirects=True,
                timeout=30).content
print("bytes =", len(raw))
print("UTF-8 可解码:", end=" ")
try:
    t = raw.decode("utf-8")
    print("是")
except UnicodeDecodeError as e:
    print("否 ->", e)
    t = raw.decode("gb18030", errors="replace")

print("字符串里 UCAP-CONTENT 出现:", t.count("UCAP-CONTENT"))
print("字符数:", len(t))

for name, parser in [
    ("html.fromstring", None),
    ("html.document_fromstring", None),
    ("etree.HTML", etree.HTMLParser(recover=True)),
]:
    try:
        if name == "html.fromstring":
            doc = LH.fromstring(t)
        elif name == "html.document_fromstring":
            doc = LH.document_fromstring(t)
        else:
            doc = etree.HTML(t, parser=parser)
        n = len(doc.xpath('//div[@id="UCAP-CONTENT"]'))
        txt = doc.text_content() if hasattr(doc, "text_content") else "".join(doc.itertext())
        print(f"{name:<28} 元素数={len(doc)} UCAP命中={n} 文本={len(' '.join(txt.split()))}")
    except Exception as e:  # noqa: BLE001
        print(f"{name:<28} 失败: {type(e).__name__}: {e}")
