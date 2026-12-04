# -*- coding: utf-8 -*-
"""找出政府网详情页里 iframe / UCAP / pages_content 的真实指向。"""
from __future__ import annotations

import re
import sys

import httpx

sys.stdout.reconfigure(encoding="utf-8")

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
URL = "https://www.gov.cn/zhengce/202610/content_7083930.htm"


def decode(b: bytes) -> str:
    for enc in ("utf-8", "gb18030"):
        try:
            return b.decode(enc)
        except UnicodeDecodeError:
            continue
    return b.decode("utf-8", errors="replace")


with httpx.Client(follow_redirects=True, timeout=30,
                  headers={"User-Agent": UA}) as c:
    t = decode(c.get(URL).content)

    print("-- iframe --")
    for m in re.finditer(r"<iframe[^>]*>", t, re.I):
        print(" ", re.sub(r"\s+", " ", m.group(0))[:200])

    for kw in ("UCAP", "pages_content"):
        print(f"-- {kw} 上下文 --")
        for m in re.finditer(kw, t):
            s = max(0, m.start() - 220)
            print(" ", re.sub(r"\s+", " ", t[s:m.start() + 220])[:420])
            print("  ---")
