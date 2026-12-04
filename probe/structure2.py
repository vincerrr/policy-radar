# -*- coding: utf-8 -*-
"""看日期附近的原始 HTML，搞清税务总局/央行的条目结构；并找证监会当前的要闻栏目。"""
from __future__ import annotations

import re
import sys

import httpx

sys.stdout.reconfigure(encoding="utf-8")

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
DATE = re.compile(r"20\d{2}[-/.年]\d{1,2}[-/.月]\d{1,2}")


def get(url: str) -> str:
    with httpx.Client(follow_redirects=True, timeout=25,
                      headers={"User-Agent": UA}) as c:
        r = c.get(url)
    raw = r.content
    for enc in ("utf-8", "gb18030"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace")


for name, url in [
    ("税务总局", "https://www.chinatax.gov.cn/chinatax/n810341/n810755/index.html"),
    ("央行新闻", "https://www.pbc.gov.cn/goutongjiaoliu/113456/113469/index.html"),
]:
    print("=" * 78)
    print(name)
    text = get(url)
    for i, m in enumerate(DATE.finditer(text)):
        if i >= 2:
            break
        start = max(0, m.start() - 420)
        seg = re.sub(r"\s+", " ", text[start:m.start() + 90])
        print(f"  --- 第{i+1}处日期 ---")
        print("  " + seg)

print("=" * 78)
print("证监会首页里的栏目链接")
home = get("https://www.csrc.gov.cn/csrc/index.shtml")
for m in re.finditer(r'<a[^>]+href="([^"]+)"[^>]*>([^<]{2,20})</a>', home):
    href, label = m.group(1), m.group(2).strip()
    if any(k in label for k in ("要闻", "新闻", "发布", "监管")):
        print(f"  {label:<10} → {href}")
